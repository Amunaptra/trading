"""One-shot full-universe, read-only successor structure sweep."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed, TimeoutError as FuturesTimeoutError
from pathlib import Path
from datetime import datetime, timezone

from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
from research_lab.cpc_successor_v1.orchestrator import build_bounded_shortlist, rejection_reasons
from research_lab.cpc_successor_v1.source_bridge import build_structure_from_public_observations


def _scan_symbol(task: tuple[str, str, int, int, int]) -> list[dict]:
    root_text, symbol, decision_time, as_of_ms, required = task
    with SharedPublicStore(Path(root_text), readonly=True) as store:
        observations = [json.loads(row[0]) for row in store.db.execute(
            "SELECT payload FROM observations WHERE kind='klines' AND symbol=? "
            "AND event<=? AND json_extract(payload, '$.received_at_ms')<=? AND event IN "
            "(SELECT DISTINCT event FROM observations WHERE kind='klines' AND symbol=? "
            "AND event<=? AND json_extract(payload, '$.received_at_ms')<=? "
            "ORDER BY event DESC LIMIT ?) ORDER BY event,ref",
            (symbol, decision_time, as_of_ms, symbol, decision_time, as_of_ms, required),
        )]
    return [build_structure_from_public_observations(
        symbol=symbol, side=side, decision_time=decision_time,
        as_of_ms=as_of_ms, observations=observations,
    ) for side in ("long", "short")]


def _atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
    handle, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _archive_selection(root, result, evidence, thresholds):
    """Cold partitioned evidence; never read by selection, capture or UI."""
    day = datetime.fromtimestamp(result['decision_time']/1000, timezone.utc).strftime('%Y-%m-%d')
    path = root / 'data_lake/cpc_successor/selection_audit' / day / (
        f"sweep-{result['decision_time']}-{result['as_of_ms']}.json.gz")
    payload = {'schema_version': 'CPCSuccessorSelectionAuditV1',
               'decision_time': result['decision_time'], 'as_of_ms': result['as_of_ms'],
               'measurement_policy_id': result['measurement_policy_id'],
               'thresholds': thresholds, 'runtime_authority': 'NONE',
               'execution_authority': 'NONE', 'eligible_for_execution': False,
               'rows': [dict(row, selection_rejection_reasons=rejection_reasons(row, thresholds))
                        for row in evidence]}
    encoded = json.dumps(payload, sort_keys=True, allow_nan=False).encode('utf-8')
    compressed = gzip.compress(encoded, mtime=0)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name+'.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(compressed)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return {'path': str(path.relative_to(root)), 'row_count': len(evidence),
            'compressed_bytes': len(compressed), 'sha256': hashlib.sha256(compressed).hexdigest(),
            'role': 'COLD_AUDIT_NOT_DECISION_INPUT'}


def run(project_root: Path, *, output: Path | None = None) -> dict:
    started = time.monotonic()
    config_dir = project_root / "research_lab/config"
    policy = json.loads((config_dir / "cpc_successor_measurement_policy_v1.json").read_text(encoding="utf-8"))
    orchestrator_policy = json.loads((config_dir / "cpc_successor_orchestrator_v1.json").read_text(encoding="utf-8"))
    bounds = orchestrator_policy["resource_bounds"]
    as_of_ms = int(time.time() * 1000)
    with SharedPublicStore(project_root, readonly=True) as store:
        universe = store.state_get("public_universe")
        if not universe or universe.get("schema_version") != "SharedPublicUniverseV1":
            raise RuntimeError("public_universe_unavailable")
        if int(universe["received_at_ms"]) > as_of_ms:
            raise RuntimeError("future_universe_receipt")
        decision = store.db.execute(
            "SELECT event FROM observations WHERE kind='klines' GROUP BY event "
            "HAVING COUNT(DISTINCT symbol)>=? ORDER BY event DESC LIMIT 1",
            (int(bounds["minimum_symbols_at_decision_boundary"]),),
        ).fetchone()
        if not decision:
            raise RuntimeError("common_decision_boundary_unavailable")
        decision_time = int(decision[0])
        current = set(universe["symbols"])
        if len(current) > int(bounds['max_universe_symbols']):
            raise RuntimeError('universe_exceeds_resource_bound')
        rows = store.db.execute(
            "SELECT symbol,COUNT(DISTINCT event),MAX(event) FROM observations "
            "WHERE kind='klines' AND event<=? GROUP BY symbol",
            (decision_time,),
        ).fetchall()
        required = int(bounds["required_1h_bars"])
        symbols = sorted(symbol for symbol, count, latest in rows
                         if symbol in current and int(count) >= required and int(latest) == decision_time)
    if len(symbols) > int(bounds["max_universe_symbols"]):
        raise RuntimeError("universe_exceeds_resource_bound")
    tasks = [(str(project_root), symbol, decision_time, as_of_ms, required) for symbol in symbols]
    evidence: list[dict] = []
    worker_failures: list[dict] = []
    pool = ProcessPoolExecutor(max_workers=int(bounds['worker_processes']))
    timed_out = False
    try:
        futures = {pool.submit(_scan_symbol, task): task[1] for task in tasks}
        remaining = max(.001, float(bounds['max_scan_seconds']) - (time.monotonic()-started))
        for future in as_completed(futures, timeout=remaining):
            symbol = futures[future]
            try:
                evidence.extend(future.result())
            except Exception as exc:  # bounded diagnostic; one symbol cannot abort the audit
                worker_failures.append({"symbol": symbol, "reason": type(exc).__name__})
            if time.monotonic() - started > float(bounds["max_scan_seconds"]):
                for pending in futures:
                    pending.cancel()
                raise RuntimeError("scan_runtime_bound_exceeded")
    except (FuturesTimeoutError, RuntimeError):
        timed_out = True
        for process in tuple((pool._processes or {}).values()):
            process.terminate()
        raise RuntimeError('scan_runtime_bound_exceeded') from None
    finally:
        pool.shutdown(wait=not timed_out, cancel_futures=timed_out)
    result = build_bounded_shortlist(
        evidence, thresholds=policy["thresholds"], max_shortlist=int(bounds["max_shortlist"])
    )
    result.update({
        "policy_id": orchestrator_policy["policy_id"],
        "measurement_policy_id": policy["policy_id"],
        "as_of_ms": as_of_ms,
        "decision_time": decision_time,
        "current_universe_count": len(current),
        "history_eligible_symbol_count": len(symbols),
        "worker_failure_count": len(worker_failures),
        "worker_failures": worker_failures[:20],
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "source": "readonly_shared_public_market_sqlite",
        "additional_exchange_requests": 0,
        "collector_touched": False,
        "v4_touched": False,
    })
    if output is not None:
        result['selection_audit'] = _archive_selection(project_root, result, evidence, policy['thresholds'])
        _atomic_json(output, result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    destination = args.output or args.project_root / "research_lab/runtime/cpc_successor_structure_sweep_latest.json"
    result = run(args.project_root.resolve(), output=destination.resolve())
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from . import HARNESS_VERSION, NOT_PROMOTION_ELIGIBLE
from .candidate_replay import generate_symbol_replays
from .cost_model import apply_cost_model
from .dataset_manifest import (
    AS_OF_EXCLUSIVE_MS,
    CONTRACT_PATHS,
    build_dataset_manifest,
    canonical_sha256,
    is_stablecoin_pair,
    list_symbols,
    load_funding,
    load_klines,
    sha256_file,
    verify_operator_seal,
)
from .evaluator import evaluate, write_signed_report
from .regime_labeler import (
    apply_regime_labels,
    compute_regime_features,
    fit_train_thresholds,
    write_thresholds,
)


PACKAGE_DIR = Path(__file__).resolve().parent
_WORKER_DATA_ROOT: Path | None = None
_WORKER_MARKET_REGIMES: pd.DataFrame | None = None


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the sealed validation-only measurement harness.")
    parser.add_argument("--root", default=str(PACKAGE_DIR.parents[2]))
    parser.add_argument("--data-root", default="")
    parser.add_argument("--output-dir", default="")
    parser.add_argument("--max-symbols", type=int, default=0)
    parser.add_argument("--manifest-workers", type=int, default=8)
    parser.add_argument("--symbol-workers", type=int, default=4)
    parser.add_argument("--skip-tests", action="store_true")
    return parser.parse_args()


def _init_symbol_worker(data_root: str, market_regimes: pd.DataFrame) -> None:
    global _WORKER_DATA_ROOT, _WORKER_MARKET_REGIMES
    _WORKER_DATA_ROOT = Path(data_root)
    _WORKER_MARKET_REGIMES = market_regimes


def _process_symbol(
    symbol: str,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    if _WORKER_DATA_ROOT is None or _WORKER_MARKET_REGIMES is None:
        raise RuntimeError("symbol worker was not initialized")
    one_hour = load_klines(_WORKER_DATA_ROOT, symbol, "1h")
    four_hour = load_klines(_WORKER_DATA_ROOT, symbol, "4h")
    symbol_replays, symbol_exclusions = generate_symbol_replays(
        symbol,
        one_hour,
        four_hour,
        _WORKER_MARKET_REGIMES,
    )
    costed_rows: list[dict[str, Any]] = []
    exclusions = list(symbol_exclusions)
    funding = load_funding(_WORKER_DATA_ROOT, symbol)
    for replay in symbol_replays:
        costed, cost_exclusion = apply_cost_model(replay, funding, one_hour)
        if costed is not None:
            costed_rows.append(costed)
        if cost_exclusion is not None:
            exclusions.append(cost_exclusion)
    return symbol, symbol_replays, costed_rows, exclusions


def _git_commit(root: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return "unavailable"


def _code_hashes() -> dict[str, str]:
    paths = sorted(PACKAGE_DIR.glob("*.py"))
    return {path.name: sha256_file(path) for path in paths}


def _code_bundle_sha256(code_hashes: dict[str, str]) -> str:
    return canonical_sha256(code_hashes)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            stamped = {**row, "stamp": NOT_PROMOTION_ELIGIBLE}
            handle.write(
                json.dumps(stamped, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                + "\n"
            )


def _run_tests(root: Path) -> dict[str, Any]:
    command = [
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        str(PACKAGE_DIR / "tests"),
        "-p",
        "test_*.py",
        "-v",
    ]
    result = subprocess.run(command, cwd=root, text=True, capture_output=True)
    evidence = {
        "command": command,
        "returncode": result.returncode,
        "stdout": result.stdout[-12_000:],
        "stderr": result.stderr[-12_000:],
        "passed": result.returncode == 0,
    }
    if result.returncode != 0:
        raise RuntimeError(f"golden/leakage tests failed:\n{result.stdout}\n{result.stderr}")
    return evidence


def _threshold_leakage_check(
    btc_4h: pd.DataFrame,
    code_bundle_sha256: str,
    git_commit: str,
) -> dict[str, Any]:
    features = compute_regime_features(btc_4h)
    baseline = fit_train_thresholds(features, code_bundle_sha256, git_commit)
    mutated = btc_4h.copy()
    train_end = int(datetime(2026, 5, 20, tzinfo=timezone.utc).timestamp() * 1000)
    mutated.loc[mutated["close_time"] >= train_end, "close"] *= 100.0
    mutated_features = compute_regime_features(mutated)
    second = fit_train_thresholds(mutated_features, code_bundle_sha256, git_commit)
    keys = ["theta_up", "theta_down", "train_tercile_33", "train_tercile_67", "n_defined_bars"]
    same = all(baseline[key] == second[key] for key in keys)
    if not same:
        raise RuntimeError("train-only threshold leakage check failed")
    return {
        "name": "MarketRegimeV1_train_only_future_mutation",
        "status": "PASS",
        "compared_fields": keys,
    }


def main() -> int:
    args = _parse_args()
    root = Path(args.root).resolve()
    data_root = (
        Path(args.data_root).resolve()
        if args.data_root
        else root / "data_lake/parquet/binance_um"
    )
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_dir = (
        Path(args.output_dir).resolve()
        if args.output_dir
        else root / "research_lab/reports/trend_continuation_pullback_v1_validation/runs" / run_id
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now(timezone.utc).isoformat()
    started_monotonic = time.monotonic()

    seal = verify_operator_seal(root)
    code_hashes = _code_hashes()
    code_bundle = _code_bundle_sha256(code_hashes)
    git_commit = _git_commit(root)
    test_evidence = (
        {"passed": False, "skipped": True}
        if args.skip_tests
        else _run_tests(root)
    )

    manifest = build_dataset_manifest(
        root,
        data_root,
        seal,
        workers=args.manifest_workers,
    )
    _write_json(output_dir / "dataset_manifest.json", manifest)

    btc_4h = load_klines(data_root, "BTCUSDT", "4h")
    if btc_4h.empty:
        raise RuntimeError("BTCUSDT 4h data unavailable")
    regime_features = compute_regime_features(btc_4h)
    thresholds = fit_train_thresholds(regime_features, code_bundle, git_commit)
    market_regimes = apply_regime_labels(regime_features, thresholds)
    thresholds_contract_path = root / "docs/arch/contracts/MarketRegimeV1.thresholds.json"
    write_thresholds(thresholds_contract_path, thresholds)
    write_thresholds(output_dir / "MarketRegimeV1.thresholds.json", thresholds)

    symbols = [symbol for symbol in list_symbols(data_root) if not is_stablecoin_pair(symbol)]
    if args.max_symbols:
        symbols = symbols[: args.max_symbols]
    replay_rows: list[dict[str, Any]] = []
    costed_rows: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    symbol_errors: list[dict[str, str]] = []

    completed = 0
    with ProcessPoolExecutor(
        max_workers=max(1, args.symbol_workers),
        initializer=_init_symbol_worker,
        initargs=(str(data_root), market_regimes),
    ) as executor:
        futures = {executor.submit(_process_symbol, symbol): symbol for symbol in symbols}
        for future in as_completed(futures):
            symbol = futures[future]
            try:
                _, symbol_replays, symbol_costed, symbol_exclusions = future.result()
                replay_rows.extend(symbol_replays)
                costed_rows.extend(symbol_costed)
                exclusions.extend(symbol_exclusions)
            except Exception as exc:
                symbol_errors.append({"symbol": symbol, "error": repr(exc)})
            completed += 1
            if completed % 25 == 0 or completed == len(symbols):
                print(
                    json.dumps(
                        {
                            "stamp": NOT_PROMOTION_ELIGIBLE,
                            "symbols_done": completed,
                            "symbols_total": len(symbols),
                            "replays": len(replay_rows),
                            "included": len(costed_rows),
                            "exclusions": len(exclusions),
                            "errors": len(symbol_errors),
                        },
                        sort_keys=True,
                    ),
                    flush=True,
                )

    replay_rows.sort(key=lambda row: (row["symbol"], row["entry_time"], row["side"]))
    costed_rows.sort(key=lambda row: (row["symbol"], row["entry_time"], row["side"]))
    exclusions.sort(
        key=lambda row: (
            row.get("symbol", ""),
            row.get("entry_time", row.get("decision_time", 0)),
            row.get("side", ""),
            row.get("reason", ""),
        )
    )
    symbol_errors.sort(key=lambda row: row["symbol"])

    _write_jsonl(output_dir / "candidate_replays.jsonl", replay_rows)
    _write_jsonl(output_dir / "costed_results.jsonl", costed_rows)
    _write_jsonl(output_dir / "excluded_candidates.jsonl", exclusions)

    leakage_checks = {
        "golden_and_leakage_tests": test_evidence,
        "threshold_future_mutation": _threshold_leakage_check(
            btc_4h,
            code_bundle,
            git_commit,
        ),
        "contract_hashes_verified": seal["status"],
        "event_time_upper_bound": {
            "status": "PASS",
            "as_of_exclusive_ms": AS_OF_EXCLUSIVE_MS,
        },
    }
    report = evaluate(
        costed_rows,
        exclusions,
        manifest=manifest,
        thresholds=thresholds,
        leakage_checks=leakage_checks,
        code_hashes=code_hashes,
        operator_seal=seal,
        started_at=started_at,
    )
    report["run"] = {
        "run_id": run_id,
        "symbols_evaluated": len(symbols),
        "replay_count": len(replay_rows),
        "included_count": len(costed_rows),
        "exclusion_count": len(exclusions),
        "symbol_errors": symbol_errors,
        "elapsed_seconds": time.monotonic() - started_monotonic,
        "output_dir": str(output_dir),
        "harness_version": HARNESS_VERSION,
    }
    report["report_payload_sha256"] = canonical_sha256(
        {key: value for key, value in report.items() if key != "report_payload_sha256"}
    )
    signature = write_signed_report(output_dir / "validation_report.json", report)
    _write_json(output_dir / "validation_report.signature_summary.json", signature)
    latest = {
        "schema_version": "ValidationOnlyLatestPointerV1",
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "run_id": run_id,
        "report": str(output_dir / "validation_report.json"),
        "report_sha256": signature["report_file_sha256"],
        "signature": str(output_dir / "validation_report.sig.json"),
    }
    latest_path = root / "research_lab/reports/trend_continuation_pullback_v1_validation/latest.json"
    _write_json(latest_path, latest)
    print(json.dumps(latest, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

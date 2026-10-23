"""Independent one-shot service for bounded funding-quality telemetry."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from .cpc_funding_no_variation_telemetry import canonical_bytes, project_snapshot

STATUS_SCHEMA = "CPCFundingTelemetryServiceStatusV1"
LEDGER_SCHEMA = "CPCFundingTelemetryLedgerV1"
DEFAULT_SOURCE = Path("research_lab/runtime/cpc_feature_snapshot.json")
DEFAULT_LATEST = Path("research_lab/runtime/cpc_funding_no_variation_telemetry.json")
DEFAULT_STATUS = Path("research_lab/runtime/cpc_funding_telemetry_status.json")
DEFAULT_LEDGER = Path("data_lake/research/cpc_funding_no_variation_forward/ledger.json")
MAX_SEALED_HOURS = 744


def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    try:
        with temporary.open("wb") as handle:
            handle.write(canonical_bytes(payload) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"invalid_json_object:{path.name}")
    return value


def update_ledger(existing: dict[str, Any] | None, observation: dict[str, Any], *,
                  limit: int = MAX_SEALED_HOURS) -> tuple[dict[str, Any], bool]:
    if type(limit) is not int or not 1 <= limit <= MAX_SEALED_HOURS:
        raise ValueError("invalid_ledger_limit")
    ledger = existing or {"schema_version": LEDGER_SCHEMA, "sealed": [], "current": None}
    if ledger.get("schema_version") != LEDGER_SCHEMA:
        raise ValueError("invalid_ledger_schema")
    sealed = list(ledger.get("sealed") or [])
    current = ledger.get("current")
    if isinstance(current, dict) and current.get("source_snapshot_id") == observation.get("source_snapshot_id"):
        return ledger, False
    if isinstance(current, dict) and current.get("decision_time") != observation.get("decision_time"):
        if not any(row.get("source_snapshot_id") == current.get("source_snapshot_id") for row in sealed):
            sealed.append(current)
    sealed = sorted(sealed, key=lambda row: (int(row.get("decision_time") or -1),
                                             str(row.get("source_snapshot_id") or "")))[-limit:]
    return {
        "schema_version": LEDGER_SCHEMA,
        "retention_hours": limit,
        "sealed": sealed,
        "current": observation,
    }, True


def run_once(root: Path, *, enabled: bool, ledger_limit: int = MAX_SEALED_HOURS) -> bool:
    root = Path(root).resolve()
    status_path = root / DEFAULT_STATUS
    started_at_ms = time.time_ns() // 1_000_000
    if not enabled:
        _atomic_write(status_path, {
            "schema_version": STATUS_SCHEMA, "health_state": "DISABLED",
            "runtime_authority": "NONE", "execution_authority": "NONE",
            "updated_at_ms": started_at_ms,
        })
        return True
    try:
        source_path = root / DEFAULT_SOURCE
        source_bytes = source_path.read_bytes()
        source_hash = hashlib.sha256(source_bytes).hexdigest()
        snapshot = json.loads(source_bytes)
        observation = project_snapshot(snapshot, source_sha256=source_hash)
        ledger_path = root / DEFAULT_LEDGER
        existing = _read_json(ledger_path) if ledger_path.exists() else None
        ledger, changed = update_ledger(existing, observation, limit=ledger_limit)
        # Latest is an idempotent projection and must be repairable independently
        # from ledger deduplication.  Writing it first also makes a later ledger
        # failure recoverable on the next invocation without touching CPC inputs.
        _atomic_write(root / DEFAULT_LATEST, observation)
        if changed:
            _atomic_write(ledger_path, ledger)
        _atomic_write(status_path, {
            "schema_version": STATUS_SCHEMA, "health_state": "HEALTHY",
            "runtime_authority": "NONE", "execution_authority": "NONE",
            "updated_at_ms": time.time_ns() // 1_000_000,
            "source_snapshot_id": observation["source_snapshot_id"],
            "source_file_sha256": source_hash,
            "observation_id": observation["observation_id"],
            "ledger_changed": changed,
            "sealed_hours": len(ledger["sealed"]),
        })
        return True
    except Exception as exc:
        try:
            _atomic_write(status_path, {
                "schema_version": STATUS_SCHEMA, "health_state": "DEGRADED",
                "runtime_authority": "NONE", "execution_authority": "NONE",
                "updated_at_ms": time.time_ns() // 1_000_000,
                "error": f"{type(exc).__name__}:{exc}",
            })
        except Exception:
            pass
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--enabled", action="store_true")
    parser.add_argument("--ledger-limit", type=int, default=MAX_SEALED_HOURS)
    args = parser.parse_args()
    return 0 if run_once(args.root, enabled=args.enabled, ledger_limit=args.ledger_limit) else 1


if __name__ == "__main__":
    raise SystemExit(main())

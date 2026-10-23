"""Disabled-by-default one-shot writer for CPC entry-quality telemetry."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from .cpc_entry_quality_forward_telemetry import canonical_bytes, project_bundle

STATUS_SCHEMA = "CPCEntryQualityTelemetryStatusV1"
LATEST_SCHEMA = "CPCEntryQualityTelemetryLatestV1"
LEDGER_SCHEMA = "CPCEntryQualityTelemetryLedgerV1"
DEFAULT_INPUT = Path("research_lab/runtime/cpc_entry_quality_telemetry_input.json")
DEFAULT_LATEST = Path("research_lab/runtime/cpc_entry_quality_telemetry_latest.json")
DEFAULT_STATUS = Path("research_lab/runtime/cpc_entry_quality_telemetry_status.json")
DEFAULT_LEDGER = Path("data_lake/research/cpc_entry_quality_forward/ledger.json")
MAX_LEDGER_RECORDS = 4096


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


def _read_object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"invalid_json_object:{path.name}")
    return value


def update_ledger(existing: dict[str, Any] | None, observations: list[dict[str, Any]], *,
                  limit: int = MAX_LEDGER_RECORDS) -> tuple[dict[str, Any], int]:
    if type(limit) is not int or not 1 <= limit <= MAX_LEDGER_RECORDS:
        raise ValueError("invalid_ledger_limit")
    ledger = existing or {"schema_version": LEDGER_SCHEMA, "records": []}
    if ledger.get("schema_version") != LEDGER_SCHEMA or not isinstance(ledger.get("records"), list):
        raise ValueError("invalid_ledger_schema")
    records = list(ledger["records"])
    known = {row.get("observation_id") for row in records if isinstance(row, dict)}
    fresh = [row for row in observations if row.get("observation_id") not in known]
    records.extend(fresh)
    records.sort(key=lambda row: (
        int(row.get("decision_time") or -1), int(row.get("telemetry_as_of_ms") or -1),
        str(row.get("candidate_id") or ""), str(row.get("observation_id") or ""),
    ))
    return {
        "schema_version": LEDGER_SCHEMA,
        "retention_records": limit,
        "logical_append_only": True,
        "records": records[-limit:],
    }, len(fresh)


def run_once(root: Path, *, enabled: bool, input_path: Path = DEFAULT_INPUT,
             ledger_limit: int = MAX_LEDGER_RECORDS) -> bool:
    root = Path(root).resolve()
    status_path = root / DEFAULT_STATUS
    now_ms = time.time_ns() // 1_000_000
    if not enabled:
        _atomic_write(status_path, {
            "schema_version": STATUS_SCHEMA, "health_state": "DISABLED",
            "runtime_authority": "NONE", "execution_authority": "NONE",
            "updated_at_ms": now_ms,
        })
        return True
    try:
        source_path = input_path if input_path.is_absolute() else root / input_path
        source_bytes = source_path.read_bytes()
        source_hash = hashlib.sha256(source_bytes).hexdigest()
        observations = project_bundle(json.loads(source_bytes), source_bundle_sha256=source_hash)
        latest = {
            "schema_version": LATEST_SCHEMA,
            "runtime_authority": "NONE", "execution_authority": "NONE",
            "eligible_for_execution": False,
            "source_bundle_sha256": source_hash,
            "observation_count": len(observations),
            "observations": observations,
        }
        ledger_path = root / DEFAULT_LEDGER
        existing = _read_object(ledger_path) if ledger_path.exists() else None
        ledger, appended = update_ledger(existing, observations, limit=ledger_limit)
        # Latest can be repaired independently after interruption.  Ledger
        # deduplication makes a restart idempotent.
        _atomic_write(root / DEFAULT_LATEST, latest)
        if appended or existing is None:
            _atomic_write(ledger_path, ledger)
        _atomic_write(status_path, {
            "schema_version": STATUS_SCHEMA, "health_state": "HEALTHY",
            "runtime_authority": "NONE", "execution_authority": "NONE",
            "updated_at_ms": time.time_ns() // 1_000_000,
            "source_bundle_sha256": source_hash,
            "observation_count": len(observations),
            "ledger_appended": appended,
            "ledger_records": len(ledger["records"]),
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
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--ledger-limit", type=int, default=MAX_LEDGER_RECORDS)
    args = parser.parse_args()
    return 0 if run_once(args.root, enabled=args.enabled, input_path=args.input,
                         ledger_limit=args.ledger_limit) else 1


if __name__ == "__main__":
    raise SystemExit(main())

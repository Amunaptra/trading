from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from .hyperliquid_mirror_measurement import (
    AUTHORITY,
    MirrorContractError,
    REQUIRED_COLUMNS,
    _atomic_write,
    _schema_signature,
)
from .models import canonical_sha256


SCHEMA_VERSION = "HyperliquidPartitionEligibilityManifestV1"
EXPECTED_SCHEMA_SIGNATURE = (
    "local_time:string|block_time:string|block_number:int64|events:string|_src:string"
)
HOURLY_RE = re.compile(
    r"node_fills_by_block_hourly_(?P<date>\d{8})_(?P<hour>\d{1,2})\.parquet"
)
MAX_HOURLY_FILES = 512
MAX_HOURLY_BYTES = 16 * 1024**3
KNOWN_QUARANTINE_FILE = "node_fills_by_block_hourly_20250727_11.parquet"
KNOWN_MISSING_HEIGHTS = (676_713_999, 676_714_000)
RAW_QUARANTINE_START = datetime(2025, 7, 27, 11, tzinfo=timezone.utc)
RAW_QUARANTINE_END = datetime(2025, 7, 27, 12, tzinfo=timezone.utc)


def _utc_text(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def candidate_exclusion_interval(
    *, lookback: timedelta, outcome_horizon: timedelta
) -> dict[str, str]:
    if lookback < timedelta(0) or outcome_horizon < timedelta(0):
        raise MirrorContractError("negative_experiment_window")
    return {
        "start_inclusive": _utc_text(RAW_QUARANTINE_START - outcome_horizon),
        "end_exclusive": _utc_text(RAW_QUARANTINE_END + lookback),
    }


def _partition_key(name: str) -> tuple[datetime, str]:
    match = HOURLY_RE.fullmatch(name)
    if match is None:
        raise MirrorContractError(f"not_hourly_file:{name}")
    value = datetime.strptime(
        f"{match.group('date')}{int(match.group('hour')):02d}", "%Y%m%d%H"
    ).replace(tzinfo=timezone.utc)
    return value, name


def select_hourly_files(metadata_report: dict[str, Any]) -> list[dict[str, Any]]:
    entries = metadata_report.get("entries")
    if not isinstance(entries, list):
        raise MirrorContractError("metadata_entries_missing")
    selected = [
        row
        for row in entries
        if isinstance(row, dict)
        and row.get("family") == "hourly"
        and isinstance(row.get("file"), str)
    ]
    selected.sort(key=lambda row: _partition_key(str(row["file"])))
    if not selected or len(selected) > MAX_HOURLY_FILES:
        raise MirrorContractError(f"hourly_file_count_out_of_bounds:{len(selected)}")
    names = [str(row["file"]) for row in selected]
    if len(set(names)) != len(names):
        raise MirrorContractError("duplicate_hourly_partition")
    if sum(int(row.get("bytes", 0)) for row in selected) > MAX_HOURLY_BYTES:
        raise MirrorContractError("hourly_bytes_out_of_bounds")
    if KNOWN_QUARANTINE_FILE not in names:
        raise MirrorContractError("known_quarantine_partition_missing")
    for row in selected:
        name = str(row["file"])
        if row.get("schema_signature") != EXPECTED_SCHEMA_SIGNATURE:
            raise MirrorContractError(f"metadata_schema_mismatch:{name}")
        if row.get("hourly_partition_status") != "PASS_METADATA_PARTITION":
            raise MirrorContractError(f"metadata_partition_status_failed:{name}")
        if not isinstance(row.get("rows"), int) or int(row["rows"]) <= 0:
            raise MirrorContractError(f"metadata_rows_invalid:{name}")
        for field in ("min_block_number", "max_block_number"):
            if not isinstance(row.get(field), int):
                raise MirrorContractError(f"metadata_block_extrema_missing:{name}:{field}")
    return selected


def scan_hourly_files(
    parquet_root: Path,
    file_specs: Iterable[dict[str, Any]],
    *,
    batch_size: int = 65_536,
) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    root = parquet_root.resolve()
    specs = list(file_specs)
    if not specs or len(specs) > MAX_HOURLY_FILES:
        raise MirrorContractError(f"hourly_file_count_out_of_bounds:{len(specs)}")
    paths = [(root / str(spec["file"])).resolve() for spec in specs]
    if any(not path.is_relative_to(root) or not path.is_file() for path in paths):
        raise MirrorContractError("hourly_file_outside_root_or_missing")
    if sum(path.stat().st_size for path in paths) > MAX_HOURLY_BYTES:
        raise MirrorContractError("hourly_bytes_out_of_bounds")

    observations: list[dict[str, Any]] = []
    for spec, path in zip(specs, paths):
        errors: set[str] = set()
        parquet_file = pq.ParquetFile(path)
        if tuple(parquet_file.schema_arrow.names) != REQUIRED_COLUMNS:
            errors.add("UNEXPECTED_COLUMNS")
        if _schema_signature(parquet_file.schema_arrow) != EXPECTED_SCHEMA_SIGNATURE:
            errors.add("UNEXPECTED_SCHEMA")
        row_count = 0
        first_block: int | None = None
        last_block: int | None = None
        first_time: str | None = None
        last_time: str | None = None
        sources: set[str] = set()
        match = HOURLY_RE.fullmatch(path.name)
        expected_source = f"{int(match.group('hour'))}.lz4" if match else None
        if not errors:
            for batch in parquet_file.iter_batches(
                batch_size=batch_size,
                columns=["block_time", "block_number", "_src"],
            ):
                block_values = batch.column("block_number").to_pylist()
                time_values = batch.column("block_time").to_pylist()
                source_values = batch.column("_src").to_pylist()
                for block_raw, time_raw, source_raw in zip(
                    block_values, time_values, source_values
                ):
                    row_count += 1
                    if not isinstance(block_raw, int) or isinstance(block_raw, bool):
                        errors.add("BLOCK_NUMBER_INVALID")
                        continue
                    block = int(block_raw)
                    time_text = str(time_raw)
                    source_text = str(source_raw)
                    if len(sources) < 10:
                        sources.add(source_text)
                    if source_text != expected_source:
                        errors.add("SOURCE_PARTITION_MISMATCH")
                    if first_block is None:
                        first_block = block
                        first_time = time_text
                    elif last_block is not None and block <= last_block:
                        errors.add("BLOCK_NUMBER_NOT_STRICTLY_INCREASING")
                    if last_time is not None and time_text < last_time:
                        errors.add("BLOCK_TIME_DECREASED")
                    last_block = block
                    last_time = time_text

        if sources != {expected_source}:
            errors.add("SOURCE_PARTITION_MISMATCH")
        if row_count != int(spec["rows"]):
            errors.add("ROW_COUNT_METADATA_MISMATCH")
        if first_block != int(spec["min_block_number"]):
            errors.add("MIN_BLOCK_METADATA_MISMATCH")
        if last_block != int(spec["max_block_number"]):
            errors.add("MAX_BLOCK_METADATA_MISMATCH")
        observations.append(
            {
                "file": path.name,
                "partition_start_utc": _utc_text(_partition_key(path.name)[0]),
                "compressed_bytes": path.stat().st_size,
                "rows": row_count,
                "first_block": first_block,
                "last_block": last_block,
                "first_block_time": first_time,
                "last_block_time": last_time,
                "source_values": sorted(sources),
                "content_contract_pass": not errors,
                "errors": sorted(set(errors)),
            }
        )
    return observations


def classify_boundaries(
    observations: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    rows = list(observations)
    boundaries: list[dict[str, Any]] = []
    for left, right in zip(rows, rows[1:]):
        left_last = left.get("last_block")
        right_first = right.get("first_block")
        if not isinstance(left_last, int) or not isinstance(right_first, int):
            status = "BOUNDARY_UNAVAILABLE"
            missing: list[int] = []
        elif right_first == left_last + 1:
            status = "CONTIGUOUS"
            missing = []
        elif right_first <= left_last:
            status = "OVERLAP_OR_REORDER"
            missing = []
        else:
            count = right_first - left_last - 1
            missing = list(range(left_last + 1, right_first)) if count <= 100 else []
            status = (
                "KNOWN_QUARANTINED_GAP"
                if tuple(missing) == KNOWN_MISSING_HEIGHTS
                and left.get("file") == KNOWN_QUARANTINE_FILE
                else "UNKNOWN_GAP"
            )
        boundaries.append(
            {
                "left_file": left.get("file"),
                "right_file": right.get("file"),
                "left_last_block": left_last,
                "right_first_block": right_first,
                "status": status,
                "missing_heights": missing,
            }
        )
    return boundaries


def build_manifest(
    *,
    metadata_report: dict[str, Any],
    observations: Iterable[dict[str, Any]],
    lookback: timedelta = timedelta(0),
    outcome_horizon: timedelta = timedelta(0),
) -> dict[str, Any]:
    specs = select_hourly_files(metadata_report)
    rows = list(observations)
    expected_names = [str(row["file"]) for row in specs]
    if [row.get("file") for row in rows] != expected_names:
        raise MirrorContractError("observation_file_set_or_order_mismatch")
    boundaries = classify_boundaries(rows)
    fatal_boundary_files: set[str] = set()
    for boundary in boundaries:
        if boundary["status"] not in {"CONTIGUOUS", "KNOWN_QUARANTINED_GAP"}:
            fatal_boundary_files.update(
                (str(boundary["left_file"]), str(boundary["right_file"]))
            )

    partitions: list[dict[str, Any]] = []
    preceding_boundary = {
        str(boundary["right_file"]): str(boundary["status"])
        for boundary in boundaries
    }
    for index, row in enumerate(rows):
        file_name = str(row["file"])
        reasons: list[str] = []
        if not row.get("content_contract_pass"):
            reasons.append("CONTENT_CONTRACT_FAILED")
        if file_name == KNOWN_QUARANTINE_FILE:
            reasons.append("KNOWN_SOURCE_GAP_PARTITION")
        if file_name in fatal_boundary_files:
            reasons.append("UNRESOLVED_ADJACENT_BOUNDARY")
        partitions.append(
            {
                **row,
                "preceding_boundary_status": (
                    "NOT_APPLICABLE_FIRST_PARTITION"
                    if index == 0
                    else preceding_boundary[file_name]
                ),
                "canonical_eligible": not reasons,
                "eligibility_reasons": reasons or ["STRUCTURAL_PROOF_PASS"],
            }
        )

    eligible_count = sum(bool(row["canonical_eligible"]) for row in partitions)
    unexpected_boundaries = [
        row
        for row in boundaries
        if row["status"] not in {"CONTIGUOUS", "KNOWN_QUARANTINED_GAP"}
    ]
    complete = len(rows) == len(specs)
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "authority": AUTHORITY,
        "global_canonical": False,
        "runtime_authority": "NONE",
        "strategy_authority": "NONE",
        "future_outcomes_read": False,
        "blind_union_allowed": False,
        "selected_family": "hourly",
        "source_commit": metadata_report.get("source_commit"),
        "metadata_manifest_payload_sha256": metadata_report.get(
            "manifest_payload_sha256"
        ),
        "experiment_window": {
            "lookback_seconds": int(lookback.total_seconds()),
            "outcome_horizon_seconds": int(outcome_horizon.total_seconds()),
        },
        "known_quarantine": {
            "file": KNOWN_QUARANTINE_FILE,
            "raw_interval": {
                "start_inclusive": _utc_text(RAW_QUARANTINE_START),
                "end_exclusive": _utc_text(RAW_QUARANTINE_END),
            },
            "missing_heights": list(KNOWN_MISSING_HEIGHTS),
            "candidate_exclusion_interval": candidate_exclusion_interval(
                lookback=lookback, outcome_horizon=outcome_horizon
            ),
            "synthetic_fill_allowed": False,
        },
        "summary": {
            "audit_complete": complete,
            "partition_count": len(partitions),
            "scanned_compressed_bytes": sum(
                int(row.get("compressed_bytes", 0)) for row in partitions
            ),
            "scanned_rows": sum(int(row.get("rows", 0)) for row in partitions),
            "eligible_partition_count": eligible_count,
            "quarantined_partition_count": len(partitions) - eligible_count,
            "boundary_count": len(boundaries),
            "unexpected_boundary_count": len(unexpected_boundaries),
            "decision": (
                "ELIGIBLE_PARTITIONS_AVAILABLE_WITH_KNOWN_GAP_QUARANTINED"
                if complete and eligible_count and not unexpected_boundaries
                else "PARTITION_ELIGIBILITY_FAILED_CLOSED"
            ),
        },
        "boundaries": boundaries,
        "partitions": partitions,
        "invariants": {
            "raw_files_rewritten": False,
            "events_column_read": False,
            "outcomes_read": False,
            "collector_changed": False,
            "v4_changed": False,
        },
    }
    report["payload_sha256"] = canonical_sha256(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build a fail-closed eligibility manifest for Hyperliquid hourly partitions"
    )
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--metadata-report", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--lookback-minutes", type=int, default=0)
    parser.add_argument("--outcome-horizon-minutes", type=int, default=0)
    args = parser.parse_args()
    try:
        metadata = json.loads(args.metadata_report.read_text())
        specs = select_hourly_files(metadata)
        observations = scan_hourly_files(
            args.root.resolve() / "data" / "data", specs
        )
        report = build_manifest(
            metadata_report=metadata,
            observations=observations,
            lookback=timedelta(minutes=args.lookback_minutes),
            outcome_horizon=timedelta(minutes=args.outcome_horizon_minutes),
        )
    except (OSError, ImportError, json.JSONDecodeError, MirrorContractError) as exc:
        report = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "authority": AUTHORITY,
            "global_canonical": False,
            "runtime_authority": "NONE",
            "strategy_authority": "NONE",
            "future_outcomes_read": False,
            "summary": {"decision": "PARTITION_ELIGIBILITY_FAILED_CLOSED"},
            "error": str(exc),
            "invariants": {"collector_changed": False, "v4_changed": False},
        }
        report["payload_sha256"] = canonical_sha256(report)
    _atomic_write(args.report, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(
        json.dumps(
            {
                "report": str(args.report),
                "decision": report["summary"]["decision"],
                "eligible_partition_count": report.get("summary", {}).get(
                    "eligible_partition_count"
                ),
                "payload_sha256": report["payload_sha256"],
            },
            sort_keys=True,
        )
    )
    return 0 if report["summary"]["decision"] == "ELIGIBLE_PARTITIONS_AVAILABLE_WITH_KNOWN_GAP_QUARANTINED" else 2


if __name__ == "__main__":
    raise SystemExit(main())

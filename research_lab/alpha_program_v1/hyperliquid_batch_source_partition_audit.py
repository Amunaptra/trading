from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
from collections import defaultdict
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


SCHEMA_VERSION = "HyperliquidBatchSourcePartitionManifestV1"
IDENTITY_VERSION = "SourcePartitionRawIdentityV1"
EXPECTED_SCHEMA_SIGNATURE = (
    "local_time:timestamp[ns]|block_time:timestamp[ns]|block_number:int64|events:string|_src:string"
)
SOURCE_RE = re.compile(
    r"^node_fills_by_block/hourly/(?P<date>\d{8})/(?P<hour>\d{1,2})\.lz4$"
)
MAX_FILES = 681
MAX_COMPRESSED_BYTES = 70 * 1024**3
MIN_REQUIRED_RUN_HOURS = 31 * 24
BOUNDARY_TOLERANCE_NS = 2_000_000_000


def parse_source_hour(value: Any) -> tuple[str, datetime]:
    if not isinstance(value, str):
        raise MirrorContractError("source_partition_not_string")
    match = SOURCE_RE.fullmatch(value)
    if match is None:
        raise MirrorContractError(f"source_partition_invalid:{value}")
    hour = int(match.group("hour"))
    if not 0 <= hour <= 23:
        raise MirrorContractError(f"source_partition_hour_invalid:{value}")
    start = datetime.strptime(
        f"{match.group('date')}{hour:02d}", "%Y%m%d%H"
    ).replace(tzinfo=timezone.utc)
    key = f"node_fills_by_block/hourly/{match.group('date')}/{hour}.lz4"
    return key, start


def _identity_ipc_sha256(table: Any) -> str:
    import pyarrow as pa

    sink = io.BytesIO()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        writer.write_table(table, max_chunksize=65_536)
    return hashlib.sha256(sink.getbuffer()).hexdigest()


def source_partition_identity(table: Any, *, source: str, file_name: str) -> dict[str, Any]:
    import pyarrow as pa
    import pyarrow.compute as pc

    normalized_source, start = parse_source_hour(source)
    if table.num_rows <= 0:
        raise MirrorContractError(f"source_partition_empty:{file_name}:{source}")
    indices = pc.sort_indices(table, sort_keys=[("block_number", "ascending")])
    ordered = table.take(indices)
    blocks = ordered.column("block_number").combine_chunks().to_numpy(zero_copy_only=False)
    if len(blocks) > 1 and not bool(((blocks[1:] - blocks[:-1]) > 0).all()):
        raise MirrorContractError(f"source_partition_duplicate_block:{file_name}:{source}")
    time_ns = pc.cast(ordered.column("block_time").combine_chunks(), pa.int64()).to_numpy(
        zero_copy_only=False
    )
    if len(time_ns) > 1 and not bool(((time_ns[1:] - time_ns[:-1]) >= 0).all()):
        raise MirrorContractError(f"source_partition_time_decrease:{file_name}:{source}")
    start_ns = int(start.timestamp()) * 1_000_000_000
    end_ns = int((start + timedelta(hours=1)).timestamp()) * 1_000_000_000
    if int(time_ns[0]) < start_ns - BOUNDARY_TOLERANCE_NS or int(time_ns[-1]) >= end_ns:
        raise MirrorContractError(f"source_partition_time_escape:{file_name}:{source}")
    events = ordered.column("events").combine_chunks()
    if events.null_count:
        raise MirrorContractError(f"source_partition_null_events:{file_name}:{source}")
    identity_table = pa.table(
        {
            "block_number": pa.array(blocks, type=pa.int64()),
            "block_time_ns": pa.array(time_ns, type=pa.int64()),
            "events": events,
        }
    )
    return {
        "identity_version": IDENTITY_VERSION,
        "source": normalized_source,
        "partition_start_utc": start.isoformat().replace("+00:00", "Z"),
        "file": file_name,
        "rows": ordered.num_rows,
        "first_block": int(blocks[0]),
        "last_block": int(blocks[-1]),
        "first_block_time_ns": int(time_ns[0]),
        "last_block_time_ns": int(time_ns[-1]),
        "raw_identity_sha256": _identity_ipc_sha256(identity_table),
        "content_contract_pass": True,
    }


def select_batch_specs(metadata_report: dict[str, Any]) -> list[dict[str, Any]]:
    entries = metadata_report.get("entries")
    if not isinstance(entries, list):
        raise MirrorContractError("metadata_entries_missing")
    selected = sorted(
        (row for row in entries if isinstance(row, dict) and row.get("family") == "batch_upto"),
        key=lambda row: str(row.get("file")),
    )
    if len(selected) != MAX_FILES:
        raise MirrorContractError(f"batch_file_count_not_frozen:{len(selected)}")
    if sum(int(row.get("bytes", 0)) for row in selected) > MAX_COMPRESSED_BYTES:
        raise MirrorContractError("batch_compressed_bytes_out_of_bounds")
    for row in selected:
        if row.get("schema_signature") != EXPECTED_SCHEMA_SIGNATURE:
            raise MirrorContractError(f"batch_metadata_schema_mismatch:{row.get('file')}")
    return selected


def scan_batch_files(
    parquet_root: Path,
    specs: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    root = parquet_root.resolve()
    selected = list(specs)
    paths = [(root / str(row["file"])).resolve() for row in selected]
    if len(paths) != MAX_FILES or len(set(paths)) != len(paths):
        raise MirrorContractError("batch_explicit_file_set_invalid")
    if any(not path.is_relative_to(root) or not path.is_file() for path in paths):
        raise MirrorContractError("batch_file_outside_root_or_missing")
    observations: list[dict[str, Any]] = []
    for file_index, path in enumerate(paths, start=1):
        parquet_file = pq.ParquetFile(path)
        if tuple(parquet_file.schema_arrow.names) != REQUIRED_COLUMNS:
            raise MirrorContractError(f"batch_columns_invalid:{path.name}")
        if _schema_signature(parquet_file.schema_arrow) != EXPECTED_SCHEMA_SIGNATURE:
            raise MirrorContractError(f"batch_schema_invalid:{path.name}")
        table = parquet_file.read(columns=["block_time", "block_number", "events", "_src"])
        sources = sorted(value.as_py() for value in pc.unique(table.column("_src")) if value.as_py() is not None)
        if not sources:
            raise MirrorContractError(f"batch_source_missing:{path.name}")
        for source in sources:
            partition = table.filter(pc.equal(table.column("_src"), source)).drop(["_src"])
            try:
                observation = source_partition_identity(
                    partition, source=source, file_name=path.name
                )
            except MirrorContractError as exc:
                normalized_source, start = parse_source_hour(source)
                observation = {
                    "identity_version": IDENTITY_VERSION,
                    "source": normalized_source,
                    "partition_start_utc": start.isoformat().replace("+00:00", "Z"),
                    "file": path.name,
                    "rows": partition.num_rows,
                    "content_contract_pass": False,
                    "error": str(exc),
                }
            observations.append(observation)
        if file_index == 1 or file_index % 25 == 0 or file_index == len(paths):
            print(
                json.dumps(
                    {
                        "progress_files": file_index,
                        "total_files": len(paths),
                        "source_occurrences": len(observations),
                        "current_file": path.name,
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
    return observations


def _verified_runs(partitions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    eligible = sorted(
        datetime.fromisoformat(row["partition_start_utc"].replace("Z", "+00:00"))
        for row in partitions
        if row["eligible"]
    )
    if not eligible:
        return []
    runs: list[list[datetime]] = [[eligible[0]]]
    for current in eligible[1:]:
        if current == runs[-1][-1] + timedelta(hours=1):
            runs[-1].append(current)
        else:
            runs.append([current])
    return [
        {
            "start_inclusive": run[0].isoformat().replace("+00:00", "Z"),
            "end_exclusive": (run[-1] + timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
            "hours": len(run),
            "meets_31_day_requirement": len(run) >= MIN_REQUIRED_RUN_HOURS,
        }
        for run in runs
    ]


def build_manifest(
    *, metadata_report: dict[str, Any], observations: list[dict[str, Any]]
) -> dict[str, Any]:
    by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in observations:
        by_source[row["source"]].append(row)
    partitions: list[dict[str, Any]] = []
    for source, copies in sorted(
        by_source.items(), key=lambda item: item[1][0]["partition_start_utc"]
    ):
        ordered = sorted(copies, key=lambda row: row["file"])
        valid = [row for row in ordered if row.get("content_contract_pass")]
        invalid = [row for row in ordered if not row.get("content_contract_pass")]
        identities = sorted({row["raw_identity_sha256"] for row in valid})
        shapes = sorted({(row["rows"], row["first_block"], row["last_block"]) for row in valid})
        equivalent = not invalid and len(identities) == 1 and len(shapes) == 1
        if invalid:
            status = "SOURCE_PARTITION_CONTENT_INVALID"
        elif equivalent:
            status = "EQUIVALENT_REPLICAS_LOGICAL_OWNER_SELECTED"
        else:
            status = "RAW_SOURCE_PARTITION_MISMATCH_REVIEW_REQUIRED"
        partitions.append(
            {
                "source": source,
                "partition_start_utc": ordered[0]["partition_start_utc"],
                "eligible": equivalent,
                "status": status,
                "logical_owner": ordered[0]["file"] if equivalent else None,
                "copy_count": len(ordered),
                "rows": ordered[0]["rows"] if equivalent else None,
                "first_block": ordered[0]["first_block"] if equivalent else None,
                "last_block": ordered[0]["last_block"] if equivalent else None,
                "raw_identity_sha256": identities[0] if equivalent else None,
                "copies": ordered,
            }
        )
    runs = _verified_runs(partitions)
    max_run = max((run["hours"] for run in runs), default=0)
    conflicts = sum(not row["eligible"] for row in partitions)
    decision = (
        "SOURCE_PARTITION_MANIFEST_READY_31D_RUN_AVAILABLE"
        if max_run >= MIN_REQUIRED_RUN_HOURS
        else "SOURCE_PARTITION_MANIFEST_BLOCKED"
    )
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "authority": AUTHORITY,
        "global_canonical": False,
        "runtime_authority": "NONE",
        "strategy_authority": "NONE",
        "future_outcomes_read": False,
        "source_commit": metadata_report.get("source_commit"),
        "metadata_manifest_payload_sha256": metadata_report.get("manifest_payload_sha256"),
        "selection_contract": {
            "logical_key": "_src",
            "identity_version": IDENTITY_VERSION,
            "owner_rule": "LEXICOGRAPHICALLY_SMALLEST_PHYSICAL_BASENAME",
            "minimum_required_run_hours": MIN_REQUIRED_RUN_HOURS,
        },
        "summary": {
            "decision": decision,
            "physical_file_count": len({row["file"] for row in observations}),
            "physical_source_occurrence_count": len(observations),
            "logical_source_partition_count": len(partitions),
            "eligible_source_partition_count": len(partitions) - conflicts,
            "conflicting_source_partition_count": conflicts,
            "verified_run_count": len(runs),
            "longest_verified_run_hours": max_run,
            "fill_prerequisite_31d_pass": max_run >= MIN_REQUIRED_RUN_HOURS,
            "oi_prerequisite_pass": False,
            "event_study_ready": False,
        },
        "verified_runs": runs,
        "partitions": partitions,
        "invariants": {
            "raw_files_rewritten": False,
            "liquidation_events_parsed": False,
            "price_or_oi_outcomes_read": False,
            "collector_changed": False,
            "v4_changed": False,
        },
    }
    report["payload_sha256"] = canonical_sha256(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit Hyperliquid batch files by row-level source hour")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--metadata-report", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        metadata = json.loads(args.metadata_report.read_text())
        specs = select_batch_specs(metadata)
        observations = scan_batch_files(args.root.resolve() / "data" / "data", specs)
        report = build_manifest(metadata_report=metadata, observations=observations)
    except (OSError, json.JSONDecodeError, MirrorContractError) as exc:
        report = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "authority": AUTHORITY,
            "global_canonical": False,
            "runtime_authority": "NONE",
            "strategy_authority": "NONE",
            "future_outcomes_read": False,
            "summary": {"decision": "LOCAL_EVIDENCE_INVALID", "error": str(exc)},
            "invariants": {"collector_changed": False, "v4_changed": False},
        }
        report["payload_sha256"] = canonical_sha256(report)
    _atomic_write(args.report, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(
        json.dumps(
            {
                "report": str(args.report),
                "decision": report["summary"]["decision"],
                "payload_sha256": report["payload_sha256"],
            },
            sort_keys=True,
        )
    )
    return 2 if report["summary"]["decision"] == "LOCAL_EVIDENCE_INVALID" else 0


if __name__ == "__main__":
    raise SystemExit(main())

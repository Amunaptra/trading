from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable, Iterator

from .models import canonical_sha256


SCHEMA_VERSION = "HyperliquidMirrorMetadataProfileV1"
LIQUIDATION_SCHEMA_VERSION = "LiquidationTagSchemaV1"
AUTHORITY = "THIRD_PARTY_SCHEMA_MIRROR_ONLY"
SOURCE_COMMIT = "754fe22c46b1e061d3594c75815c9e672001964a"
FROZEN_PARQUET_BYTES = 113_800_584_822
MAX_PROFILE_FILES = 2_000
MAX_PROFILE_BYTES = 200 * 1024**3

HOURLY_RE = re.compile(
    r"^node_fills_by_block_hourly_(?P<date>\d{8})_(?P<hour>\d{1,2})\.parquet$"
)
FAMILY_PATTERNS = (
    ("hourly", HOURLY_RE),
    ("batch_upto", re.compile(r"^batch_upto_.+\.parquet$")),
    ("fills_batch", re.compile(r"^fills_batch_1_.+\.parquet$")),
    ("universal", re.compile(r"^universal_data_.+\.parquet$")),
)
TIMESTAMP_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})[T ](?P<time>\d{2}:\d{2}:\d{2})"
    r"(?:\.(?P<fraction>\d{1,9}))?$"
)
REQUIRED_COLUMNS = ("local_time", "block_time", "block_number", "events", "_src")


class MirrorContractError(RuntimeError):
    pass


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        prefix=path.name + ".",
        suffix=".partial",
        dir=path.parent,
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def classify_file(name: str) -> str:
    for family, pattern in FAMILY_PATTERNS:
        if pattern.fullmatch(name):
            return family
    return "unknown"


def timestamp_ns(value: Any) -> int:
    if isinstance(value, datetime):
        current = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        current = current.astimezone(timezone.utc)
        trailing_ns = int(getattr(current, "nanosecond", 0))
        return (
            int(current.timestamp()) * 1_000_000_000
            + current.microsecond * 1_000
            + trailing_ns
        )
    text = value.decode() if isinstance(value, bytes) else str(value)
    match = TIMESTAMP_RE.fullmatch(text)
    if not match:
        raise MirrorContractError(f"ambiguous_timestamp:{text}")
    base = datetime.fromisoformat(f"{match.group('date')}T{match.group('time')}").replace(
        tzinfo=timezone.utc
    )
    fraction = (match.group("fraction") or "").ljust(9, "0")
    return int(base.timestamp()) * 1_000_000_000 + int(fraction or "0")


def _decimal_positive(value: Any) -> bool:
    try:
        return Decimal(str(value)).is_finite() and Decimal(str(value)) > 0
    except (InvalidOperation, TypeError, ValueError):
        return False


def classify_liquidation_fill(
    *,
    block_number: int,
    envelope_block_time_ns: int,
    raw_event: Any,
) -> dict[str, Any]:
    if not isinstance(raw_event, list) or len(raw_event) != 2:
        return {"status": "INVALID_FILL_ENVELOPE", "reasons": ["event_not_address_fill_pair"]}
    address, fill = raw_event
    if not isinstance(fill, dict):
        return {"status": "INVALID_FILL_ENVELOPE", "reasons": ["fill_not_object"]}
    liquidation = fill.get("liquidation")
    if liquidation is None:
        return {"status": "NOT_LIQUIDATION_INSUFFICIENT_EVIDENCE", "reasons": []}
    reasons: list[str] = []
    if not isinstance(liquidation, dict):
        reasons.append("liquidation_not_object")
        liquidation = {}
    user = liquidation.get("liquidatedUser")
    method = liquidation.get("method")
    mark_px = liquidation.get("markPx")
    if not isinstance(user, str) or not user.strip():
        reasons.append("liquidated_user_invalid")
    if not isinstance(address, str) or not address.strip():
        reasons.append("address_invalid")
    if method not in {"market", "backstop"}:
        reasons.append("liquidation_method_invalid")
    if not _decimal_positive(mark_px):
        reasons.append("liquidation_mark_px_invalid")
    if not isinstance(fill.get("coin"), str) or not fill["coin"].strip():
        reasons.append("coin_invalid")
    if fill.get("side") not in {"A", "B"}:
        reasons.append("side_invalid")
    if not _decimal_positive(fill.get("px")):
        reasons.append("price_invalid")
    if not _decimal_positive(fill.get("sz")):
        reasons.append("size_invalid")
    event_time = fill.get("time")
    if not isinstance(event_time, int) or isinstance(event_time, bool) or event_time <= 0:
        reasons.append("event_time_invalid")
    if not isinstance(block_number, int) or isinstance(block_number, bool) or block_number < 0:
        reasons.append("block_number_invalid")
    if all(fill.get(key) in (None, "") for key in ("hash", "oid", "tid")):
        reasons.append("identity_missing")
    if reasons:
        return {"status": "SCHEMA_INVALID_LIQUIDATION_CANDIDATE", "reasons": reasons}
    identity_payload = {
        "block_number": block_number,
        "address": address,
        "fill": fill,
    }
    liquidated_leg = address.strip().casefold() == user.strip().casefold()
    return {
        "status": (
            "SCHEMA_VALID_LIQUIDATION_LIQUIDATED_LEG"
            if liquidated_leg
            else "SCHEMA_VALID_LIQUIDATION_COUNTERPARTY_LEG"
        ),
        "event": {
            "schema_version": LIQUIDATION_SCHEMA_VERSION,
            "event_identity_sha256": canonical_sha256(identity_payload),
            "block_number": block_number,
            "block_time_ns": envelope_block_time_ns,
            "address": address,
            "coin": fill["coin"],
            "fill_side": fill["side"],
            "price": str(fill["px"]),
            "size": str(fill["sz"]),
            "event_time_ms": event_time,
            "hash": fill.get("hash"),
            "oid": fill.get("oid"),
            "tid": fill.get("tid"),
            "liquidated_user": user,
            "liquidation_method": method,
            "liquidation_mark_px": str(mark_px),
            "liquidated_position_side": None,
            "authority": AUTHORITY,
            "canonical": False,
        },
    }


def _column_stats(parquet_file: Any, column: str) -> tuple[Any, Any] | None:
    names = parquet_file.schema_arrow.names
    if column not in names:
        return None
    index = names.index(column)
    lows: list[Any] = []
    highs: list[Any] = []
    for row_group in range(parquet_file.metadata.num_row_groups):
        stats = parquet_file.metadata.row_group(row_group).column(index).statistics
        if stats is None or not stats.has_min_max:
            return None
        lows.append(stats.min)
        highs.append(stats.max)
    return min(lows), max(highs)


def _schema_signature(schema: Any) -> str:
    return "|".join(f"{field.name}:{field.type}" for field in schema)


def _interval_summary(entries: list[dict[str, Any]]) -> dict[str, Any]:
    intervals = sorted(
        (int(row["min_block_number"]), int(row["max_block_number"]), row["file"])
        for row in entries
        if row.get("min_block_number") is not None and row.get("max_block_number") is not None
    )
    if not intervals:
        return {
            "interval_count": 0,
            "merged_interval_count": 0,
            "overlapping_file_starts": 0,
            "gap_count": 0,
            "missing_block_count": 0,
            "gaps": [],
        }
    merged: list[list[int]] = []
    overlaps = 0
    for start, end, _name in intervals:
        if not merged or start > merged[-1][1] + 1:
            merged.append([start, end])
        else:
            if start <= merged[-1][1]:
                overlaps += 1
            merged[-1][1] = max(merged[-1][1], end)
    gaps = [
        {"after_block": left[1], "before_block": right[0], "missing_blocks": right[0] - left[1] - 1}
        for left, right in zip(merged, merged[1:])
    ]
    return {
        "interval_count": len(intervals),
        "merged_interval_count": len(merged),
        "first_block": merged[0][0],
        "last_block": merged[-1][1],
        "overlapping_file_starts": overlaps,
        "gap_count": len(gaps),
        "missing_block_count": sum(item["missing_blocks"] for item in gaps),
        "gaps": gaps[:50],
    }


def _hourly_partition_status(name: str, local_stats: tuple[Any, Any] | None, block_stats: tuple[Any, Any] | None) -> str:
    match = HOURLY_RE.fullmatch(name)
    if match is None or local_stats is None or block_stats is None:
        return "NOT_APPLICABLE" if match is None else "MISSING_TIME_STATISTICS"
    start = datetime.strptime(
        f"{match.group('date')}{int(match.group('hour')):02d}", "%Y%m%d%H"
    ).replace(tzinfo=timezone.utc)
    start_ns = int(start.timestamp()) * 1_000_000_000
    end_ns = int((start + timedelta(hours=1)).timestamp()) * 1_000_000_000
    local_min, local_max = (timestamp_ns(value) for value in local_stats)
    block_min, block_max = (timestamp_ns(value) for value in block_stats)
    if not (start_ns <= local_min <= local_max < end_ns):
        return "PARTITION_KEY_VIOLATION_LOCAL_TIME"
    if not (start_ns - 2_000_000_000 <= block_min <= block_max < end_ns):
        return "PARTITION_KEY_VIOLATION_BLOCK_TIME"
    return "PASS_METADATA_PARTITION"


def profile_archive(root: Path, *, max_files: int = MAX_PROFILE_FILES) -> dict[str, Any]:
    import pyarrow.parquet as pq

    root = root.resolve()
    payload_root = root / "data"
    parquet_root = payload_root / "data"
    if not parquet_root.is_dir():
        raise MirrorContractError("parquet_root_missing")
    paths = sorted(parquet_root.glob("*.parquet"))
    if not paths or len(paths) > max_files:
        raise MirrorContractError(f"parquet_file_count_out_of_bounds:{len(paths)}")
    total_bytes = sum(path.stat().st_size for path in paths)
    if total_bytes > MAX_PROFILE_BYTES:
        raise MirrorContractError(f"parquet_bytes_out_of_bounds:{total_bytes}")

    entries: list[dict[str, Any]] = []
    for path in paths:
        parquet_file = pq.ParquetFile(path)
        names = tuple(parquet_file.schema_arrow.names)
        block_stats = _column_stats(parquet_file, "block_number")
        local_stats = _column_stats(parquet_file, "local_time")
        time_stats = _column_stats(parquet_file, "block_time")
        family = classify_file(path.name)
        entry: dict[str, Any] = {
            "file": path.name,
            "family": family,
            "bytes": path.stat().st_size,
            "rows": parquet_file.metadata.num_rows,
            "row_groups": parquet_file.metadata.num_row_groups,
            "schema_signature": _schema_signature(parquet_file.schema_arrow),
            "required_columns_exact": names == REQUIRED_COLUMNS,
            "min_block_number": int(block_stats[0]) if block_stats else None,
            "max_block_number": int(block_stats[1]) if block_stats else None,
            "min_block_time_ns": timestamp_ns(time_stats[0]) if time_stats else None,
            "max_block_time_ns": timestamp_ns(time_stats[1]) if time_stats else None,
            "hourly_partition_status": _hourly_partition_status(path.name, local_stats, time_stats),
        }
        entries.append(entry)

    families: dict[str, Any] = {}
    for family in sorted({entry["family"] for entry in entries}):
        selected = [entry for entry in entries if entry["family"] == family]
        schemas = Counter(entry["schema_signature"] for entry in selected)
        partitions = Counter(entry["hourly_partition_status"] for entry in selected)
        families[family] = {
            "files": len(selected),
            "bytes": sum(entry["bytes"] for entry in selected),
            "rows_including_overlaps": sum(entry["rows"] for entry in selected),
            "row_groups": sum(entry["row_groups"] for entry in selected),
            "schema_counts": dict(sorted(schemas.items())),
            "hourly_partition_status_counts": dict(sorted(partitions.items())),
            "block_interval_summary": _interval_summary(selected),
        }

    non_data = sorted(
        (
            {
                "path": path.relative_to(payload_root).as_posix(),
                "bytes": path.stat().st_size,
                "classification": (
                    "DOWNLOAD_CACHE_EXCLUDED"
                    if ".cache" in path.relative_to(payload_root).parts
                    else "NON_DATA_ARTIFACT_EXCLUDED"
                ),
            }
            for path in payload_root.rglob("*")
            if path.is_file() and path.suffix != ".parquet"
        ),
        key=lambda row: row["path"],
    )
    import_contract_path = root / "import_contract.json"
    import_contract = json.loads(import_contract_path.read_text()) if import_contract_path.exists() else {}
    provenance_ok = (
        import_contract.get("source_commit") == SOURCE_COMMIT
        and import_contract.get("verification") == "RSYNC_CHECKSUM_DRY_RUN_NO_DIFFERENCES"
        and import_contract.get("runtime_authority") == "NONE"
    )
    unresolved = not provenance_ok or any(
        family["block_interval_summary"]["overlapping_file_starts"]
        or family["block_interval_summary"]["gap_count"]
        for family in families.values()
    ) or families.get("hourly", {}).get("hourly_partition_status_counts", {}).get(
        "PASS_METADATA_PARTITION", 0
    ) != families.get("hourly", {}).get("files", 0)

    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "authority": AUTHORITY,
        "canonical": False,
        "runtime_authority": "NONE",
        "strategy_authority": "NONE",
        "future_outcomes_read": False,
        "source_repo": "gionuibk/hyperliquid-node-fills-by-block",
        "source_commit": SOURCE_COMMIT,
        "source_import_provenance": "VERIFIED_MIRROR_IMPORT" if provenance_ok else "UNVERIFIED",
        "import_evidence": import_contract.get("evidence_dir"),
        "parquet_file_count": len(paths),
        "parquet_bytes": total_bytes,
        "frozen_viewer_parquet_bytes": FROZEN_PARQUET_BYTES,
        "parquet_bytes_match_frozen_viewer": total_bytes == FROZEN_PARQUET_BYTES,
        "non_data_artifacts": non_data,
        "families": families,
        "canonical_selection": {
            "status": "NOT_READY_REVIEW_REQUIRED" if unresolved else "METADATA_COVERAGE_REVIEW_READY",
            "blind_union_allowed": False,
            "preferred_family": "hourly",
            "universal_family_status": "SCHEMA_DIVERGENT_FAMILY_UNCLASSIFIED",
        },
        "entries": entries,
        "invariants": {
            "raw_files_rewritten": False,
            "events_column_read": False,
            "outcomes_read": False,
            "collector_changed": False,
            "v4_changed": False,
        },
    }
    report["manifest_payload_sha256"] = canonical_sha256(report)
    return report


def _bounded_paths(
    parquet_root: Path,
    paths: Iterable[Path],
    *,
    max_files: int,
    max_compressed_bytes: int,
) -> list[Path]:
    root = parquet_root.resolve()
    selected = [path.resolve() for path in paths]
    if not selected or len(selected) > max_files:
        raise MirrorContractError(f"explicit_file_count_out_of_bounds:{len(selected)}")
    if len(set(selected)) != len(selected):
        raise MirrorContractError("duplicate_explicit_file")
    if any(not path.is_relative_to(root) or not path.is_file() for path in selected):
        raise MirrorContractError("explicit_file_outside_parquet_root_or_missing")
    total = sum(path.stat().st_size for path in selected)
    if total > max_compressed_bytes:
        raise MirrorContractError(f"explicit_file_bytes_out_of_bounds:{total}")
    return selected


def scan_explicit_files(
    parquet_root: Path,
    paths: Iterable[Path],
    *,
    max_files: int = 4,
    max_compressed_bytes: int = 2 * 1024**3,
    max_block_rows: int = 250_000,
    max_output_events: int = 10_000,
    batch_size: int = 1_024,
) -> dict[str, Any]:
    import pyarrow.parquet as pq

    selected = _bounded_paths(
        parquet_root,
        paths,
        max_files=max_files,
        max_compressed_bytes=max_compressed_bytes,
    )
    counters: Counter[str] = Counter()
    events: list[dict[str, Any]] = []
    block_rows = 0
    invalid_samples: list[dict[str, Any]] = []
    for path in selected:
        parquet_file = pq.ParquetFile(path)
        if tuple(parquet_file.schema_arrow.names) != REQUIRED_COLUMNS:
            raise MirrorContractError(f"unexpected_columns:{path.name}")
        for batch in parquet_file.iter_batches(
            batch_size=batch_size,
            columns=["block_time", "block_number", "events"],
        ):
            for row in batch.to_pylist():
                block_rows += 1
                if block_rows > max_block_rows:
                    raise MirrorContractError("max_block_rows_exceeded")
                try:
                    raw_events = json.loads(row["events"])
                except (TypeError, json.JSONDecodeError) as exc:
                    raise MirrorContractError(f"events_json_invalid:{path.name}") from exc
                if not isinstance(raw_events, list):
                    raise MirrorContractError(f"events_not_list:{path.name}")
                block_time = timestamp_ns(row["block_time"])
                for raw_event in raw_events:
                    result = classify_liquidation_fill(
                        block_number=int(row["block_number"]),
                        envelope_block_time_ns=block_time,
                        raw_event=raw_event,
                    )
                    counters[result["status"]] += 1
                    if result["status"] == "SCHEMA_VALID_LIQUIDATION_LIQUIDATED_LEG":
                        events.append(result["event"])
                        if len(events) > max_output_events:
                            raise MirrorContractError("max_output_events_exceeded")
                    elif result["status"] == "SCHEMA_INVALID_LIQUIDATION_CANDIDATE" and len(invalid_samples) < 50:
                        invalid_samples.append({"file": path.name, **result})
    payload: dict[str, Any] = {
        "schema_version": "HyperliquidMirrorBoundedLiquidationScanV1",
        "authority": AUTHORITY,
        "canonical": False,
        "runtime_authority": "NONE",
        "strategy_authority": "NONE",
        "future_outcomes_read": False,
        "files": [path.name for path in selected],
        "compressed_bytes": sum(path.stat().st_size for path in selected),
        "block_rows": block_rows,
        "status_counts": dict(sorted(counters.items())),
        "invalid_liquidation_samples": invalid_samples,
        "liquidation_events": events,
        "invariants": {
            "raw_files_rewritten": False,
            "price_oi_joined": False,
            "collector_changed": False,
            "v4_changed": False,
        },
    }
    payload["payload_sha256"] = canonical_sha256(payload)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Profile or explicitly scan the local Hyperliquid fill mirror"
    )
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--max-files", type=int, default=MAX_PROFILE_FILES)
    parser.add_argument(
        "--scan-file",
        action="append",
        default=[],
        help="Explicit Parquet basename under data/data; enables bounded liquidation scan mode",
    )
    parser.add_argument("--scan-max-files", type=int, default=4)
    parser.add_argument("--max-compressed-bytes", type=int, default=2 * 1024**3)
    parser.add_argument("--max-block-rows", type=int, default=250_000)
    parser.add_argument("--max-output-events", type=int, default=10_000)
    args = parser.parse_args()
    if args.scan_file:
        if any(Path(name).name != name for name in args.scan_file):
            raise MirrorContractError("scan_file_must_be_basename")
        parquet_root = args.root.resolve() / "data" / "data"
        report = scan_explicit_files(
            parquet_root,
            [parquet_root / name for name in args.scan_file],
            max_files=args.scan_max_files,
            max_compressed_bytes=args.max_compressed_bytes,
            max_block_rows=args.max_block_rows,
            max_output_events=args.max_output_events,
        )
        mode = "bounded_liquidation_scan"
    else:
        report = profile_archive(args.root, max_files=args.max_files)
        mode = "metadata_profile"
    _atomic_write(args.report, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(
        json.dumps(
            {
                "report": str(args.report),
                "mode": mode,
                "parquet_file_count": report.get("parquet_file_count"),
                "parquet_bytes": report.get("parquet_bytes"),
                "canonical_selection": report.get("canonical_selection", {}).get("status"),
                "block_rows": report.get("block_rows"),
                "status_counts": report.get("status_counts"),
                "payload_sha256": report.get("manifest_payload_sha256") or report.get("payload_sha256"),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

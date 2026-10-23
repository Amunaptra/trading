from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .hyperliquid_mirror_measurement import (
    AUTHORITY,
    MirrorContractError,
    REQUIRED_COLUMNS,
    _atomic_write,
    _schema_signature,
    classify_file,
    timestamp_ns,
)
from .models import canonical_sha256


SCHEMA_VERSION = "HyperliquidCanonicalPartitionGateV1"
IDENTITY_VERSION = "BlockEnvelopeIdentityV1"
OFFICIAL_EXPLORER_URL = "https://rpc.hyperliquid.xyz/explorer"
WINDOW_START = 676_713_995
WINDOW_END = 676_714_003
DISPUTED_HEIGHTS = (676_713_999, 676_714_000)
OFFICIAL_HEIGHTS = (676_713_998, 676_713_999, 676_714_000, 676_714_001)
PRIMARY_FILES = (
    "node_fills_by_block_hourly_20250727_11.parquet",
    "node_fills_by_block_hourly_20250727_12.parquet",
)
EXPECTED_SCHEMA_SIGNATURE = (
    "local_time:string|block_time:string|block_number:int64|events:string|_src:string"
)
MAX_FILES = 7
MAX_COMPRESSED_BYTES = 3 * 1024**3


def _parse_events(value: Any, *, file_name: str, height: int) -> list[Any]:
    try:
        events = json.loads(value)
    except (TypeError, json.JSONDecodeError) as exc:
        raise MirrorContractError(f"events_json_invalid:{file_name}:{height}") from exc
    if not isinstance(events, list):
        raise MirrorContractError(f"events_not_list:{file_name}:{height}")
    return events


def block_envelope_identity(
    *, block_number: int, block_time: Any, events: Any, file_name: str = "<memory>"
) -> dict[str, Any]:
    if not isinstance(block_number, int) or isinstance(block_number, bool):
        raise MirrorContractError(f"block_number_invalid:{file_name}")
    parsed_events = _parse_events(events, file_name=file_name, height=block_number)
    block_time_ns = timestamp_ns(block_time)
    payload = {
        "block_number": block_number,
        "block_time_ns": block_time_ns,
        "events": parsed_events,
    }
    return {
        "identity_version": IDENTITY_VERSION,
        "identity_sha256": canonical_sha256(payload),
        "block_number": block_number,
        "block_time_ns": block_time_ns,
        "event_count": len(parsed_events),
    }


def select_audit_files(metadata_report: dict[str, Any]) -> list[dict[str, Any]]:
    entries = metadata_report.get("entries")
    if not isinstance(entries, list):
        raise MirrorContractError("metadata_entries_missing")
    by_name = {row.get("file"): row for row in entries if isinstance(row, dict)}
    missing_primary = [name for name in PRIMARY_FILES if name not in by_name]
    if missing_primary:
        raise MirrorContractError(f"primary_file_missing_from_metadata:{missing_primary}")

    selected_names = set(PRIMARY_FILES)
    for row in entries:
        if not isinstance(row, dict):
            continue
        low = row.get("min_block_number")
        high = row.get("max_block_number")
        if isinstance(low, int) and isinstance(high, int):
            if any(low <= height <= high for height in DISPUTED_HEIGHTS):
                selected_names.add(str(row.get("file")))

    selected = [by_name[name] for name in sorted(selected_names)]
    if len(selected) > MAX_FILES:
        raise MirrorContractError(f"metadata_covering_file_count_out_of_bounds:{len(selected)}")
    if sum(int(row.get("bytes", 0)) for row in selected) > MAX_COMPRESSED_BYTES:
        raise MirrorContractError("metadata_covering_file_bytes_out_of_bounds")
    for row in selected:
        if row.get("schema_signature") != EXPECTED_SCHEMA_SIGNATURE:
            raise MirrorContractError(f"metadata_schema_mismatch:{row.get('file')}")
    return selected


def read_window(
    parquet_root: Path,
    file_specs: Iterable[dict[str, Any]],
    *,
    window_start: int = WINDOW_START,
    window_end: int = WINDOW_END,
) -> dict[str, list[dict[str, Any]]]:
    import pyarrow.dataset as ds
    import pyarrow.parquet as pq

    root = parquet_root.resolve()
    specs = list(file_specs)
    if not specs or len(specs) > MAX_FILES:
        raise MirrorContractError(f"audit_file_count_out_of_bounds:{len(specs)}")
    paths = [(root / str(spec["file"])).resolve() for spec in specs]
    if len(set(paths)) != len(paths):
        raise MirrorContractError("duplicate_audit_file")
    if any(not path.is_relative_to(root) or not path.is_file() for path in paths):
        raise MirrorContractError("audit_file_outside_root_or_missing")
    if sum(path.stat().st_size for path in paths) > MAX_COMPRESSED_BYTES:
        raise MirrorContractError("audit_file_bytes_out_of_bounds")

    result: dict[str, list[dict[str, Any]]] = {}
    predicate = (ds.field("block_number") >= window_start) & (
        ds.field("block_number") <= window_end
    )
    for spec, path in zip(specs, paths):
        parquet_file = pq.ParquetFile(path)
        if tuple(parquet_file.schema_arrow.names) != REQUIRED_COLUMNS:
            raise MirrorContractError(f"unexpected_columns:{path.name}")
        if _schema_signature(parquet_file.schema_arrow) != EXPECTED_SCHEMA_SIGNATURE:
            raise MirrorContractError(f"unexpected_schema:{path.name}")
        table = ds.dataset(path, format="parquet").to_table(
            columns=["block_time", "block_number", "events"],
            filter=predicate,
        )
        rows: list[dict[str, Any]] = []
        seen: set[int] = set()
        for raw in table.to_pylist():
            height = int(raw["block_number"])
            if not window_start <= height <= window_end:
                raise MirrorContractError(f"predicate_window_escape:{path.name}:{height}")
            if height in seen:
                raise MirrorContractError(f"duplicate_height_within_file:{path.name}:{height}")
            seen.add(height)
            rows.append(
                block_envelope_identity(
                    block_number=height,
                    block_time=raw["block_time"],
                    events=raw["events"],
                    file_name=path.name,
                )
            )
        result[path.name] = sorted(rows, key=lambda row: row["block_number"])
    return result


def classify_window(
    file_specs: Iterable[dict[str, Any]],
    rows_by_file: dict[str, list[dict[str, Any]]],
    *,
    window_start: int = WINDOW_START,
    window_end: int = WINDOW_END,
) -> list[dict[str, Any]]:
    specs = {str(row["file"]): row for row in file_specs}
    by_height: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for file_name, rows in rows_by_file.items():
        spec = specs[file_name]
        for row in rows:
            by_height[int(row["block_number"])].append(
                {
                    "file": file_name,
                    "family": spec.get("family") or classify_file(file_name),
                    "role": "primary" if file_name in PRIMARY_FILES else "supplement",
                    **row,
                }
            )

    output: list[dict[str, Any]] = []
    for height in range(window_start, window_end + 1):
        copies = sorted(by_height.get(height, []), key=lambda row: row["file"])
        hashes = sorted({row["identity_sha256"] for row in copies})
        roles = {row["role"] for row in copies}
        if not copies:
            status = "MISSING_IN_ALL_METADATA_COVERING_FILES"
        elif len(hashes) > 1:
            status = "RAW_IDENTITY_MISMATCH_REVIEW_REQUIRED"
        elif roles == {"primary", "supplement"}:
            status = "EXACT_DUPLICATE"
        elif roles == {"primary"}:
            status = "PRIMARY_ONLY"
        else:
            status = "SUPPLEMENT_ONLY"
        output.append(
            {
                "block_number": height,
                "status": status,
                "copy_count": len(copies),
                "identity_hashes": hashes,
                "copies": copies,
            }
        )
    return output


def _validated_official_header(requested_height: int, payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise MirrorContractError(f"official_response_not_object:{requested_height}")
    details = payload.get("blockDetails")
    if payload.get("type") != "blockDetails" or not isinstance(details, dict):
        raise MirrorContractError(f"official_block_details_missing:{requested_height}")
    returned_height = details.get("height")
    block_time = details.get("blockTime")
    block_hash = details.get("hash")
    num_txs = details.get("numTxs")
    if returned_height != requested_height:
        raise MirrorContractError(f"official_height_mismatch:{requested_height}:{returned_height}")
    if not isinstance(block_time, int) or isinstance(block_time, bool) or block_time <= 0:
        raise MirrorContractError(f"official_block_time_invalid:{requested_height}")
    if not isinstance(block_hash, str) or not block_hash.strip():
        raise MirrorContractError(f"official_block_hash_invalid:{requested_height}")
    if not isinstance(num_txs, int) or isinstance(num_txs, bool) or num_txs < 0:
        raise MirrorContractError(f"official_num_txs_invalid:{requested_height}")
    return {
        "requested_height": requested_height,
        "returned_height": returned_height,
        "block_time_ms": block_time,
        "block_hash": block_hash,
        "num_txs": num_txs,
    }


def fetch_official_headers(
    heights: Iterable[int] = OFFICIAL_HEIGHTS,
    *,
    url: str = OFFICIAL_EXPLORER_URL,
    attempts: int = 4,
    timeout_seconds: int = 30,
    inter_request_seconds: float = 2.0,
) -> list[dict[str, Any]]:
    selected = list(heights)
    if selected != list(OFFICIAL_HEIGHTS):
        raise MirrorContractError("official_height_set_not_frozen")
    headers: list[dict[str, Any]] = []
    for index, height in enumerate(selected):
        body = json.dumps({"height": height, "type": "blockDetails"}).encode()
        last_error: Exception | None = None
        for attempt in range(attempts):
            request = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json", "User-Agent": "trading-research-audit/1"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                    payload = json.loads(response.read().decode())
                headers.append(_validated_official_header(height, payload))
                last_error = None
                break
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, MirrorContractError) as exc:
                last_error = exc
                if attempt + 1 < attempts:
                    time.sleep(2**attempt)
        if last_error is not None:
            raise MirrorContractError(f"official_evidence_unavailable:{height}:{last_error}")
        if index + 1 < len(selected):
            time.sleep(inter_request_seconds)
    return headers


def decide_gate(window: list[dict[str, Any]], official_headers: list[dict[str, Any]]) -> str:
    by_height = {int(row["block_number"]): row for row in window}
    official = {int(row["requested_height"]): row for row in official_headers}
    if set(official) != set(OFFICIAL_HEIGHTS):
        return "OFFICIAL_EVIDENCE_UNAVAILABLE"
    if any(row["status"] == "RAW_IDENTITY_MISMATCH_REVIEW_REQUIRED" for row in window):
        return "RAW_IDENTITY_MISMATCH_REVIEW_REQUIRED"
    for height in DISPUTED_HEIGHTS:
        local = by_height.get(height)
        if local is None:
            return "AUDIT_WINDOW_INCOMPLETE"
        if local["status"] == "MISSING_IN_ALL_METADATA_COVERING_FILES":
            return (
                "BLOCKED_SOURCE_INCOMPLETE"
                if official[height]["num_txs"] > 0
                else "BLOCKED_BOUNDARY_UNPROVEN"
            )
    for height in (OFFICIAL_HEIGHTS[0], OFFICIAL_HEIGHTS[-1]):
        copies = by_height[height]["copies"]
        if not copies:
            return "OFFICIAL_NEIGHBOR_PARITY_MISSING"
        if any(copy["block_time_ns"] // 1_000_000 != official[height]["block_time_ms"] for copy in copies):
            return "OFFICIAL_NEIGHBOR_TIME_MISMATCH"
    return "BOUNDARY_COMPLETENESS_PASS"


def build_report(
    *,
    metadata_report: dict[str, Any],
    rows_by_file: dict[str, list[dict[str, Any]]],
    official_headers: list[dict[str, Any]],
) -> dict[str, Any]:
    file_specs = select_audit_files(metadata_report)
    window = classify_window(file_specs, rows_by_file)
    decision = decide_gate(window, official_headers)
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "authority": AUTHORITY,
        "canonical": False,
        "runtime_authority": "NONE",
        "strategy_authority": "NONE",
        "future_outcomes_read": False,
        "source_commit": metadata_report.get("source_commit"),
        "metadata_manifest_payload_sha256": metadata_report.get("manifest_payload_sha256"),
        "audit_window": {"start": WINDOW_START, "end": WINDOW_END},
        "disputed_heights": list(DISPUTED_HEIGHTS),
        "selected_files": [
            {
                key: row.get(key)
                for key in ("file", "family", "bytes", "min_block_number", "max_block_number", "schema_signature")
            }
            for row in file_specs
        ],
        "window": window,
        "official_source": OFFICIAL_EXPLORER_URL,
        "official_headers": official_headers,
        "decision": decision,
        "corpus_wide_overlap_authorized": decision == "BOUNDARY_COMPLETENESS_PASS",
        "invariants": {
            "raw_files_rewritten": False,
            "official_transaction_bodies_persisted": False,
            "price_oi_joined": False,
            "collector_changed": False,
            "v4_changed": False,
        },
    }
    report["payload_sha256"] = canonical_sha256(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit the frozen Hyperliquid mirror boundary gap")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--metadata-report", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    try:
        metadata = json.loads(args.metadata_report.read_text())
        specs = select_audit_files(metadata)
        rows = read_window(args.root.resolve() / "data" / "data", specs)
    except (OSError, json.JSONDecodeError, MirrorContractError) as exc:
        report = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "authority": AUTHORITY,
            "canonical": False,
            "runtime_authority": "NONE",
            "strategy_authority": "NONE",
            "future_outcomes_read": False,
            "decision": "LOCAL_EVIDENCE_INVALID",
            "error": str(exc),
            "invariants": {"collector_changed": False, "v4_changed": False},
        }
        report["payload_sha256"] = canonical_sha256(report)
    else:
        try:
            official = fetch_official_headers()
            report = build_report(
                metadata_report=metadata,
                rows_by_file=rows,
                official_headers=official,
            )
        except MirrorContractError as exc:
            report = {
                "schema_version": SCHEMA_VERSION,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "authority": AUTHORITY,
                "canonical": False,
                "runtime_authority": "NONE",
                "strategy_authority": "NONE",
                "future_outcomes_read": False,
                "decision": "OFFICIAL_EVIDENCE_UNAVAILABLE",
                "error": str(exc),
                "invariants": {"collector_changed": False, "v4_changed": False},
            }
            report["payload_sha256"] = canonical_sha256(report)
    _atomic_write(args.report, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({"report": str(args.report), "decision": report["decision"], "payload_sha256": report["payload_sha256"]}, sort_keys=True))
    return 0 if report["decision"] not in {"OFFICIAL_EVIDENCE_UNAVAILABLE", "LOCAL_EVIDENCE_INVALID"} else 2


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import json
import math
import os
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable, Iterator

from .hyperliquid_mirror_measurement import (
    MirrorContractError,
    _atomic_write,
    classify_liquidation_fill,
)
from .models import canonical_sha256


SCHEMA_VERSION = "LiquidationShockOIFreePreOutcomeV1"
CONTRACT_SIGNATURE = "LIQUIDATION_SHOCK_OI_FREE_AUXILIARY_CONTRACT_V1_FROZEN"
AUTHORITY = "RESEARCH_ONLY_AUXILIARY_EVENT_STUDY"
LABEL = "LIQUIDATION_SHOCK_OI_UNCLASSIFIED"
EXPECTED_PARTITION_PAYLOAD_SHA256 = (
    "5db3b1a36ddb3c40a1b7ad05f8fa2de1f81d8fc73def3d7f4796234287901835"
)
EXPECTED_METADATA_PAYLOAD_SHA256 = (
    "51ef28fe53b7fa9396fd4eb875c63a821e4f57aae7393795e702a5b95ad1c276"
)
RUN_START = datetime(2025, 8, 23, 9, tzinfo=timezone.utc)
RUN_END = datetime(2025, 10, 10, 3, tzinfo=timezone.utc)
EXPECTED_SOURCE_HOURS = 1_146
MAX_OWNER_FILES = 515
MAX_PHYSICAL_BYTES = 45 * 1024**3
MAX_PHYSICAL_BLOCK_ROWS = 55_000_000
MAX_BATCH_ROWS = 4_096
EVENT_SOURCE_TOLERANCE_MS = 2_000
ROLLING_BINS = 30 * 24 * 4
MERGE_MINUTES = 120
ASSETS = ("BTC", "ETH")
SPLITS = (
    ("DEVELOPMENT", datetime(2025, 9, 23, tzinfo=timezone.utc), datetime(2025, 10, 3, tzinfo=timezone.utc)),
    ("VALIDATION", datetime(2025, 10, 3, tzinfo=timezone.utc), datetime(2025, 10, 6, tzinfo=timezone.utc)),
    ("HOLDOUT", datetime(2025, 10, 6, tzinfo=timezone.utc), datetime(2025, 10, 9, tzinfo=timezone.utc)),
)


@dataclass(frozen=True)
class SourceSelection:
    owner_sources: dict[str, tuple[str, ...]]
    source_start_ms: dict[str, int]
    physical_bytes: int
    physical_rows: int


def _parse_utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _verify_payload_hash(payload: dict[str, Any], field: str) -> None:
    expected = payload.get(field)
    if not isinstance(expected, str):
        raise MirrorContractError(f"missing_payload_hash:{field}")
    unsigned = dict(payload)
    unsigned.pop(field, None)
    if canonical_sha256(unsigned) != expected:
        raise MirrorContractError(f"payload_hash_mismatch:{field}")


def build_source_selection(
    partition_manifest: dict[str, Any], metadata_report: dict[str, Any]
) -> SourceSelection:
    _verify_payload_hash(partition_manifest, "payload_sha256")
    _verify_payload_hash(metadata_report, "manifest_payload_sha256")
    if partition_manifest.get("payload_sha256") != EXPECTED_PARTITION_PAYLOAD_SHA256:
        raise MirrorContractError("partition_manifest_not_frozen_version")
    if partition_manifest.get("schema_version") != "HyperliquidBatchSourcePartitionManifestV1":
        raise MirrorContractError("partition_manifest_schema_invalid")
    if metadata_report.get("manifest_payload_sha256") != EXPECTED_METADATA_PAYLOAD_SHA256:
        raise MirrorContractError("metadata_report_not_frozen_version")
    selected = [
        row
        for row in partition_manifest.get("partitions", [])
        if row.get("eligible")
        and RUN_START <= _parse_utc(str(row["partition_start_utc"])) < RUN_END
    ]
    if len(selected) != EXPECTED_SOURCE_HOURS:
        raise MirrorContractError(f"selected_source_hour_count_invalid:{len(selected)}")
    expected_starts = [RUN_START + timedelta(hours=index) for index in range(EXPECTED_SOURCE_HOURS)]
    actual_starts = sorted(_parse_utc(str(row["partition_start_utc"])) for row in selected)
    if actual_starts != expected_starts:
        raise MirrorContractError("selected_source_hours_not_contiguous")

    by_owner: dict[str, list[str]] = defaultdict(list)
    starts: dict[str, int] = {}
    for row in selected:
        owner = row.get("logical_owner")
        source = row.get("source")
        if not isinstance(owner, str) or not isinstance(source, str):
            raise MirrorContractError("eligible_partition_owner_missing")
        by_owner[owner].append(source)
        starts[source] = int(_parse_utc(str(row["partition_start_utc"])).timestamp() * 1_000)
    if len(by_owner) > MAX_OWNER_FILES:
        raise MirrorContractError(f"owner_file_count_out_of_bounds:{len(by_owner)}")

    metadata_by_file = {
        str(row.get("file")): row
        for row in metadata_report.get("entries", [])
        if isinstance(row, dict)
    }
    missing = sorted(set(by_owner) - set(metadata_by_file))
    if missing:
        raise MirrorContractError(f"owner_metadata_missing:{missing[0]}")
    physical_bytes = sum(int(metadata_by_file[name].get("bytes", 0)) for name in by_owner)
    physical_rows = sum(int(metadata_by_file[name].get("rows", 0)) for name in by_owner)
    if physical_bytes > MAX_PHYSICAL_BYTES:
        raise MirrorContractError(f"physical_bytes_out_of_bounds:{physical_bytes}")
    if physical_rows > MAX_PHYSICAL_BLOCK_ROWS:
        raise MirrorContractError(f"physical_rows_out_of_bounds:{physical_rows}")
    return SourceSelection(
        owner_sources={name: tuple(sorted(values)) for name, values in sorted(by_owner.items())},
        source_start_ms=starts,
        physical_bytes=physical_bytes,
        physical_rows=physical_rows,
    )


def _positive_decimal(value: Any, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise MirrorContractError(f"{field}_invalid") from exc
    if not result.is_finite() or result <= 0:
        raise MirrorContractError(f"{field}_invalid")
    return result


def _canonical_decimal(value: Decimal) -> str:
    return format(value, "f")


def event_source_boundary_status(event_time_ms: int, source_start_ms: int) -> str:
    source_end_ms = source_start_ms + 60 * 60_000
    if source_start_ms <= event_time_ms < source_end_ms:
        return "IN_SOURCE_HOUR"
    if (
        event_time_ms < source_start_ms - EVENT_SOURCE_TOLERANCE_MS
        or event_time_ms >= source_end_ms + EVENT_SOURCE_TOLERANCE_MS
    ):
        raise MirrorContractError(f"btc_eth_event_time_source_escape:{event_time_ms}")
    return "WITHIN_FROZEN_BOUNDARY_TOLERANCE"


def nearest_rank(values: Iterable[Decimal], percentile: Decimal) -> Decimal:
    ordered = sorted(values)
    if not ordered:
        raise MirrorContractError("nearest_rank_empty")
    if percentile <= 0 or percentile > 1:
        raise MirrorContractError("nearest_rank_percentile_invalid")
    index = math.ceil(float(percentile) * len(ordered)) - 1
    return ordered[index]


def build_raw_triggers(
    bins: list[tuple[int, Decimal]], *, percentile: Decimal
) -> list[dict[str, Any]]:
    triggers: list[dict[str, Any]] = []
    for index in range(ROLLING_BINS, len(bins)):
        time_ms, current = bins[index]
        prior = bins[index - ROLLING_BINS : index]
        if any(prior[pos][0] + 15 * 60_000 != prior[pos + 1][0] for pos in range(len(prior) - 1)):
            raise MirrorContractError("rolling_window_incomplete")
        threshold = nearest_rank((value for _time, value in prior), percentile)
        if current > 0 and current >= threshold:
            triggers.append(
                {
                    "trigger_time_ms": time_ms,
                    "notional": _canonical_decimal(current),
                    "threshold": _canonical_decimal(threshold),
                }
            )
    return triggers


def merge_triggers(asset: str, percentile: str, triggers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clusters: list[list[dict[str, Any]]] = []
    for trigger in sorted(triggers, key=lambda row: int(row["trigger_time_ms"])):
        if not clusters or int(trigger["trigger_time_ms"]) - int(clusters[-1][-1]["trigger_time_ms"]) > MERGE_MINUTES * 60_000:
            clusters.append([trigger])
        else:
            clusters[-1].append(trigger)
    events: list[dict[str, Any]] = []
    for cluster in clusters:
        member_times = [int(row["trigger_time_ms"]) for row in cluster]
        event_time = member_times[0]
        identity = {
            "contract_signature": CONTRACT_SIGNATURE,
            "asset": asset,
            "event_time_ms": event_time,
            "trigger_percentile": percentile,
            "trigger_bin_starts_ms": member_times,
        }
        events.append(
            {
                "event_id": canonical_sha256(identity),
                "label": LABEL,
                **identity,
                "trigger_bin_count": len(cluster),
                "liquidation_notional": _canonical_decimal(
                    sum((Decimal(str(row["notional"])) for row in cluster), Decimal(0))
                ),
                "peak_bin_notional": _canonical_decimal(
                    max(Decimal(str(row["notional"])) for row in cluster)
                ),
            }
        )
    return events


def assign_split(event: dict[str, Any]) -> str | None:
    member_times = [datetime.fromtimestamp(value / 1_000, tz=timezone.utc) for value in event["trigger_bin_starts_ms"]]
    event_time = datetime.fromtimestamp(int(event["event_time_ms"]) / 1_000, tz=timezone.utc)
    for name, start, end in SPLITS:
        if (
            all(start <= value < end for value in member_times)
            and event_time >= start
            and event_time + timedelta(hours=24) <= end
        ):
            return name
    return None


def _atomic_parquet(path: Path, table: Any) -> None:
    import pyarrow.parquet as pq

    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".partial", dir=path.parent)
    os.close(descriptor)
    try:
        pq.write_table(table, temporary, compression="zstd")
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _write_stage_rows(writer: Any, rows: list[dict[str, Any]], schema: Any) -> None:
    if rows:
        import pyarrow as pa

        writer.write_table(pa.Table.from_pylist(rows, schema=schema))
        rows.clear()


def scan_to_staging(
    *, parquet_root: Path, selection: SourceSelection, staging_dir: Path
) -> dict[str, Any]:
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    root = parquet_root.resolve()
    owner_paths = [(root / owner).resolve() for owner in selection.owner_sources]
    if any(not path.is_relative_to(root) or not path.is_file() for path in owner_paths):
        raise MirrorContractError("owner_file_missing_or_outside_root")
    actual_physical_bytes = sum(path.stat().st_size for path in owner_paths)
    if actual_physical_bytes != selection.physical_bytes:
        raise MirrorContractError(
            f"owner_file_bytes_metadata_mismatch:{actual_physical_bytes}:{selection.physical_bytes}"
        )
    if actual_physical_bytes > MAX_PHYSICAL_BYTES:
        raise MirrorContractError(f"actual_physical_bytes_out_of_bounds:{actual_physical_bytes}")
    staging_dir.mkdir(parents=True, exist_ok=False)
    trade_path = staging_dir / "btc_eth_block_tid_rows.parquet"
    liquidation_path = staging_dir / "btc_eth_long_liquidation_legs.parquet"
    trade_schema = pa.schema(
        [
            ("tid", pa.int64()),
            ("coin", pa.string()),
            ("event_time_ms", pa.int64()),
            ("price", pa.string()),
            ("size", pa.string()),
            ("source", pa.string()),
            ("block_number", pa.int64()),
        ]
    )
    liquidation_schema = pa.schema(
        [
            ("event_identity_sha256", pa.string()),
            ("tid", pa.int64()),
            ("coin", pa.string()),
            ("event_time_ms", pa.int64()),
            ("notional", pa.string()),
            ("source", pa.string()),
            ("block_number", pa.int64()),
        ]
    )
    counters: dict[str, int] = defaultdict(int)
    trade_rows: list[dict[str, Any]] = []
    liquidation_rows: list[dict[str, Any]] = []
    with pq.ParquetWriter(trade_path, trade_schema, compression="zstd") as trade_writer, pq.ParquetWriter(
        liquidation_path, liquidation_schema, compression="zstd"
    ) as liquidation_writer:
        for owner_index, (owner, target_sources_tuple) in enumerate(selection.owner_sources.items(), start=1):
            path = (root / owner).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise MirrorContractError(f"owner_file_missing_or_outside_root:{owner}")
            target_sources = set(target_sources_tuple)
            parquet_file = pq.ParquetFile(path)
            for batch in parquet_file.iter_batches(
                batch_size=MAX_BATCH_ROWS,
                columns=["block_number", "block_time", "events", "_src"],
            ):
                counters["physical_block_rows_read"] += batch.num_rows
                if counters["physical_block_rows_read"] > MAX_PHYSICAL_BLOCK_ROWS:
                    raise MirrorContractError("physical_block_rows_exceeded")
                block_numbers = batch.column(0).to_pylist()
                block_times_ns = pc.cast(batch.column(1), pa.int64()).to_pylist()
                event_payloads = batch.column(2).to_pylist()
                sources = batch.column(3).to_pylist()
                for block_number_raw, block_time_ns, event_payload, source in zip(
                    block_numbers, block_times_ns, event_payloads, sources
                ):
                    if source not in target_sources:
                        continue
                    counters["selected_block_rows"] += 1
                    try:
                        raw_events = json.loads(event_payload)
                    except (TypeError, json.JSONDecodeError) as exc:
                        raise MirrorContractError(f"events_json_invalid:{owner}") from exc
                    if not isinstance(raw_events, list):
                        raise MirrorContractError(f"events_not_list:{owner}")
                    block_number = int(block_number_raw)
                    block_trades: dict[int, tuple[str, int, str, str]] = {}
                    source_start = selection.source_start_ms[source]
                    for raw_event in raw_events:
                        counters["raw_event_legs"] += 1
                        if not isinstance(raw_event, list) or len(raw_event) != 2 or not isinstance(raw_event[1], dict):
                            continue
                        fill = raw_event[1]
                        if fill.get("coin") not in ASSETS:
                            continue
                        tid = fill.get("tid")
                        event_time_ms = fill.get("time")
                        if not isinstance(tid, int) or isinstance(tid, bool) or tid < 0:
                            raise MirrorContractError("btc_eth_tid_invalid")
                        if not isinstance(event_time_ms, int) or isinstance(event_time_ms, bool):
                            raise MirrorContractError("btc_eth_event_time_invalid")
                        boundary_status = event_source_boundary_status(event_time_ms, source_start)
                        if boundary_status == "WITHIN_FROZEN_BOUNDARY_TOLERANCE":
                            counters["event_source_boundary_tolerance_accepted"] += 1
                            run_start_ms = int(RUN_START.timestamp() * 1_000)
                            run_end_ms = int(RUN_END.timestamp() * 1_000)
                            if not run_start_ms <= event_time_ms < run_end_ms:
                                counters["tolerated_event_outside_run_excluded"] += 1
                                continue
                        price = _canonical_decimal(_positive_decimal(fill.get("px"), "btc_eth_price"))
                        size = _canonical_decimal(_positive_decimal(fill.get("sz"), "btc_eth_size"))
                        identity = (str(fill["coin"]), event_time_ms, price, size)
                        previous = block_trades.get(tid)
                        if previous is not None and previous != identity:
                            raise MirrorContractError(f"conflicting_tid_within_block:{tid}")
                        if previous is None:
                            block_trades[tid] = identity
                        else:
                            counters["duplicate_trade_legs_within_block"] += 1

                        classified = classify_liquidation_fill(
                            block_number=block_number,
                            envelope_block_time_ns=int(block_time_ns),
                            raw_event=raw_event,
                        )
                        if classified["status"] == "SCHEMA_INVALID_LIQUIDATION_CANDIDATE":
                            raise MirrorContractError(
                                "invalid_liquidation_candidate:" + ",".join(classified["reasons"])
                            )
                        if classified["status"] == "SCHEMA_VALID_LIQUIDATION_LIQUIDATED_LEG" and fill.get("side") == "A":
                            notional = Decimal(price) * Decimal(size)
                            event = classified["event"]
                            liquidation_rows.append(
                                {
                                    "event_identity_sha256": event["event_identity_sha256"],
                                    "tid": tid,
                                    "coin": str(fill["coin"]),
                                    "event_time_ms": event_time_ms,
                                    "notional": _canonical_decimal(notional),
                                    "source": source,
                                    "block_number": block_number,
                                }
                            )
                            counters["qualifying_long_liquidation_legs"] += 1
                    for tid, (coin, event_time_ms, price, size) in block_trades.items():
                        trade_rows.append(
                            {
                                "tid": tid,
                                "coin": coin,
                                "event_time_ms": event_time_ms,
                                "price": price,
                                "size": size,
                                "source": source,
                                "block_number": block_number,
                            }
                        )
                    counters["block_dedup_trade_rows"] += len(block_trades)
                    if len(trade_rows) >= 100_000:
                        _write_stage_rows(trade_writer, trade_rows, trade_schema)
                    if len(liquidation_rows) >= 25_000:
                        _write_stage_rows(liquidation_writer, liquidation_rows, liquidation_schema)
            if owner_index == 1 or owner_index % 10 == 0 or owner_index == len(selection.owner_sources):
                print(
                    json.dumps(
                        {
                            "progress_owner_files": owner_index,
                            "total_owner_files": len(selection.owner_sources),
                            "selected_block_rows": counters["selected_block_rows"],
                            "block_dedup_trade_rows": counters["block_dedup_trade_rows"],
                            "qualifying_long_liquidation_legs": counters["qualifying_long_liquidation_legs"],
                        },
                        sort_keys=True,
                    ),
                    flush=True,
                )
        _write_stage_rows(trade_writer, trade_rows, trade_schema)
        _write_stage_rows(liquidation_writer, liquidation_rows, liquidation_schema)
    return {
        "trade_stage": str(trade_path),
        "liquidation_stage": str(liquidation_path),
        "actual_owner_file_bytes": actual_physical_bytes,
        **dict(counters),
    }


def _duckdb_connection(temp_dir: Path) -> Any:
    try:
        import duckdb
    except ImportError as exc:
        raise MirrorContractError("duckdb_dependency_missing") from exc
    connection = duckdb.connect(str(temp_dir / "dedup.duckdb"))
    connection.execute("SET threads=4")
    (temp_dir / "duckdb_tmp").mkdir(parents=True, exist_ok=True)
    connection.execute(f"SET temp_directory='{temp_dir.as_posix()}/duckdb_tmp'")
    connection.execute("SET preserve_insertion_order=false")
    return connection


def compact_stage(
    *, staging_dir: Path, output_dir: Path
) -> tuple[dict[str, Any], dict[str, list[tuple[int, Decimal]]]]:
    import pyarrow as pa

    trade_path = staging_dir / "btc_eth_block_tid_rows.parquet"
    liquidation_path = staging_dir / "btc_eth_long_liquidation_legs.parquet"
    connection = _duckdb_connection(staging_dir)
    trade_sql = trade_path.as_posix().replace("'", "''")
    liquidation_sql = liquidation_path.as_posix().replace("'", "''")
    conflict = connection.execute(
        f"""
        SELECT tid
        FROM read_parquet('{trade_sql}')
        GROUP BY tid
        HAVING count(DISTINCT struct_pack(coin := coin, event_time_ms := event_time_ms,
                                          price := price, size := size)) > 1
        LIMIT 1
        """
    ).fetchone()
    if conflict is not None:
        raise MirrorContractError(f"conflicting_tid_across_blocks:{conflict[0]}")

    minute_values: dict[tuple[str, int], list[Any]] = {}
    unique_trade_count = 0
    reader = connection.execute(
        f"""
        SELECT tid, any_value(coin) AS coin, any_value(event_time_ms) AS event_time_ms,
               any_value(price) AS price, any_value(size) AS size
        FROM read_parquet('{trade_sql}')
        GROUP BY tid
        ORDER BY event_time_ms, tid
        """
    ).fetch_record_batch(rows_per_batch=100_000)
    for batch in reader:
        for row in batch.to_pylist():
            price = Decimal(row["price"])
            size = Decimal(row["size"])
            minute_ms = int(row["event_time_ms"]) // 60_000 * 60_000
            key = (str(row["coin"]), minute_ms)
            aggregate = minute_values.setdefault(key, [Decimal(0), Decimal(0), 0])
            aggregate[0] += price * size
            aggregate[1] += size
            aggregate[2] += 1
            unique_trade_count += 1

    minute_rows = []
    for (coin, minute_ms), (notional, volume, count) in sorted(minute_values.items()):
        minute_rows.append(
            {
                "coin": coin,
                "minute_start_ms": minute_ms,
                "notional": _canonical_decimal(notional),
                "base_volume": _canonical_decimal(volume),
                "vwap": _canonical_decimal(notional / volume),
                "unique_trade_count": count,
            }
        )
    minute_path = output_dir / "btc_eth_unique_trade_1m_vwap.parquet"
    _atomic_parquet(minute_path, pa.Table.from_pylist(minute_rows))

    duplicate_liquidation_rows = connection.execute(
        f"SELECT count(*) - count(DISTINCT event_identity_sha256) FROM read_parquet('{liquidation_sql}')"
    ).fetchone()[0]
    liquidation_reader = connection.execute(
        f"""
        SELECT event_identity_sha256, any_value(coin) AS coin,
               any_value(event_time_ms) AS event_time_ms, any_value(notional) AS notional
        FROM read_parquet('{liquidation_sql}')
        GROUP BY event_identity_sha256
        ORDER BY event_time_ms, event_identity_sha256
        """
    ).fetch_record_batch(rows_per_batch=25_000)
    bin_values: dict[tuple[str, int], Decimal] = defaultdict(Decimal)
    unique_liquidation_count = 0
    for batch in liquidation_reader:
        for row in batch.to_pylist():
            bin_ms = int(row["event_time_ms"]) // (15 * 60_000) * (15 * 60_000)
            bin_values[(str(row["coin"]), bin_ms)] += Decimal(row["notional"])
            unique_liquidation_count += 1

    full_bins: dict[str, list[tuple[int, Decimal]]] = {}
    bin_rows = []
    for coin in ASSETS:
        rows: list[tuple[int, Decimal]] = []
        current = int(RUN_START.timestamp() * 1_000)
        end = int(RUN_END.timestamp() * 1_000)
        while current < end:
            value = bin_values.get((coin, current), Decimal(0))
            rows.append((current, value))
            bin_rows.append(
                {
                    "coin": coin,
                    "bin_start_ms": current,
                    "long_liquidation_notional": _canonical_decimal(value),
                    "observed_zero": value == 0,
                }
            )
            current += 15 * 60_000
        full_bins[coin] = rows
    bins_path = output_dir / "btc_eth_long_liquidation_15m_bins.parquet"
    _atomic_parquet(bins_path, pa.Table.from_pylist(bin_rows))
    connection.close()
    return (
        {
            "unique_trade_count": unique_trade_count,
            "minute_bin_count": len(minute_rows),
            "unique_long_liquidation_count": unique_liquidation_count,
            "duplicate_liquidation_rows": int(duplicate_liquidation_rows),
            "minute_path": str(minute_path),
            "liquidation_bins": str(bins_path),
        },
        full_bins,
    )


def _sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def seal_existing_preoutcome(
    *,
    parquet_root: Path,
    partition_manifest_path: Path,
    metadata_report_path: Path,
    output_dir: Path,
    report_path: Path,
) -> dict[str, Any]:
    import pyarrow.parquet as pq

    partition_manifest = json.loads(partition_manifest_path.read_text())
    metadata_report = json.loads(metadata_report_path.read_text())
    selection = build_source_selection(partition_manifest, metadata_report)
    report = json.loads(report_path.read_text())
    _verify_payload_hash(report, "payload_sha256")
    if report.get("decision") != "PREOUTCOME_STAGE1_COMPLETE_OUTCOMES_SEALED":
        raise MirrorContractError("cannot_seal_incomplete_preoutcome_report")
    if report.get("event_outcomes_computed") is not False:
        raise MirrorContractError("preoutcome_report_outcome_seal_invalid")

    root = parquet_root.resolve()
    owner_paths = [(root / owner).resolve() for owner in selection.owner_sources]
    if any(not path.is_relative_to(root) or not path.is_file() for path in owner_paths):
        raise MirrorContractError("seal_owner_file_missing_or_outside_root")
    actual_bytes = sum(path.stat().st_size for path in owner_paths)
    if actual_bytes != selection.physical_bytes or actual_bytes > MAX_PHYSICAL_BYTES:
        raise MirrorContractError("seal_actual_owner_bytes_invalid")

    stage_paths = [
        output_dir / "staging/btc_eth_block_tid_rows.parquet",
        output_dir / "staging/btc_eth_long_liquidation_legs.parquet",
    ]
    output_paths = [
        output_dir / "btc_eth_unique_trade_1m_vwap.parquet",
        output_dir / "btc_eth_long_liquidation_15m_bins.parquet",
        output_dir / "liquidation_shock_preoutcome_events.json",
    ]
    if any(not path.is_file() for path in stage_paths + output_paths):
        raise MirrorContractError("seal_artifact_missing")

    minute_table = pq.read_table(output_paths[0], columns=["coin", "minute_start_ms"])
    observed_by_coin: dict[str, set[int]] = {coin: set() for coin in ASSETS}
    for row in minute_table.to_pylist():
        if row["coin"] not in observed_by_coin:
            raise MirrorContractError("seal_minute_asset_invalid")
        observed_by_coin[row["coin"]].add(int(row["minute_start_ms"]))
    expected_start = int(RUN_START.timestamp() * 1_000)
    expected_end = int(RUN_END.timestamp() * 1_000)
    expected_minutes = list(range(expected_start, expected_end, 60_000))
    coverage: dict[str, Any] = {}
    for coin in ASSETS:
        missing = [value for value in expected_minutes if value not in observed_by_coin[coin]]
        longest = 0
        current = 0
        previous = None
        for value in missing:
            current = current + 1 if previous is not None and value == previous + 60_000 else 1
            longest = max(longest, current)
            previous = value
        coverage[coin] = {
            "expected_minutes": len(expected_minutes),
            "observed_minutes": len(observed_by_coin[coin]),
            "missing_minutes": len(missing),
            "longest_missing_run_minutes": longest,
            "missing_samples_ms": missing[:20],
        }

    events_payload = json.loads(output_paths[2].read_text())
    _verify_payload_hash(events_payload, "payload_sha256")
    if events_payload.get("event_outcomes_computed") is not False:
        raise MirrorContractError("seal_event_artifact_outcome_flag_invalid")
    report["post_build_verification"] = {
        "status": "SEALED",
        "metadata_manifest_payload_sha256": EXPECTED_METADATA_PAYLOAD_SHA256,
        "actual_owner_file_bytes": actual_bytes,
        "actual_owner_bytes_match_frozen_metadata": True,
        "staging_artifacts": [
            {"path": str(path), "bytes": path.stat().st_size, "sha256": _sha256(path)}
            for path in stage_paths
        ],
        "final_artifacts_reverified": [
            {"path": str(path), "bytes": path.stat().st_size, "sha256": _sha256(path)}
            for path in output_paths
        ],
        "minute_coverage": coverage,
        "event_payload_sha256": events_payload["payload_sha256"],
        "event_outcomes_computed": False,
        "validation_outcomes_opened": False,
        "holdout_outcomes_opened": False,
    }
    if report.get("development_sample_gate_pass") is False:
        report["research_decision"] = "NO_OPPORTUNITY_INSUFFICIENT_SAMPLE"
        report["development_outcome_access_authorized"] = False
    else:
        report["research_decision"] = "DEVELOPMENT_OUTCOME_ACCESS_GATE_PASSED"
        report["development_outcome_access_authorized"] = True
    report.pop("payload_sha256", None)
    report["payload_sha256"] = canonical_sha256(report)
    _atomic_write(report_path, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    return report


def build_preoutcome(
    *,
    parquet_root: Path,
    partition_manifest_path: Path,
    metadata_report_path: Path,
    output_dir: Path,
    report_path: Path,
    plan_only: bool = False,
) -> dict[str, Any]:
    partition_manifest = json.loads(partition_manifest_path.read_text())
    metadata_report = json.loads(metadata_report_path.read_text())
    selection = build_source_selection(partition_manifest, metadata_report)
    base_report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "contract_signature": CONTRACT_SIGNATURE,
        "authority": AUTHORITY,
        "runtime_authority": "NONE",
        "strategy_authority": "NONE",
        "label": LABEL,
        "source_selection": {
            "partition_manifest_payload_sha256": EXPECTED_PARTITION_PAYLOAD_SHA256,
            "run_start_inclusive": RUN_START.isoformat().replace("+00:00", "Z"),
            "run_end_exclusive": RUN_END.isoformat().replace("+00:00", "Z"),
            "source_hours": EXPECTED_SOURCE_HOURS,
            "logical_owner_files": len(selection.owner_sources),
            "physical_bytes": selection.physical_bytes,
            "physical_rows_including_nonselected_source_hours": selection.physical_rows,
        },
        "split_contract": [
            {"name": name, "start": start.isoformat().replace("+00:00", "Z"), "end": end.isoformat().replace("+00:00", "Z")}
            for name, start, end in SPLITS
        ],
        "event_outcomes_computed": False,
        "validation_outcomes_opened": False,
        "holdout_outcomes_opened": False,
        "oi_joined": False,
        "invariants": {
            "raw_files_rewritten": False,
            "collector_changed": False,
            "v4_changed": False,
            "exchange_changed": False,
            "capital_changed": False,
        },
    }
    if plan_only:
        base_report["decision"] = "PREOUTCOME_SOURCE_PLAN_READY"
        base_report["payload_sha256"] = canonical_sha256(base_report)
        _atomic_write(report_path, json.dumps(base_report, indent=2, sort_keys=True).encode() + b"\n")
        return base_report

    output_dir.mkdir(parents=True, exist_ok=True)
    staging_dir = output_dir / "staging"
    if staging_dir.exists():
        raise MirrorContractError("staging_directory_already_exists")
    scan = scan_to_staging(parquet_root=parquet_root, selection=selection, staging_dir=staging_dir)
    compact, bins = compact_stage(staging_dir=staging_dir, output_dir=output_dir)
    all_events = []
    trigger_counts: dict[str, Any] = {}
    for coin in ASSETS:
        for percentile in (Decimal("0.99"), Decimal("0.95")):
            percentile_text = str(percentile)
            raw = build_raw_triggers(bins[coin], percentile=percentile)
            merged = merge_triggers(coin, percentile_text, raw)
            for event in merged:
                event["split"] = assign_split(event)
                event["eligible_after_split_purge"] = event["split"] is not None
            all_events.extend(merged)
            trigger_counts[f"{coin}_q{int(percentile * 100)}"] = {
                "raw_triggers": len(raw),
                "merged_events": len(merged),
                "eligible_events": sum(row["eligible_after_split_purge"] for row in merged),
            }
    events_path = output_dir / "liquidation_shock_preoutcome_events.json"
    events_payload = {
        "schema_version": "LiquidationShockOIFreeEventSetV1",
        "contract_signature": CONTRACT_SIGNATURE,
        "event_outcomes_computed": False,
        "events": sorted(all_events, key=lambda row: (row["asset"], row["trigger_percentile"], row["event_time_ms"])),
    }
    events_payload["payload_sha256"] = canonical_sha256(events_payload)
    _atomic_write(events_path, json.dumps(events_payload, indent=2, sort_keys=True).encode() + b"\n")
    artifacts = [Path(compact["minute_path"]), Path(compact["liquidation_bins"]), events_path]
    base_report.update(
        {
            "decision": "PREOUTCOME_STAGE1_COMPLETE_OUTCOMES_SEALED",
            "scan": scan,
            "compaction": compact,
            "trigger_counts": trigger_counts,
            "development_q99_eligible_events": sum(
                1
                for event in all_events
                if event["trigger_percentile"] == "0.99"
                and event["split"] == "DEVELOPMENT"
                and event["eligible_after_split_purge"]
            ),
            "development_sample_gate_minimum": 30,
            "artifacts": [
                {"path": str(path), "bytes": path.stat().st_size, "sha256": _sha256(path)}
                for path in artifacts
            ],
            "staging_retained_for_audit": True,
        }
    )
    base_report["development_sample_gate_pass"] = base_report["development_q99_eligible_events"] >= 30
    base_report["payload_sha256"] = canonical_sha256(base_report)
    _atomic_write(report_path, json.dumps(base_report, indent=2, sort_keys=True).encode() + b"\n")
    return base_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the frozen OI-free liquidation-shock pre-outcome dataset")
    parser.add_argument("--parquet-root", type=Path, required=True)
    parser.add_argument("--partition-manifest", type=Path, required=True)
    parser.add_argument("--metadata-report", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--seal-existing", action="store_true")
    args = parser.parse_args()
    try:
        if args.seal_existing:
            report = seal_existing_preoutcome(
                parquet_root=args.parquet_root,
                partition_manifest_path=args.partition_manifest,
                metadata_report_path=args.metadata_report,
                output_dir=args.output_dir,
                report_path=args.report,
            )
        else:
            report = build_preoutcome(
                parquet_root=args.parquet_root,
                partition_manifest_path=args.partition_manifest,
                metadata_report_path=args.metadata_report,
                output_dir=args.output_dir,
                report_path=args.report,
                plan_only=args.plan_only,
            )
    except (OSError, json.JSONDecodeError, MirrorContractError) as exc:
        report = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "contract_signature": CONTRACT_SIGNATURE,
            "authority": AUTHORITY,
            "runtime_authority": "NONE",
            "strategy_authority": "NONE",
            "decision": "PREOUTCOME_STAGE1_FAILED_CLOSED",
            "error": str(exc),
            "event_outcomes_computed": False,
            "validation_outcomes_opened": False,
            "holdout_outcomes_opened": False,
            "oi_joined": False,
            "invariants": {"collector_changed": False, "v4_changed": False, "raw_files_rewritten": False},
        }
        report["payload_sha256"] = canonical_sha256(report)
        _atomic_write(args.report, json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")
    print(json.dumps({"report": str(args.report), "decision": report["decision"], "payload_sha256": report["payload_sha256"]}, sort_keys=True))
    return 0 if report["decision"] in {"PREOUTCOME_SOURCE_PLAN_READY", "PREOUTCOME_STAGE1_COMPLETE_OUTCOMES_SEALED"} else 2


if __name__ == "__main__":
    raise SystemExit(main())

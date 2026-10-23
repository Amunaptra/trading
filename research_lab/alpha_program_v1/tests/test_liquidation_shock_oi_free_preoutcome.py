from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from research_lab.alpha_program_v1.liquidation_shock_oi_free_preoutcome import (
    EXPECTED_SOURCE_HOURS,
    ROLLING_BINS,
    assign_split,
    build_raw_triggers,
    build_source_selection,
    compact_stage,
    event_source_boundary_status,
    merge_triggers,
    nearest_rank,
)
ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "research_lab/reports/hyperliquid_batch_source_partition_manifest_v1_20260830.json"
METADATA = ROOT / "research_lab/reports/hyperliquid_mirror_metadata_profile_v1_20260826.json"


class LiquidationShockOIFreePreOutcomeTest(unittest.TestCase):
    def test_frozen_manifest_selects_exact_contiguous_run_and_owner_bound(self):
        manifest = json.loads(MANIFEST.read_text())
        metadata = json.loads(METADATA.read_text())
        selection = build_source_selection(manifest, metadata)
        self.assertEqual(sum(len(values) for values in selection.owner_sources.values()), EXPECTED_SOURCE_HOURS)
        self.assertEqual(len(selection.owner_sources), 515)

    def test_nearest_rank_is_deterministic(self):
        self.assertEqual(
            nearest_rank([Decimal("1"), Decimal("4"), Decimal("2"), Decimal("3")], Decimal("0.75")),
            Decimal("3"),
        )

    def test_source_boundary_reuses_frozen_two_second_tolerance(self):
        start = 1_756_000_000_000
        self.assertEqual(event_source_boundary_status(start - 13, start), "WITHIN_FROZEN_BOUNDARY_TOLERANCE")
        self.assertEqual(event_source_boundary_status(start, start), "IN_SOURCE_HOUR")
        with self.assertRaisesRegex(RuntimeError, "event_time_source_escape"):
            event_source_boundary_status(start - 2_001, start)

    def test_trigger_threshold_is_prior_only_and_current_is_excluded(self):
        start = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp() * 1_000)
        bins = [(start + index * 15 * 60_000, Decimal("1")) for index in range(ROLLING_BINS)]
        bins.append((start + ROLLING_BINS * 15 * 60_000, Decimal("100")))
        triggers = build_raw_triggers(bins, percentile=Decimal("0.99"))
        self.assertEqual(len(triggers), 1)
        self.assertEqual(triggers[0]["threshold"], "1")

    def test_incomplete_prior_window_fails_closed(self):
        start = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp() * 1_000)
        bins = [(start + index * 15 * 60_000, Decimal("1")) for index in range(ROLLING_BINS + 1)]
        bins[100] = (bins[100][0] + 60_000, bins[100][1])
        with self.assertRaisesRegex(RuntimeError, "rolling_window_incomplete"):
            build_raw_triggers(bins, percentile=Decimal("0.99"))

    def test_merge_is_chained_not_anchored_to_first_trigger(self):
        triggers = [
            {"trigger_time_ms": value * 60_000, "notional": "1", "threshold": "1"}
            for value in (0, 120, 240)
        ]
        events = merge_triggers("BTC", "0.99", triggers)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["trigger_bin_count"], 3)

    def test_split_purge_keeps_full_24h_horizon_inside_split(self):
        safe = int(datetime(2025, 9, 30, tzinfo=timezone.utc).timestamp() * 1_000)
        unsafe = int(datetime(2025, 10, 2, 12, tzinfo=timezone.utc).timestamp() * 1_000)
        self.assertEqual(
            assign_split({"event_time_ms": safe, "trigger_bin_starts_ms": [safe]}),
            "DEVELOPMENT",
        )
        self.assertIsNone(assign_split({"event_time_ms": unsafe, "trigger_bin_starts_ms": [unsafe]}))

    def test_duckdb_compaction_deduplicates_equal_tids_and_liquidations(self):
        try:
            import duckdb  # noqa: F401
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            self.skipTest("duckdb/pyarrow not installed")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging = root / "staging"
            output = root / "output"
            staging.mkdir()
            output.mkdir()
            trade_rows = [
                {"tid": 1, "coin": "BTC", "event_time_ms": 1_756_000_000_000, "price": "100", "size": "2", "source": "s", "block_number": 1},
                {"tid": 1, "coin": "BTC", "event_time_ms": 1_756_000_000_000, "price": "100", "size": "2", "source": "s", "block_number": 2},
                {"tid": 2, "coin": "ETH", "event_time_ms": 1_756_000_060_000, "price": "10", "size": "3", "source": "s", "block_number": 2},
            ]
            liquidation_rows = [
                {"event_identity_sha256": "e", "tid": 1, "coin": "BTC", "event_time_ms": 1_756_000_000_000, "notional": "200", "source": "s", "block_number": 1},
                {"event_identity_sha256": "e", "tid": 1, "coin": "BTC", "event_time_ms": 1_756_000_000_000, "notional": "200", "source": "s", "block_number": 1},
            ]
            pq.write_table(pa.Table.from_pylist(trade_rows), staging / "btc_eth_block_tid_rows.parquet")
            pq.write_table(pa.Table.from_pylist(liquidation_rows), staging / "btc_eth_long_liquidation_legs.parquet")
            compact, bins = compact_stage(staging_dir=staging, output_dir=output)
            self.assertEqual(compact["unique_trade_count"], 2)
            self.assertEqual(compact["unique_long_liquidation_count"], 1)
            self.assertEqual(compact["duplicate_liquidation_rows"], 1)
            target_bin = 1_756_000_000_000 // (15 * 60_000) * (15 * 60_000)
            self.assertEqual(dict(bins["BTC"])[target_bin], Decimal("200"))

    def test_duckdb_compaction_rejects_cross_block_tid_conflict(self):
        try:
            import duckdb  # noqa: F401
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            self.skipTest("duckdb/pyarrow not installed")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging = root / "staging"
            output = root / "output"
            staging.mkdir()
            output.mkdir()
            rows = [
                {"tid": 1, "coin": "BTC", "event_time_ms": 1_756_000_000_000, "price": "100", "size": "2", "source": "s", "block_number": 1},
                {"tid": 1, "coin": "BTC", "event_time_ms": 1_756_000_000_000, "price": "101", "size": "2", "source": "s", "block_number": 2},
            ]
            pq.write_table(pa.Table.from_pylist(rows), staging / "btc_eth_block_tid_rows.parquet")
            pq.write_table(
                pa.table(
                    {
                        "event_identity_sha256": pa.array([], type=pa.string()),
                        "tid": pa.array([], type=pa.int64()),
                        "coin": pa.array([], type=pa.string()),
                        "event_time_ms": pa.array([], type=pa.int64()),
                        "notional": pa.array([], type=pa.string()),
                        "source": pa.array([], type=pa.string()),
                        "block_number": pa.array([], type=pa.int64()),
                    }
                ),
                staging / "btc_eth_long_liquidation_legs.parquet",
            )
            with self.assertRaisesRegex(RuntimeError, "conflicting_tid_across_blocks"):
                compact_stage(staging_dir=staging, output_dir=output)


if __name__ == "__main__":
    unittest.main()

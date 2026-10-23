from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from research_lab.alpha_program_v1.liquidation_stabilization_forward_capture import DailyHashChainWriter
from research_lab.alpha_program_v1.shared_feature_materializer import (
    _load_bounded_sources,
    build_liquidation_capability,
    build_oi_component,
    coverage_contains,
    load_closed_kline_jsonl,
)


def candle(open_time: int, timeframe_ms: int, close: float = 100.0) -> dict:
    return {
        "symbol": "BTCUSDT",
        "timeframe": "1h",
        "open_time": open_time,
        "close_time": open_time + timeframe_ms - 1,
        "open": close,
        "high": close + 1.0,
        "low": close - 1.0,
        "close": close,
        "volume": 1_000.0,
        "closed": True,
    }


class SharedFeatureMaterializerTest(unittest.TestCase):
    def test_bounded_source_loader_verifies_all_but_retains_only_requested_window(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            oi_root, liq_root, coverage_root = root / "oi", root / "liq", root / "coverage"
            oi = DailyHashChainWriter(oi_root, "observations.jsonl")
            liq = DailyHashChainWriter(liq_root, "events.jsonl")
            coverage = DailyHashChainWriter(coverage_root, "coverage.jsonl")
            as_of = 3 * 86_400_000
            # Unrequested and old rows are still chain-verified but not retained.
            for index in range(100):
                oi.append({
                    "symbol": "ALTUSDT", "period_end_ms": index * 300_000,
                    "sum_open_interest_value": "10",
                }, index * 300_000)
            latest = as_of - 300_000
            for timestamp, value in ((latest - 86_400_000, "100"), (latest, "110")):
                oi.append({
                    "symbol": "BTCUSDT", "period_end_ms": timestamp,
                    "sum_open_interest_value": value,
                }, timestamp)
            liq.append({"symbol": "ALTUSDT", "exchange_event_time_ms": as_of - 2_000}, as_of - 2_000)
            liq.append({"symbol": "BTCUSDT", "exchange_event_time_ms": as_of - 1_000}, as_of - 1_000)
            coverage.append({
                "interval_start_ms": as_of - 60_000, "interval_end_ms": as_of,
                "connected": True, "covered_symbols": ["ALTUSDT", "BTCUSDT", "ETHUSDT"],
            }, as_of)
            result = _load_bounded_sources(
                sorted(oi_root.glob("date=*/observations.jsonl")),
                sorted(liq_root.glob("date=*/events.jsonl")),
                sorted(coverage_root.glob("date=*/coverage.jsonl")),
                ["BTCUSDT"], as_of_ms=as_of,
            )
            oi_chain, oi_rows, liq_chain, liq_rows, coverage_chain, coverage_rows = result
            self.assertEqual(102, oi_chain["records"])
            self.assertEqual(2, len(oi_rows))
            self.assertEqual({"BTCUSDT"}, {row["symbol"] for row in oi_rows})
            self.assertEqual(2, liq_chain["records"])
            self.assertEqual(["BTCUSDT"], [row["symbol"] for row in liq_rows])
            self.assertEqual(1, coverage_chain["records"])
            self.assertEqual(("BTCUSDT",), coverage_rows[0]["covered_symbols"])

    def test_bounded_source_loader_remains_fail_closed_on_chain_corruption(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            oi_root = root / "oi"
            writer = DailyHashChainWriter(oi_root, "observations.jsonl")
            writer.append({
                "symbol": "BTCUSDT", "period_end_ms": 300_000,
                "sum_open_interest_value": "100",
            }, 300_000)
            path = next(oi_root.glob("date=*/observations.jsonl"))
            record = json.loads(path.read_text())
            record["sum_open_interest_value"] = "999"
            path.write_text(json.dumps(record) + "\n")
            with self.assertRaisesRegex(ValueError, "record hash mismatch"):
                _load_bounded_sources([path], [], [], ["BTCUSDT"], as_of_ms=600_000)

    def test_identical_raw_duplicates_are_collapsed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "1h.jsonl"
            first = candle(0, 3_600_000)
            second = candle(3_600_000, 3_600_000, 101.0)
            path.write_text("\n".join(json.dumps(row) for row in (first, first, second)) + "\n")
            frame, quality = load_closed_kline_jsonl(path, "1h", as_of_ms=10_800_000)
            self.assertEqual(2, len(frame))
            self.assertEqual(1, quality["duplicate_lines_collapsed"])
            self.assertEqual(2, quality["contiguous_tail_bars"])

    def test_conflicting_duplicate_quarantines_entire_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "1h.jsonl"
            first = candle(0, 3_600_000)
            changed = candle(0, 3_600_000, 105.0)
            clean = candle(3_600_000, 3_600_000, 106.0)
            path.write_text(json.dumps(first) + "\n" + json.dumps(changed) + "\n" + json.dumps(clean) + "\n")
            frame, quality = load_closed_kline_jsonl(path, "1h", as_of_ms=10_800_000)
            self.assertEqual([3_600_000], frame["open_time"].tolist())
            self.assertEqual(0, quality["quarantined_through_open_time"])
            self.assertEqual(["CONFLICTING_PREFIX_QUARANTINED"], quality["quality_codes"])

    def test_latest_conflict_leaves_no_usable_bar(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "1h.jsonl"
            first = candle(0, 3_600_000)
            changed = candle(0, 3_600_000, 105.0)
            path.write_text(json.dumps(first) + "\n" + json.dumps(changed) + "\n")
            frame, quality = load_closed_kline_jsonl(path, "1h", as_of_ms=10_800_000)
            self.assertTrue(frame.empty)
            self.assertEqual(1, quality["conflicting_natural_keys"])

    def test_future_and_open_bars_are_excluded(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "1h.jsonl"
            complete = candle(0, 3_600_000)
            future = candle(3_600_000, 3_600_000)
            opened = candle(0, 3_600_000)
            opened["closed"] = False
            path.write_text("\n".join(json.dumps(row) for row in (opened, complete, future)) + "\n")
            frame, quality = load_closed_kline_jsonl(path, "1h", as_of_ms=3_600_000)
            self.assertEqual([0], frame["open_time"].tolist())
            self.assertEqual(2, quality["invalid_or_future_lines"])

    def test_oi_changes_require_exact_reference_without_forward_fill(self) -> None:
        rows = [
            {"symbol": "BTCUSDT", "period_end_ms": 300_000, "sum_open_interest_value": "100"},
            {"symbol": "BTCUSDT", "period_end_ms": 600_000, "sum_open_interest_value": "110"},
            {"symbol": "BTCUSDT", "period_end_ms": 1_200_000, "sum_open_interest_value": "121"},
        ]
        component = build_oi_component(rows, "BTCUSDT", as_of_ms=1_200_000)
        self.assertIsNone(component["features"]["deriv.oi.change_5m_pct"])
        self.assertAlmostEqual(21.0, component["features"]["deriv.oi.change_15m_pct"])
        self.assertIn("UNAVAILABLE_EXACT_5M_REFERENCE", component["quality_codes"])

    def test_liquidation_zero_is_not_invented_without_coverage(self) -> None:
        component = build_liquidation_capability([], "BTCUSDT", as_of_ms=1_000)
        self.assertEqual(0, component["event_records"])
        self.assertFalse(component["zero_bins_valid"])
        self.assertFalse(component["valid_for_flow_decay"])
        self.assertIn("UNAVAILABLE_DURABLE_CONNECTION_COVERAGE", component["quality_codes"])

    def test_coverage_requires_gapless_requested_window(self) -> None:
        rows = [
            {"connected": True, "covered_symbols": ["BTCUSDT"], "interval_start_ms": 0, "interval_end_ms": 60_000},
            {"connected": True, "covered_symbols": ["BTCUSDT"], "interval_start_ms": 60_000, "interval_end_ms": 120_000},
        ]
        self.assertTrue(coverage_contains(rows, "BTCUSDT", 30_000, 100_000))
        self.assertFalse(coverage_contains(rows, "ETHUSDT", 30_000, 100_000))
        gap = [rows[0], {**rows[1], "interval_start_ms": 61_000}]
        self.assertFalse(coverage_contains(gap, "BTCUSDT", 30_000, 100_000))
        component = build_liquidation_capability(
            [], "BTCUSDT", as_of_ms=100_000, coverage_rows=rows, zero_window_start_ms=30_000
        )
        self.assertTrue(component["zero_bins_valid"])
        self.assertFalse(component["valid_for_flow_decay"])

    def test_oi_writer_fixture_preserves_chain_for_materializer_input(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            writer = DailyHashChainWriter(root, "observations.jsonl")
            writer.append({"symbol": "BTCUSDT", "period_end_ms": 300_000, "sum_open_interest_value": "100"}, 300_000)
            record = json.loads(next(root.glob("date=*/observations.jsonl")).read_text().splitlines()[0])
            component = build_oi_component([record], "BTCUSDT", as_of_ms=300_000)
            self.assertTrue(component["valid"])
            self.assertTrue(np.isfinite(component["features"]["deriv.oi.notional"]))


if __name__ == "__main__":
    unittest.main()

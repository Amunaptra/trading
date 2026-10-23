from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from research_lab.alpha_program_v1.liquidation_bin_aggregator_v1 import BIN_STEP_MS, aggregate_bin
from research_lab.alpha_program_v1.liquidation_stabilization_forward_capture import DailyHashChainWriter
from research_lab.alpha_program_v1.stabilization_reclaim_measurement_v1 import (
    _prepare_price_inputs,
    build_stabilization_measurement,
    build_stabilization_report,
    measure_expiry,
    measure_post_event_flow,
    measure_price_state,
    measure_short_horizon_price,
)


class MeasurePriceStateKnowledgeTimeTest(unittest.TestCase):
    def test_prepared_price_inputs_preserve_exact_measurement_payload(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = 3_600_000 * 300 + 60_000 * 40
            _write_klines(root, "BTCUSDT", "1h", 0, as_of, 3_600_000)
            _write_klines(root, "BTCUSDT", "4h", 0, as_of, 14_400_000)
            _write_klines(root, "BTCUSDT", "5m", 0, as_of, 300_000)
            _write_klines(root, "BTCUSDT", "15m", 0, as_of, 900_000)
            direct = measure_price_state(
                root, "BTCUSDT", as_of_ms=as_of, bin_end_ms=3_600_000 * 250
            )
            prepared = measure_price_state(
                root,
                "BTCUSDT",
                as_of_ms=as_of,
                bin_end_ms=3_600_000 * 250,
                prepared_inputs=_prepare_price_inputs(root, "BTCUSDT", as_of_ms=as_of),
            )
            self.assertEqual(direct, prepared)

    def test_knowledge_time_covers_short_horizon_sources_newer_than_1h_close(self) -> None:
        # 1h bars only advance to as_of_ms - step, so the latest 1h close is
        # always strictly older than as_of_ms; 5m/15m bars close far closer
        # to as_of_ms. If knowledge_time were the 1h close (the pre-fix
        # behavior), the 5m/15m source timestamps below would be newer than
        # knowledge_time -- exactly the leakage this test guards against.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            # 300h + 40m: meaningfully inside an hour, so the last completed
            # 5m/15m bars close well after the last completed 1h bar instead
            # of coinciding with it on an hour boundary.
            as_of = 3_600_000 * 300 + 60_000 * 40
            _write_klines(root, "BTCUSDT", "1h", 0, as_of, 3_600_000)
            _write_klines(root, "BTCUSDT", "4h", 0, as_of, 14_400_000)
            _write_klines(root, "BTCUSDT", "5m", 0, as_of, 300_000)
            _write_klines(root, "BTCUSDT", "15m", 0, as_of, 900_000)
            result = measure_price_state(root, "BTCUSDT", as_of_ms=as_of, bin_end_ms=0)
            self.assertTrue(result["valid"])
            self.assertEqual(as_of, result["knowledge_time"])
            self.assertLessEqual(result["knowledge_time"], as_of)
            source_1h_close = result["source_1h_close"]
            source_4h_close = result["source_4h_close"]
            source_5m_close = result["short_horizon"]["5m"]["source_close_time"]
            source_15m_close = result["short_horizon"]["15m"]["source_close_time"]
            # The short-horizon sources really are newer than the 1h close,
            # proving this isn't a vacuous check.
            self.assertGreater(source_5m_close, source_1h_close)
            self.assertGreater(source_15m_close, source_1h_close)
            for source_time in (source_1h_close, source_4h_close, source_5m_close, source_15m_close):
                self.assertLessEqual(source_time, result["knowledge_time"])
                self.assertLessEqual(source_time, as_of)


def coverage_row(symbol: str, start_ms: int, end_ms: int) -> dict:
    return {
        "connected": True,
        "covered_symbols": [symbol],
        "interval_start_ms": start_ms,
        "interval_end_ms": end_ms,
    }


def event_row(symbol: str, side: str, timestamp_ms: int, notional: float) -> dict:
    return {
        "symbol": symbol,
        "order_side": side,
        "exchange_event_time_ms": timestamp_ms,
        "notional": str(notional),
    }


def _write_klines(root: Path, symbol: str, timeframe: str, start_ms: int, end_ms: int, step_ms: int) -> None:
    path = root / "ws_collector/data/klines" / symbol / f"{timeframe}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    open_time = start_ms
    index = 0
    while open_time + step_ms - 1 <= end_ms:
        close = 100.0 * np.exp(index * 0.002)
        lines.append(
            json.dumps(
                {
                    "open_time": open_time,
                    "close_time": open_time + step_ms - 1,
                    "open": close * 0.999,
                    "high": close * 1.002,
                    "low": close * 0.998,
                    "close": close,
                    "volume": 10.0,
                    "quote_volume": 20_000_000.0,
                    "closed": True,
                }
            )
        )
        open_time += step_ms
        index += 1
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class MeasurePostEventFlowTest(unittest.TestCase):
    def test_uncovered_event_bin_is_unavailable(self) -> None:
        bin_row = aggregate_bin([], [], "BTCUSDT", bin_start_ms=0)
        result = measure_post_event_flow([], [], "BTCUSDT", bin_row, as_of_ms=BIN_STEP_MS * 5, liquidation_chain_ok=True)
        self.assertFalse(result["valid"])
        self.assertIn("UNAVAILABLE_DURABLE_CONNECTION_COVERAGE", result["quality_codes"])

    def test_broken_liquidation_chain_is_unavailable(self) -> None:
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS * 10)]
        bin_row = aggregate_bin([], coverage, "BTCUSDT", bin_start_ms=0, liquidation_chain_ok=False)
        result = measure_post_event_flow(
            [], coverage, "BTCUSDT", bin_row, as_of_ms=BIN_STEP_MS * 5, liquidation_chain_ok=False
        )
        self.assertFalse(result["valid"])
        self.assertIn("UNAVAILABLE_LIQUIDATION_CHAIN_INTEGRITY", result["quality_codes"])

    def test_no_completed_post_event_bin_yet_is_unavailable(self) -> None:
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS * 2)]
        bin_row = aggregate_bin([], coverage, "BTCUSDT", bin_start_ms=0)
        # as_of_ms is right at the event bin's own close; no future bin has
        # completed yet.
        result = measure_post_event_flow([], coverage, "BTCUSDT", bin_row, as_of_ms=BIN_STEP_MS, liquidation_chain_ok=True)
        self.assertFalse(result["valid"])
        self.assertEqual(0, result["post_bins_expected_count"])
        self.assertIn("UNAVAILABLE_NO_COMPLETED_POST_EVENT_BIN", result["quality_codes"])

    def test_gap_immediately_after_event_is_unavailable(self) -> None:
        # Event bin [0, step) is covered; nothing after it is covered.
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS)]
        bin_row = aggregate_bin([], coverage, "BTCUSDT", bin_start_ms=0)
        result = measure_post_event_flow(
            [], coverage, "BTCUSDT", bin_row, as_of_ms=BIN_STEP_MS * 4, liquidation_chain_ok=True
        )
        self.assertFalse(result["valid"])
        self.assertEqual(0, result["post_bins_observed_count"])
        self.assertIn("UNAVAILABLE_POST_EVENT_COVERAGE_GAP", result["quality_codes"])

    def test_partial_series_before_a_later_gap_fails_closed(self) -> None:
        # Two post-event bins are covered, then a gap before as_of_ms.
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS * 3)]
        bin_row = aggregate_bin([], coverage, "BTCUSDT", bin_start_ms=0)
        result = measure_post_event_flow(
            [], coverage, "BTCUSDT", bin_row, as_of_ms=BIN_STEP_MS * 5, liquidation_chain_ok=True
        )
        self.assertFalse(result["valid"])
        self.assertEqual(2, result["post_bins_observed_count"])
        self.assertEqual(4, result["post_bins_expected_count"])
        self.assertIn("UNAVAILABLE_POST_EVENT_COVERAGE_GAP", result["quality_codes"])
        # Partial evidence is still surfaced diagnostically, not hidden.
        self.assertIsNotNone(result["cumulative_sell_notional"])

    def test_complete_series_reports_cumulative_sums_and_ratios(self) -> None:
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS * 4)]
        events = [
            event_row("BTCUSDT", "SELL", 100, 1_000.0),  # event bin
            event_row("BTCUSDT", "SELL", BIN_STEP_MS + 100, 100.0),  # post bin 1
            event_row("BTCUSDT", "BUY", BIN_STEP_MS + 200, 50.0),
            event_row("BTCUSDT", "SELL", BIN_STEP_MS * 2 + 100, 200.0),  # post bin 2
        ]
        bin_row = aggregate_bin(events, coverage, "BTCUSDT", bin_start_ms=0)
        result = measure_post_event_flow(
            events, coverage, "BTCUSDT", bin_row, as_of_ms=BIN_STEP_MS * 3, liquidation_chain_ok=True
        )
        self.assertTrue(result["valid"])
        self.assertEqual(2, result["post_bins_observed_count"])
        self.assertEqual(2, result["post_bins_expected_count"])
        self.assertAlmostEqual(300.0, result["cumulative_sell_notional"])
        self.assertAlmostEqual(50.0, result["cumulative_buy_notional"])
        self.assertAlmostEqual(0.3, result["cumulative_sell_to_event_ratio"])
        self.assertAlmostEqual(50.0 / 300.0, result["cumulative_buy_to_sell_ratio"])
        self.assertEqual(["OK"], result["quality_codes"])

    def test_does_not_use_bins_beyond_as_of_ms(self) -> None:
        # Coverage extends well beyond as_of_ms, but as_of_ms itself only
        # allows one completed post-event bin.
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS * 50)]
        bin_row = aggregate_bin([], coverage, "BTCUSDT", bin_start_ms=0)
        result = measure_post_event_flow(
            [], coverage, "BTCUSDT", bin_row, as_of_ms=BIN_STEP_MS * 2, liquidation_chain_ok=True
        )
        self.assertEqual(1, result["post_bins_expected_count"])


class MeasureShortHorizonPriceTest(unittest.TestCase):
    def test_missing_file_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            result = measure_short_horizon_price(root, "BTCUSDT", as_of_ms=1_000_000, bin_end_ms=0)
            self.assertFalse(result["5m"]["available"])
            self.assertFalse(result["15m"]["available"])

    def test_bar_before_bin_end_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = 300_000 * 10
            _write_klines(root, "BTCUSDT", "5m", 0, as_of, 300_000)
            _write_klines(root, "BTCUSDT", "15m", 0, as_of, 900_000)
            result = measure_short_horizon_price(root, "BTCUSDT", as_of_ms=as_of, bin_end_ms=as_of + 300_000)
            self.assertFalse(result["5m"]["available"])
            self.assertIn("UNAVAILABLE_NO_COMPLETED_BAR_AFTER_BIN", result["5m"]["quality_codes"])

    def test_valid_bar_never_exceeds_as_of_ms_even_if_future_bars_exist(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = 300_000 * 10
            # Write bars well beyond as_of_ms too.
            _write_klines(root, "BTCUSDT", "5m", 0, as_of + 300_000 * 20, 300_000)
            _write_klines(root, "BTCUSDT", "15m", 0, as_of + 900_000 * 20, 900_000)
            result = measure_short_horizon_price(root, "BTCUSDT", as_of_ms=as_of, bin_end_ms=0)
            self.assertTrue(result["5m"]["available"])
            self.assertLessEqual(result["5m"]["knowledge_time"], as_of)
            self.assertTrue(result["15m"]["available"])
            self.assertLessEqual(result["15m"]["knowledge_time"], as_of)


class MeasureExpiryTest(unittest.TestCase):
    def test_never_invents_a_deadline_or_expired_verdict(self) -> None:
        result = measure_expiry(knowledge_time=10_000_000, bin_end_ms=0)
        self.assertEqual("UNCALIBRATED", result["state"])
        self.assertEqual("EXPIRY_POLICY_NOT_PREREGISTERED", result["reason"])
        self.assertFalse(result["policy_preregistered"])
        self.assertNotIn("expired", result)
        self.assertNotIn("measurement_window_hours", result)

    def test_missing_knowledge_time_still_reports_uncalibrated(self) -> None:
        result = measure_expiry(knowledge_time=None, bin_end_ms=0)
        self.assertIsNone(result["hours_since_bin_close"])
        self.assertEqual("UNCALIBRATED", result["state"])

    def test_hours_since_bin_close_is_a_plain_measurement(self) -> None:
        result = measure_expiry(knowledge_time=3_600_000 * 50, bin_end_ms=0)
        self.assertAlmostEqual(50.0, result["hours_since_bin_close"])


class BuildStabilizationReportTest(unittest.TestCase):
    def _seed(self, root: Path, as_of: int) -> None:
        _write_klines(root, "BTCUSDT", "1h", 0, as_of, 3_600_000)
        _write_klines(root, "BTCUSDT", "4h", 0, as_of, 14_400_000)
        _write_klines(root, "BTCUSDT", "5m", 0, as_of, 300_000)
        _write_klines(root, "BTCUSDT", "15m", 0, as_of, 900_000)
        coverage_writer = DailyHashChainWriter(
            root / "data_lake/market_events/binance_usdm/force_order_coverage", "coverage.jsonl"
        )
        coverage_writer.append(
            {"connected": True, "covered_symbols": ["BTCUSDT"], "interval_start_ms": 0, "interval_end_ms": as_of},
            as_of,
        )

    def test_classification_is_never_stabilized_continuing_or_expired(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = 3_600_000 * 300
            self._seed(root, as_of)
            report = build_stabilization_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=8)
            measurements = report["symbols"]["BTCUSDT"]
            self.assertTrue(measurements)
            states = {row["classification_state"] for row in measurements}
            self.assertFalse(states - {"UNCALIBRATED", "UNAVAILABLE"})

    def test_unavailable_flow_forces_unavailable_classification_even_with_valid_price(self) -> None:
        # This uses build_stabilization_measurement directly with a bounded,
        # explicitly-constructed bin_row rather than routing through
        # build_stabilization_report's "most recent completed 15m bin"
        # selection: that most-recent bin's own end always coincides with
        # as_of_ms, and a completed 1h bar can never close at or after that
        # exact instant (1h bars only complete every 60 minutes and close
        # 1ms before the next hour boundary), so it would correctly report
        # PRICE_AND_FLOW missing rather than FLOW-only -- that is production
        # behaving correctly, not a bug. Picking an event bin well before
        # as_of isolates "flow missing" from that structural price-timing
        # edge and proves FLOW-only failure with price genuinely valid.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = 3_600_000 * 300
            _write_klines(root, "BTCUSDT", "1h", 0, as_of, 3_600_000)
            _write_klines(root, "BTCUSDT", "4h", 0, as_of, 14_400_000)
            _write_klines(root, "BTCUSDT", "5m", 0, as_of, 300_000)
            _write_klines(root, "BTCUSDT", "15m", 0, as_of, 900_000)
            # No connection-coverage chain at all -> the event bin itself is
            # UNAVAILABLE, so flow must be UNAVAILABLE, independent of price.
            bin_row = aggregate_bin([], [], "BTCUSDT", bin_start_ms=3_600_000 * 250)
            measurement = build_stabilization_measurement(
                root,
                "BTCUSDT",
                bin_row,
                events=[],
                coverage_rows=[],
                liquidation_chain_ok=True,
                as_of_ms=as_of,
            )
            self.assertEqual("UNAVAILABLE", measurement["classification_state"])
            self.assertEqual("MISSING_REQUIRED_FLOW_MEASUREMENT", measurement["classification_reason"])
            self.assertEqual(["FLOW"], measurement["missing_required_measurements"])
            # Price evidence was in fact valid -- proving this isn't
            # coincidentally caused by missing price too.
            self.assertIn("price_reclaim", measurement)

    def test_both_price_and_flow_missing_reports_combined_reason(self) -> None:
        # Simultaneous missing evidence on both sides must not be hidden
        # behind a single-cause precedence: both reasons are surfaced
        # together in missing_required_measurements and the combined
        # classification_reason.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = 3_600_000 * 300
            # No kline history at all (price missing) and no coverage chain
            # (flow missing).
            bin_row = aggregate_bin([], [], "BTCUSDT", bin_start_ms=3_600_000 * 250)
            measurement = build_stabilization_measurement(
                root,
                "BTCUSDT",
                bin_row,
                events=[],
                coverage_rows=[],
                liquidation_chain_ok=True,
                as_of_ms=as_of,
            )
            self.assertEqual("UNAVAILABLE", measurement["classification_state"])
            self.assertEqual(
                "MISSING_REQUIRED_PRICE_AND_FLOW_MEASUREMENT", measurement["classification_reason"]
            )
            self.assertEqual(["PRICE", "FLOW"], measurement["missing_required_measurements"])
            self.assertNotIn("price_reclaim", measurement)

    def test_broken_liquidation_chain_propagates_to_unavailable_classification(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = BIN_STEP_MS * 20
            _write_klines(root, "BTCUSDT", "1h", 0, as_of, 3_600_000)
            _write_klines(root, "BTCUSDT", "4h", 0, as_of, 14_400_000)
            coverage_writer = DailyHashChainWriter(
                root / "data_lake/market_events/binance_usdm/force_order_coverage", "coverage.jsonl"
            )
            coverage_writer.append(
                {"connected": True, "covered_symbols": ["BTCUSDT"], "interval_start_ms": 0, "interval_end_ms": as_of},
                as_of,
            )
            liquidation_writer = DailyHashChainWriter(
                root / "data_lake/market_events/binance_usdm/force_order", "events.jsonl"
            )
            path, _ = liquidation_writer.append(event_row("BTCUSDT", "SELL", 1_000, 500.0), 1_000)
            record = json.loads(path.read_text(encoding="utf-8"))
            record["notional"] = "999999"
            path.write_text(json.dumps(record) + "\n", encoding="utf-8")

            report = build_stabilization_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=4)
            self.assertFalse(report["chain_status"]["liquidation"]["ok"])
            for row in report["symbols"]["BTCUSDT"]:
                self.assertEqual("UNAVAILABLE", row["classification_state"])
                self.assertIn("UNAVAILABLE_LIQUIDATION_CHAIN_INTEGRITY", row["flow"]["quality_codes"])

    def test_short_horizon_5m_15m_telemetry_is_present_and_bounded(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = 3_600_000 * 300
            self._seed(root, as_of)
            report = build_stabilization_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=2)
            measurements = report["symbols"]["BTCUSDT"]
            for row in measurements:
                if "short_horizon" in row:
                    self.assertIn("5m", row["short_horizon"])
                    self.assertIn("15m", row["short_horizon"])
                    for tf_row in row["short_horizon"].values():
                        if tf_row.get("available"):
                            self.assertLessEqual(tf_row["knowledge_time"], as_of)

    def test_deterministic_report_for_identical_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = 3_600_000 * 300
            self._seed(root, as_of)
            first = build_stabilization_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=4)
            second = build_stabilization_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=4)
            self.assertEqual(first["report_hash"], second["report_hash"])
            self.assertEqual(first, second)

    def test_report_has_no_strategy_or_order_fields(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = 3_600_000 * 300
            self._seed(root, as_of)
            report = build_stabilization_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=4)
            forbidden = {"side", "action", "entry", "order_type", "quantity", "leverage", "signal"}
            self.assertFalse(forbidden.intersection(report))
            self.assertEqual("NONE", report["runtime_authority"])


if __name__ == "__main__":
    unittest.main()

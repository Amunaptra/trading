from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.liquidation_bin_aggregator_v1 import BIN_STEP_MS
from research_lab.alpha_program_v1.liquidation_stabilization_forward_capture import DailyHashChainWriter
from research_lab.alpha_program_v1.oi_destruction_measurement_v1 import (
    build_oi_destruction_report,
    index_oi_by_exact_timestamp,
    measure_oi_destruction,
)


def oi_row(
    symbol: str, period_end_ms: int, value: float, *, received_at_ms: int | float | str | None = None
) -> dict:
    row = {"symbol": symbol, "period_end_ms": period_end_ms, "sum_open_interest_value": str(value)}
    if received_at_ms is not None:
        row["received_at_ms"] = received_at_ms
    return row


class IndexOiByExactTimestampTest(unittest.TestCase):
    def test_indexes_only_requested_symbol(self) -> None:
        rows = [
            oi_row("BTCUSDT", 300_000, 100.0, received_at_ms=300_050),
            oi_row("ETHUSDT", 300_000, 50.0, received_at_ms=300_050),
        ]
        index = index_oi_by_exact_timestamp(rows, "BTCUSDT", as_of_ms=1_000_000)
        self.assertEqual({300_000}, set(index))

    def test_conflicting_values_at_same_key_fail_closed(self) -> None:
        rows = [
            oi_row("BTCUSDT", 300_000, 100.0, received_at_ms=300_050),
            oi_row("BTCUSDT", 300_000, 105.0, received_at_ms=300_090),
        ]
        index = index_oi_by_exact_timestamp(rows, "BTCUSDT", as_of_ms=1_000_000)
        self.assertTrue(index[300_000]["conflict"])
        self.assertIsNone(index[300_000]["value"])

    def test_non_finite_oi_value_is_rejected_not_indexed(self) -> None:
        rows = [
            {"symbol": "BTCUSDT", "period_end_ms": 300_000, "sum_open_interest_value": "nan", "received_at_ms": 300_050},
            {"symbol": "BTCUSDT", "period_end_ms": 600_000, "sum_open_interest_value": "inf", "received_at_ms": 600_050},
            {"symbol": "BTCUSDT", "period_end_ms": 900_000, "sum_open_interest_value": "-5", "received_at_ms": 900_050},
            oi_row("BTCUSDT", 1_200_000, 100.0, received_at_ms=1_200_050),
        ]
        index = index_oi_by_exact_timestamp(rows, "BTCUSDT", as_of_ms=2_000_000)
        self.assertEqual({1_200_000}, set(index))

    def test_receipt_after_as_of_cutoff_is_excluded(self) -> None:
        rows = [oi_row("BTCUSDT", 300_000, 100.0, received_at_ms=1_000_001)]
        index = index_oi_by_exact_timestamp(rows, "BTCUSDT", as_of_ms=1_000_000)
        self.assertEqual({}, index)

    def test_receipt_exactly_at_as_of_cutoff_is_included(self) -> None:
        rows = [oi_row("BTCUSDT", 300_000, 100.0, received_at_ms=1_000_000)]
        index = index_oi_by_exact_timestamp(rows, "BTCUSDT", as_of_ms=1_000_000)
        self.assertEqual(100.0, index[300_000]["value"])

    def test_missing_received_at_ms_row_is_excluded_not_crashed(self) -> None:
        rows = [{"symbol": "BTCUSDT", "period_end_ms": 300_000, "sum_open_interest_value": "100.0"}]
        index = index_oi_by_exact_timestamp(rows, "BTCUSDT", as_of_ms=1_000_000)
        self.assertEqual({}, index)

    def test_invalid_received_at_ms_types_are_excluded_not_crashed(self) -> None:
        rows = [
            oi_row("BTCUSDT", 300_000, 100.0, received_at_ms=True),
            oi_row("BTCUSDT", 600_000, 100.0, received_at_ms=600_000.5),
            oi_row("BTCUSDT", 900_000, 100.0, received_at_ms=-5),
            oi_row("BTCUSDT", 1_200_000, 100.0, received_at_ms=float("nan")),
            oi_row("BTCUSDT", 1_500_000, 100.0, received_at_ms="1500050"),
        ]
        index = index_oi_by_exact_timestamp(rows, "BTCUSDT", as_of_ms=2_000_000)
        self.assertEqual({}, index)

    def test_whole_number_float_receipt_is_accepted_without_truncation(self) -> None:
        rows = [oi_row("BTCUSDT", 300_000, 100.0, received_at_ms=300_050.0)]
        index = index_oi_by_exact_timestamp(rows, "BTCUSDT", as_of_ms=1_000_000)
        self.assertEqual(300_050, index[300_000]["received_at_ms"])

    def test_same_value_duplicate_resolves_to_earliest_valid_receipt_regardless_of_order(self) -> None:
        early = oi_row("BTCUSDT", 300_000, 100.0, received_at_ms=300_050)
        late = oi_row("BTCUSDT", 300_000, 100.0, received_at_ms=300_090)
        for ordered_rows in ([early, late], [late, early]):
            index = index_oi_by_exact_timestamp(ordered_rows, "BTCUSDT", as_of_ms=1_000_000)
            self.assertFalse(index[300_000].get("conflict", False))
            self.assertEqual(100.0, index[300_000]["value"])
            self.assertEqual(300_050, index[300_000]["received_at_ms"])

    def test_future_conflicting_duplicate_is_excluded_before_conflict_resolution(self) -> None:
        rows = [
            oi_row("BTCUSDT", 300_000, 100.0, received_at_ms=300_050),
            # Received after the as_of cutoff: must not participate in
            # duplicate/conflict resolution at all.
            oi_row("BTCUSDT", 300_000, 999.0, received_at_ms=1_000_001),
        ]
        index = index_oi_by_exact_timestamp(rows, "BTCUSDT", as_of_ms=1_000_000)
        self.assertFalse(index[300_000].get("conflict", False))
        self.assertEqual(100.0, index[300_000]["value"])

    def test_conflict_is_sticky_regardless_of_arrival_order(self) -> None:
        rows = [
            oi_row("BTCUSDT", 300_000, 100.0, received_at_ms=300_050),
            oi_row("BTCUSDT", 300_000, 105.0, received_at_ms=300_090),
            oi_row("BTCUSDT", 300_000, 100.0, received_at_ms=300_130),
        ]
        for ordered_rows in (rows, list(reversed(rows))):
            index = index_oi_by_exact_timestamp(ordered_rows, "BTCUSDT", as_of_ms=1_000_000)
            self.assertTrue(index[300_000]["conflict"])
            self.assertIsNone(index[300_000]["value"])


class MeasureOiDestructionTest(unittest.TestCase):
    def test_missing_pre_reference_fails_closed(self) -> None:
        index = {BIN_STEP_MS: {"value": 100.0, "received_at_ms": BIN_STEP_MS + 5_000}}
        result = measure_oi_destruction(index, "BTCUSDT", bin_start_ms=0, bin_end_ms=BIN_STEP_MS)
        self.assertFalse(result["valid"])
        self.assertIsNone(result["change_pct"])
        self.assertIsNone(result["knowledge_time"])
        self.assertIn("UNAVAILABLE_MISSING_EXACT_5M_KEY", result["quality_codes"])

    def test_missing_post_reference_fails_closed(self) -> None:
        index = {0: {"value": 100.0, "received_at_ms": 5_000}}
        result = measure_oi_destruction(index, "BTCUSDT", bin_start_ms=0, bin_end_ms=BIN_STEP_MS)
        self.assertFalse(result["valid"])
        self.assertIsNone(result["change_pct"])
        self.assertIsNone(result["knowledge_time"])

    def test_both_exact_keys_present_computes_change_percent(self) -> None:
        index = {
            0: {"value": 100.0, "received_at_ms": 5_000},
            BIN_STEP_MS: {"value": 80.0, "received_at_ms": BIN_STEP_MS + 5_000},
        }
        result = measure_oi_destruction(index, "BTCUSDT", bin_start_ms=0, bin_end_ms=BIN_STEP_MS)
        self.assertTrue(result["valid"])
        self.assertAlmostEqual(-20.0, result["change_pct"])
        self.assertEqual(["OK"], result["quality_codes"])
        self.assertEqual(BIN_STEP_MS + 5_000, result["knowledge_time"])

    def test_unavailable_event_bin_forces_invalid_even_with_both_oi_values_present(self) -> None:
        index = {
            0: {"value": 100.0, "received_at_ms": 5_000},
            BIN_STEP_MS: {"value": 80.0, "received_at_ms": BIN_STEP_MS + 5_000},
        }
        result = measure_oi_destruction(
            index,
            "BTCUSDT",
            bin_start_ms=0,
            bin_end_ms=BIN_STEP_MS,
            bin_coverage_status="UNAVAILABLE",
            bin_quality_codes=["UNAVAILABLE_DURABLE_CONNECTION_COVERAGE"],
        )
        self.assertFalse(result["valid"])
        self.assertIsNone(result["change_pct"])
        self.assertIsNone(result["knowledge_time"])
        self.assertIn("UNAVAILABLE_DURABLE_CONNECTION_COVERAGE", result["quality_codes"])

    def test_identity_hash_distinguishes_unavailable_bin_from_covered_missing_key(self) -> None:
        # Same OI evidence (both keys missing -> both None), but the event
        # bin availability differs. The identity hash must not collide.
        index: dict[int, dict] = {}
        covered = measure_oi_destruction(index, "BTCUSDT", bin_start_ms=0, bin_end_ms=BIN_STEP_MS)
        unavailable = measure_oi_destruction(
            index,
            "BTCUSDT",
            bin_start_ms=0,
            bin_end_ms=BIN_STEP_MS,
            bin_coverage_status="UNAVAILABLE",
            bin_quality_codes=["UNAVAILABLE_LIQUIDATION_CHAIN_INTEGRITY"],
        )
        self.assertNotEqual(covered["observation_sha256"], unavailable["observation_sha256"])

    def test_no_classification_or_threshold_field_is_emitted(self) -> None:
        index = {
            0: {"value": 100.0, "received_at_ms": 5_000},
            BIN_STEP_MS: {"value": 50.0, "received_at_ms": BIN_STEP_MS + 5_000},
        }
        result = measure_oi_destruction(index, "BTCUSDT", bin_start_ms=0, bin_end_ms=BIN_STEP_MS)
        forbidden = {
            "classification",
            "confirmed",
            "destruction_threshold",
            "side",
            "action",
            "signal",
            "entry",
        }
        self.assertFalse(forbidden.intersection(result))

    def test_missing_receipt_timestamp_fails_closed_with_null_knowledge_time(self) -> None:
        index = {0: {"value": 100.0}, BIN_STEP_MS: {"value": 80.0}}
        result = measure_oi_destruction(index, "BTCUSDT", bin_start_ms=0, bin_end_ms=BIN_STEP_MS)
        self.assertFalse(result["valid"])
        self.assertIsNone(result["change_pct"])
        self.assertIsNone(result["knowledge_time"])
        self.assertIn("UNAVAILABLE_MISSING_RECEIPT_TIMESTAMP", result["quality_codes"])

    def test_invalid_receipt_timestamp_type_fails_closed_not_truncated(self) -> None:
        index = {
            0: {"value": 100.0, "received_at_ms": True},
            BIN_STEP_MS: {"value": 80.0, "received_at_ms": BIN_STEP_MS + 100.5},
        }
        result = measure_oi_destruction(index, "BTCUSDT", bin_start_ms=0, bin_end_ms=BIN_STEP_MS)
        self.assertFalse(result["valid"])
        self.assertIsNone(result["change_pct"])
        self.assertIsNone(result["knowledge_time"])

    def test_late_post_receipt_sets_knowledge_time_to_post_receipt(self) -> None:
        index = {
            0: {"value": 100.0, "received_at_ms": 1_000},
            BIN_STEP_MS: {"value": 80.0, "received_at_ms": BIN_STEP_MS + 200_000},
        }
        result = measure_oi_destruction(index, "BTCUSDT", bin_start_ms=0, bin_end_ms=BIN_STEP_MS)
        self.assertTrue(result["valid"])
        self.assertEqual(BIN_STEP_MS + 200_000, result["knowledge_time"])

    def test_later_pre_receipt_sets_knowledge_time_to_pre_receipt(self) -> None:
        # The pre-bin observation can arrive after the post-bin observation;
        # knowledge_time must reflect whichever receipt is actually latest.
        index = {
            0: {"value": 100.0, "received_at_ms": BIN_STEP_MS + 300_000},
            BIN_STEP_MS: {"value": 80.0, "received_at_ms": BIN_STEP_MS + 10_000},
        }
        result = measure_oi_destruction(index, "BTCUSDT", bin_start_ms=0, bin_end_ms=BIN_STEP_MS)
        self.assertTrue(result["valid"])
        self.assertEqual(BIN_STEP_MS + 300_000, result["knowledge_time"])

    def test_pre_and_post_references_preserve_received_at_ms(self) -> None:
        index = {
            0: {"value": 100.0, "received_at_ms": 1_234},
            BIN_STEP_MS: {"value": 80.0, "received_at_ms": 5_678 + BIN_STEP_MS},
        }
        result = measure_oi_destruction(index, "BTCUSDT", bin_start_ms=0, bin_end_ms=BIN_STEP_MS)
        self.assertEqual(1_234, result["pre_oi"]["received_at_ms"])
        self.assertEqual(5_678 + BIN_STEP_MS, result["post_oi"]["received_at_ms"])

    def test_schema_version_is_v2(self) -> None:
        index = {
            0: {"value": 100.0, "received_at_ms": 1_000},
            BIN_STEP_MS: {"value": 80.0, "received_at_ms": BIN_STEP_MS + 1_000},
        }
        result = measure_oi_destruction(index, "BTCUSDT", bin_start_ms=0, bin_end_ms=BIN_STEP_MS)
        self.assertEqual("OIDestructionMeasurementV2", result["schema_version"])


class BuildOiDestructionReportTest(unittest.TestCase):
    def test_deterministic_report_for_identical_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = BIN_STEP_MS * 5
            oi_writer = DailyHashChainWriter(root / "data_lake/market_state/binance_usdm/open_interest_5m", "observations.jsonl")
            timestamp = 0
            while timestamp <= as_of:
                oi_writer.append(
                    oi_row("BTCUSDT", timestamp, 100.0 + timestamp / 1000, received_at_ms=timestamp),
                    timestamp,
                )
                timestamp += 300_000
            coverage_writer = DailyHashChainWriter(
                root / "data_lake/market_events/binance_usdm/force_order_coverage", "coverage.jsonl"
            )
            coverage_writer.append(
                {"connected": True, "covered_symbols": ["BTCUSDT"], "interval_start_ms": 0, "interval_end_ms": as_of},
                as_of,
            )
            first = build_oi_destruction_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=2)
            second = build_oi_destruction_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=2)
            self.assertEqual(first["report_hash"], second["report_hash"])
            self.assertEqual(first, second)
            measurements = first["symbols"]["BTCUSDT"]
            self.assertEqual(2, len(measurements))
            self.assertTrue(all(row["valid"] for row in measurements))
            self.assertTrue(all(row["knowledge_time"] is not None for row in measurements))

    def test_broken_liquidation_chain_makes_all_measurements_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = BIN_STEP_MS * 5
            oi_writer = DailyHashChainWriter(
                root / "data_lake/market_state/binance_usdm/open_interest_5m", "observations.jsonl"
            )
            timestamp = 0
            while timestamp <= as_of:
                oi_writer.append(oi_row("BTCUSDT", timestamp, 100.0 + timestamp / 1000,
                                        received_at_ms=timestamp), timestamp)
                timestamp += 300_000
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
            path, _ = liquidation_writer.append(
                {"symbol": "BTCUSDT", "order_side": "SELL", "exchange_event_time_ms": 1_000, "notional": "500"}, 1_000
            )
            import json as jsonlib

            record = jsonlib.loads(path.read_text(encoding="utf-8"))
            record["notional"] = "999999"
            path.write_text(jsonlib.dumps(record) + "\n", encoding="utf-8")

            report = build_oi_destruction_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=2)
            self.assertFalse(report["chain_status"]["liquidation"]["ok"])
            measurements = report["symbols"]["BTCUSDT"]
            self.assertTrue(measurements)
            for row in measurements:
                self.assertFalse(row["valid"])
                self.assertIsNone(row["knowledge_time"])
                self.assertEqual("UNAVAILABLE", row["event_bin_coverage_status"])
                self.assertIn("UNAVAILABLE_LIQUIDATION_CHAIN_INTEGRITY", row["quality_codes"])
                self.assertEqual("OK", row["pre_oi"]["quality_code"])
                self.assertEqual("OK", row["post_oi"]["quality_code"])
                # Even though the OI values themselves exist and would
                # otherwise compute a clean change_pct.
                self.assertIsNone(row["change_pct"])

    def test_report_has_no_strategy_or_order_fields(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            report = build_oi_destruction_report(root, ["BTCUSDT"], as_of_ms=BIN_STEP_MS * 3, output_bins=1)
            forbidden = {"side", "action", "entry", "order_type", "quantity", "leverage", "signal"}
            self.assertFalse(forbidden.intersection(report))
            self.assertEqual("NONE", report["runtime_authority"])


class BuildOiDestructionReportAsOfIntegrationTest(unittest.TestCase):
    def test_as_of_cutoff_excludes_not_yet_received_oi_row(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = BIN_STEP_MS * 5
            oi_writer = DailyHashChainWriter(
                root / "data_lake/market_state/binance_usdm/open_interest_5m", "observations.jsonl"
            )
            oi_writer.append(
                oi_row("BTCUSDT", 3 * BIN_STEP_MS, 100.0, received_at_ms=3 * BIN_STEP_MS + 30_000),
                3 * BIN_STEP_MS,
            )
            oi_writer.append(
                oi_row("BTCUSDT", 4 * BIN_STEP_MS, 95.0, received_at_ms=4 * BIN_STEP_MS + 30_000),
                4 * BIN_STEP_MS,
            )
            # This is the post-reference of the most recent bin, and its own
            # period_end_ms equals the report's as_of cutoff exactly. It is
            # received strictly after that cutoff, so this report must not
            # be able to use it even though it exists on disk.
            oi_writer.append(
                oi_row("BTCUSDT", 5 * BIN_STEP_MS, 80.0, received_at_ms=5 * BIN_STEP_MS + 1),
                5 * BIN_STEP_MS,
            )
            coverage_writer = DailyHashChainWriter(
                root / "data_lake/market_events/binance_usdm/force_order_coverage", "coverage.jsonl"
            )
            coverage_writer.append(
                {"connected": True, "covered_symbols": ["BTCUSDT"], "interval_start_ms": 0, "interval_end_ms": as_of},
                as_of,
            )

            report = build_oi_destruction_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=2)
            measurements = report["symbols"]["BTCUSDT"]
            self.assertEqual(2, len(measurements))
            earlier_bin, later_bin = measurements
            self.assertTrue(earlier_bin["valid"])
            self.assertIsNotNone(earlier_bin["knowledge_time"])
            self.assertFalse(later_bin["valid"])
            self.assertIsNone(later_bin["knowledge_time"])
            self.assertEqual("UNAVAILABLE_MISSING_EXACT_5M_KEY", later_bin["post_oi"]["quality_code"])

            # The excluded row is genuinely present on disk under a plain
            # exact-key lookup at its own receipt time -- proving the
            # exclusion above is specifically the as_of cutoff, not a data
            # or bin-window problem.
            plain_index = index_oi_by_exact_timestamp(
                [oi_row("BTCUSDT", 5 * BIN_STEP_MS, 80.0, received_at_ms=5 * BIN_STEP_MS + 1)],
                "BTCUSDT",
                as_of_ms=5 * BIN_STEP_MS + 1,
            )
            self.assertEqual(80.0, plain_index[5 * BIN_STEP_MS]["value"])


if __name__ == "__main__":
    unittest.main()

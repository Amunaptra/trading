from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.liquidation_bin_aggregator_v1 import (
    BIN_STEP_MS,
    aggregate_bin,
    build_bins_with_tail_rank,
    build_liquidation_bin_report,
    completed_bin_starts,
    compute_tail_rank,
)
from research_lab.alpha_program_v1.liquidation_stabilization_forward_capture import DailyHashChainWriter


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


class CompletedBinStartsTest(unittest.TestCase):
    def test_on_boundary_returns_prior_completed_bin(self) -> None:
        starts = completed_bin_starts(BIN_STEP_MS * 5, count=1)
        self.assertEqual([BIN_STEP_MS * 4], starts)

    def test_off_boundary_still_returns_last_fully_completed_bin(self) -> None:
        starts = completed_bin_starts(BIN_STEP_MS * 5 + 1, count=1)
        self.assertEqual([BIN_STEP_MS * 4], starts)

    def test_count_returns_consecutive_prior_bins_in_order(self) -> None:
        starts = completed_bin_starts(BIN_STEP_MS * 5, count=3)
        self.assertEqual([BIN_STEP_MS * 2, BIN_STEP_MS * 3, BIN_STEP_MS * 4], starts)


class AggregateBinTest(unittest.TestCase):
    def test_uncovered_bin_is_unavailable_not_zero(self) -> None:
        result = aggregate_bin([], [], "BTCUSDT", bin_start_ms=0)
        self.assertEqual("UNAVAILABLE", result["coverage_status"])
        self.assertIsNone(result["sell_notional"])
        self.assertIn("UNAVAILABLE_DURABLE_CONNECTION_COVERAGE", result["quality_codes"])

    def test_covered_bin_with_no_events_is_a_valid_zero(self) -> None:
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS)]
        result = aggregate_bin([], coverage, "BTCUSDT", bin_start_ms=0)
        self.assertEqual("COVERED", result["coverage_status"])
        self.assertEqual(0.0, result["sell_notional"])
        self.assertEqual(0, result["sell_count"])

    def test_covered_bin_sums_buy_and_sell_notional_separately(self) -> None:
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS)]
        events = [
            event_row("BTCUSDT", "SELL", 1_000, 500.0),
            event_row("BTCUSDT", "SELL", 2_000, 250.0),
            event_row("BTCUSDT", "BUY", 3_000, 100.0),
            event_row("ETHUSDT", "SELL", 1_500, 999.0),
            event_row("BTCUSDT", "SELL", BIN_STEP_MS + 10, 999.0),  # outside bin
        ]
        result = aggregate_bin(events, coverage, "BTCUSDT", bin_start_ms=0)
        self.assertEqual(750.0, result["sell_notional"])
        self.assertEqual(2, result["sell_count"])
        self.assertEqual(100.0, result["buy_notional"])
        self.assertEqual(1, result["buy_count"])

    def test_no_raw_payload_leaks_into_bin_output(self) -> None:
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS)]
        events = [{**event_row("BTCUSDT", "SELL", 1_000, 500.0), "raw_payload": {"secret": True}}]
        result = aggregate_bin(events, coverage, "BTCUSDT", bin_start_ms=0)
        self.assertNotIn("raw_payload", result)
        self.assertNotIn("raw_payload", str(result.keys()))

    def test_broken_liquidation_chain_is_unavailable_even_with_full_coverage(self) -> None:
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS)]
        result = aggregate_bin([], coverage, "BTCUSDT", bin_start_ms=0, liquidation_chain_ok=False)
        self.assertEqual("UNAVAILABLE", result["coverage_status"])
        self.assertIsNone(result["sell_notional"])
        self.assertIn("UNAVAILABLE_LIQUIDATION_CHAIN_INTEGRITY", result["quality_codes"])

    def test_broken_liquidation_chain_ignores_any_events_present(self) -> None:
        # Even if stray event rows exist, a broken chain must not be trusted
        # to compute a confident zero or a confident sum from them.
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS)]
        events = [event_row("BTCUSDT", "SELL", 1_000, 500.0)]
        result = aggregate_bin(events, coverage, "BTCUSDT", bin_start_ms=0, liquidation_chain_ok=False)
        self.assertIsNone(result["sell_notional"])
        self.assertIsNone(result["sell_count"])

    def test_non_finite_notional_makes_the_whole_bin_unavailable_not_a_partial_sum(self) -> None:
        # A non-finite/negative notional inside a covered bin's window must
        # not silently drop to a partial (still-COVERED) sum built from only
        # the valid rows: the whole bin's aggregate becomes untrustworthy and
        # is reported UNAVAILABLE, never a confident (even if partial) number.
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS)]
        events = [
            event_row("BTCUSDT", "SELL", 1_000, 500.0),
            {**event_row("BTCUSDT", "SELL", 2_000, 0.0), "notional": "nan"},
            {**event_row("BTCUSDT", "BUY", 3_000, 0.0), "notional": "inf"},
            {**event_row("BTCUSDT", "BUY", 4_000, 0.0), "notional": "-5"},
        ]
        result = aggregate_bin(events, coverage, "BTCUSDT", bin_start_ms=0)
        self.assertEqual("UNAVAILABLE", result["coverage_status"])
        self.assertIsNone(result["sell_notional"])
        self.assertIsNone(result["sell_count"])
        self.assertIsNone(result["buy_notional"])
        self.assertIsNone(result["buy_count"])
        self.assertIn("UNAVAILABLE_INVALID_EVENT_DATA", result["quality_codes"])

    def test_bin_with_invalid_event_data_cannot_enter_tail_history(self) -> None:
        # An UNAVAILABLE_INVALID_EVENT_DATA bin must be treated exactly like
        # any other ineligible bin by the tail-rank builder: its own
        # tail_rank state is UNAVAILABLE, it must not contribute a value to
        # the percentile history pool used by later bins, and it must reset
        # the consecutive-eligible run (breaking warmup continuity) just like
        # an uncovered bin or a broken chain would.
        coverage = [coverage_row("BTCUSDT", 0, BIN_STEP_MS * 3)]
        events = [
            # bin 0 [0, step): a poisoned bin with one non-finite notional
            # alongside an otherwise valid-looking SELL event.
            event_row("BTCUSDT", "SELL", 100, 500.0),
            {**event_row("BTCUSDT", "SELL", 200, 0.0), "notional": "nan"},
            # bin 1 [step, 2*step): clean, valid, covered.
            event_row("BTCUSDT", "SELL", BIN_STEP_MS + 100, 10.0),
        ]
        result = build_bins_with_tail_rank(
            events, coverage, "BTCUSDT", as_of_ms=BIN_STEP_MS * 3, output_bins=3, tail_history_bins=10
        )
        self.assertEqual(3, len(result))
        poisoned_bin, next_bin, _ = result
        self.assertEqual(0, poisoned_bin["bin_start_ms"])
        self.assertEqual("UNAVAILABLE", poisoned_bin["coverage_status"])
        self.assertIn("UNAVAILABLE_INVALID_EVENT_DATA", poisoned_bin["quality_codes"])
        self.assertEqual("UNAVAILABLE", poisoned_bin["tail_rank"]["state"])
        # The next (clean, covered) bin must not have inherited any history
        # from the poisoned bin: its eligible run restarts at itself, and its
        # history pool is empty, not seeded with the poisoned bin's (would-be)
        # sell notional.
        self.assertEqual("WARMUP", next_bin["tail_rank"]["state"])
        self.assertEqual(0, next_bin["tail_rank"]["eligible_history_bins"])
        self.assertEqual(next_bin["bin_start_ms"], next_bin["tail_rank"]["eligible_run_start_ms"])


class ComputeTailRankTest(unittest.TestCase):
    def test_empty_history_returns_zero(self) -> None:
        self.assertEqual(0.0, compute_tail_rank([], 100.0))

    def test_percentile_counts_values_at_or_below_current(self) -> None:
        self.assertAlmostEqual(0.75, compute_tail_rank([10.0, 20.0, 30.0, 40.0], 30.0))

    def test_only_uses_provided_prior_history_not_current_bin(self) -> None:
        # The caller is responsible for excluding the current bin from history;
        # this function must not special-case or peek beyond what it is given.
        self.assertEqual(1.0, compute_tail_rank([5.0], 5.0))


class BuildBinsWithTailRankTest(unittest.TestCase):
    def test_warmup_state_before_30_days_of_eligible_history(self) -> None:
        as_of = BIN_STEP_MS * 10
        coverage = [coverage_row("BTCUSDT", 0, as_of)]
        bins = build_bins_with_tail_rank([], coverage, "BTCUSDT", as_of_ms=as_of, output_bins=1, tail_history_bins=20)
        self.assertEqual(1, len(bins))
        self.assertEqual("WARMUP", bins[0]["tail_rank"]["state"])
        self.assertIsNone(bins[0]["tail_rank"]["sell_notional_percentile"])

    def test_unavailable_bin_has_unavailable_tail_rank_state(self) -> None:
        as_of = BIN_STEP_MS * 10
        bins = build_bins_with_tail_rank([], [], "BTCUSDT", as_of_ms=as_of, output_bins=1, tail_history_bins=5)
        self.assertEqual("UNAVAILABLE", bins[0]["coverage_status"])
        self.assertEqual("UNAVAILABLE", bins[0]["tail_rank"]["state"])

    def test_tail_rank_uses_only_prior_eligible_bins(self) -> None:
        day_ms = 86_400_000
        as_of = day_ms * 31  # comfortably past the 30-day warmup reference
        coverage = [coverage_row("BTCUSDT", 0, as_of)]
        bins_per_day = day_ms // BIN_STEP_MS
        events = [event_row("BTCUSDT", "SELL", i * BIN_STEP_MS + 1, 10.0) for i in range(bins_per_day * 30)]
        # Make the final output bin's own sell notional larger than all history.
        last_start = ((as_of // BIN_STEP_MS) - 1) * BIN_STEP_MS
        events.append(event_row("BTCUSDT", "SELL", last_start + 1, 10_000.0))
        result = build_bins_with_tail_rank(
            events, coverage, "BTCUSDT", as_of_ms=as_of, output_bins=1, tail_history_bins=bins_per_day * 30
        )
        self.assertEqual(1, len(result))
        self.assertEqual("OK", result[0]["tail_rank"]["state"])
        self.assertEqual(1.0, result[0]["tail_rank"]["sell_notional_percentile"])
        self.assertEqual(bins_per_day * 30, result[0]["tail_rank"]["eligible_history_bins"])

    def test_sparse_one_bin_history_stays_warmup_not_ok(self) -> None:
        # Only the single most-recent bin is actually covered; everything
        # else in the requested 30-day lookback window is uncovered. The
        # requested window spanning 30 calendar days must not be mistaken
        # for 30 days of *actual* eligible history.
        day_ms = 86_400_000
        as_of = day_ms * 31
        last_start = ((as_of // BIN_STEP_MS) - 1) * BIN_STEP_MS
        coverage = [coverage_row("BTCUSDT", last_start, as_of)]
        result = build_bins_with_tail_rank(
            [], coverage, "BTCUSDT", as_of_ms=as_of, output_bins=1, tail_history_bins=day_ms // BIN_STEP_MS * 30
        )
        self.assertEqual(1, len(result))
        self.assertEqual("COVERED", result[0]["coverage_status"])
        self.assertEqual("WARMUP", result[0]["tail_rank"]["state"])
        self.assertEqual(0, result[0]["tail_rank"]["warmup_complete_days_elapsed"])
        self.assertEqual(last_start, result[0]["tail_rank"]["eligible_run_start_ms"])

    def test_coverage_gap_restarts_eligibility_clock_and_history(self) -> None:
        # 35 days of covered history, then a multi-day gap, then coverage
        # resumes for only a few days up to "now". The gap must restart the
        # warmup clock and discard the pre-gap history pool.
        day_ms = 86_400_000
        as_of = day_ms * 40
        resume_start = day_ms * 37
        coverage = [
            coverage_row("BTCUSDT", 0, day_ms * 35),  # old segment, ends well before "now"
            coverage_row("BTCUSDT", resume_start, as_of),  # resumed after a real 2-day gap
        ]
        bins_per_day = day_ms // BIN_STEP_MS
        result = build_bins_with_tail_rank(
            [], coverage, "BTCUSDT", as_of_ms=as_of, output_bins=1, tail_history_bins=bins_per_day * 40
        )
        self.assertEqual(1, len(result))
        self.assertEqual("COVERED", result[0]["coverage_status"])
        self.assertEqual("WARMUP", result[0]["tail_rank"]["state"])
        self.assertEqual(resume_start, result[0]["tail_rank"]["eligible_run_start_ms"])
        self.assertLess(result[0]["tail_rank"]["warmup_complete_days_elapsed"], 30)


class BuildLiquidationBinReportTest(unittest.TestCase):
    def test_deterministic_report_for_identical_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = BIN_STEP_MS * 200
            coverage_writer = DailyHashChainWriter(
                root / "data_lake/market_events/binance_usdm/force_order_coverage", "coverage.jsonl"
            )
            coverage_writer.append(
                {
                    "connected": True,
                    "covered_symbols": ["BTCUSDT"],
                    "interval_start_ms": 0,
                    "interval_end_ms": as_of,
                },
                as_of,
            )
            first = build_liquidation_bin_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=4)
            second = build_liquidation_bin_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=4)
            self.assertEqual(first["report_hash"], second["report_hash"])
            self.assertEqual(first, second)

    def test_tampered_liquidation_chain_makes_all_bins_unavailable_not_zero(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            as_of = BIN_STEP_MS * 20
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
            import json as jsonlib

            record = jsonlib.loads(path.read_text(encoding="utf-8"))
            record["notional"] = "999999"
            path.write_text(jsonlib.dumps(record) + "\n", encoding="utf-8")

            report = build_liquidation_bin_report(root, ["BTCUSDT"], as_of_ms=as_of, output_bins=4)
            self.assertFalse(report["chain_status"]["liquidation"]["ok"])
            bins = report["symbols"]["BTCUSDT"]
            self.assertTrue(bins)
            for bin_row in bins:
                self.assertEqual("UNAVAILABLE", bin_row["coverage_status"])
                self.assertIsNone(bin_row["sell_notional"])
                self.assertIn("UNAVAILABLE_LIQUIDATION_CHAIN_INTEGRITY", bin_row["quality_codes"])
                self.assertEqual("UNAVAILABLE", bin_row["tail_rank"]["state"])

    def test_report_has_no_strategy_or_order_fields(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            report = build_liquidation_bin_report(root, ["BTCUSDT"], as_of_ms=BIN_STEP_MS * 10, output_bins=2)
            forbidden = {"side", "action", "entry", "order_type", "quantity", "leverage", "signal"}
            self.assertFalse(forbidden.intersection(report))
            self.assertEqual("NONE", report["runtime_authority"])


if __name__ == "__main__":
    unittest.main()

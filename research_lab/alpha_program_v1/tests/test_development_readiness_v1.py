from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.development_readiness_v1 import (
    DAY_MS,
    OI_STEP_MS,
    build_readiness_report,
    determine_warmup,
    measure_coverage,
    measure_liquidation_events,
    measure_open_interest,
)
from research_lab.alpha_program_v1.liquidation_stabilization_forward_capture import DailyHashChainWriter


WARMUP_MS = 30 * DAY_MS


def _write_coverage(root: Path, symbol: str, start_ms: int, end_ms: int) -> None:
    writer = DailyHashChainWriter(root / "data_lake/market_events/binance_usdm/force_order_coverage", "coverage.jsonl")
    cursor = start_ms
    step = DAY_MS
    sequence = 0
    while cursor < end_ms:
        chunk_end = min(cursor + step, end_ms)
        sequence += 1
        writer.append(
            {
                "schema_version": "BinanceUsdmForceOrderConnectionCoverageV1",
                "connection_sequence": sequence,
                "interval_start_ms": cursor,
                "interval_end_ms": chunk_end,
                "duration_ms": chunk_end - cursor,
                "connected": True,
                "covered_symbols": [symbol],
            },
            chunk_end,
        )
        cursor = chunk_end


def _write_oi(root: Path, symbol: str, start_ms: int, end_ms: int, *, skip: set[int] | None = None) -> None:
    writer = DailyHashChainWriter(root / "data_lake/market_state/binance_usdm/open_interest_5m", "observations.jsonl")
    skip = skip or set()
    timestamp = start_ms
    while timestamp <= end_ms:
        if timestamp not in skip:
            writer.append(
                {"symbol": symbol, "period_end_ms": timestamp, "sum_open_interest_value": "100"}, timestamp
            )
        timestamp += OI_STEP_MS


def _write_klines(root: Path, symbol: str, timeframe: str, start_ms: int, end_ms: int, step_ms: int) -> None:
    path = root / "ws_collector/data/klines" / symbol / f"{timeframe}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    open_time = start_ms
    while open_time + step_ms - 1 <= end_ms:
        close_time = open_time + step_ms - 1
        lines.append(
            json.dumps(
                {
                    "open_time": open_time,
                    "close_time": close_time,
                    "open": 100.0,
                    "high": 101.0,
                    "low": 99.0,
                    "close": 100.0,
                    "volume": 10.0,
                    "quote_volume": 1_000.0,
                    "closed": True,
                }
            )
        )
        open_time += step_ms
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_klines_with_gap(
    root: Path, symbol: str, timeframe: str, start_ms: int, end_ms: int, step_ms: int, *, skip_open_time: int
) -> None:
    path = root / "ws_collector/data/klines" / symbol / f"{timeframe}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    open_time = start_ms
    while open_time + step_ms - 1 <= end_ms:
        if open_time != skip_open_time:
            close_time = open_time + step_ms - 1
            lines.append(
                json.dumps(
                    {
                        "open_time": open_time,
                        "close_time": close_time,
                        "open": 100.0,
                        "high": 101.0,
                        "low": 99.0,
                        "close": 100.0,
                        "volume": 10.0,
                        "quote_volume": 1_000.0,
                        "closed": True,
                    }
                )
            )
        open_time += step_ms
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _seed_full_history(root: Path, symbol: str, *, start_ms: int, as_of_ms: int) -> None:
    _write_coverage(root, symbol, start_ms, as_of_ms)
    _write_oi(root, symbol, start_ms, as_of_ms)
    _write_klines(root, symbol, "1h", start_ms - 3_600_000 * 200, as_of_ms, 3_600_000)
    _write_klines(root, symbol, "4h", start_ms - 14_400_000 * 60, as_of_ms, 14_400_000)


class DetermineWarmupTest(unittest.TestCase):
    def test_none_reference_is_incomplete(self) -> None:
        result = determine_warmup(None, 1_000)
        self.assertFalse(result["complete"])
        self.assertIsNone(result["reference_start_ms"])

    def test_exact_30_day_boundary_is_complete(self) -> None:
        result = determine_warmup(0, WARMUP_MS)
        self.assertTrue(result["complete"])
        self.assertEqual(30, result["complete_days_elapsed"])

    def test_one_day_short_is_incomplete(self) -> None:
        result = determine_warmup(0, WARMUP_MS - DAY_MS)
        self.assertFalse(result["complete"])
        self.assertEqual(29, result["complete_days_elapsed"])

    def test_non_midnight_start_one_ms_before_30_full_days_is_incomplete(self) -> None:
        # A source that starts mid-day must not be credited with a full
        # first calendar day: exactly one millisecond short of 30 full
        # elapsed 24h periods from the exact start instant must fail.
        reference_start_ms = 12 * 3_600_000  # noon, not a day boundary
        as_of_ms = reference_start_ms + WARMUP_MS - 1
        result = determine_warmup(reference_start_ms, as_of_ms)
        self.assertFalse(result["complete"])
        self.assertEqual(29, result["complete_days_elapsed"])

    def test_non_midnight_start_exact_30_full_days_is_complete(self) -> None:
        reference_start_ms = 12 * 3_600_000  # noon, not a day boundary
        as_of_ms = reference_start_ms + WARMUP_MS
        result = determine_warmup(reference_start_ms, as_of_ms)
        self.assertTrue(result["complete"])
        self.assertEqual(30, result["complete_days_elapsed"])


class MeasureHelpersTest(unittest.TestCase):
    def test_coverage_gap_is_reported(self) -> None:
        rows = [
            {"connected": True, "covered_symbols": ["BTCUSDT"], "interval_start_ms": 0, "interval_end_ms": 100},
        ]
        result = measure_coverage(rows, "BTCUSDT", 0, 200)
        self.assertFalse(result["gapless"])
        self.assertEqual("NOT_READY_COVERAGE_GAP", result["quality_code"])

    def test_oi_missing_exact_key_is_reported(self) -> None:
        rows = [{"symbol": "BTCUSDT", "period_end_ms": 0}, {"symbol": "BTCUSDT", "period_end_ms": OI_STEP_MS}]
        result = measure_open_interest(rows, "BTCUSDT", 0, OI_STEP_MS * 2)
        self.assertFalse(result["complete"])
        self.assertEqual(1, result["missing_keys"])
        self.assertEqual(OI_STEP_MS * 2, result["first_missing_key_ms"])

    def test_oi_expected_keys_use_epoch_grid_not_window_start_offset(self) -> None:
        # window_start_ms=100_000 is not a multiple of OI_STEP_MS; the first
        # expected grid key must still be the next real 5m boundary
        # (300_000), not 100_000, 400_000, ... .
        rows = [{"symbol": "BTCUSDT", "period_end_ms": 300_000}, {"symbol": "BTCUSDT", "period_end_ms": 600_000}]
        result = measure_open_interest(rows, "BTCUSDT", 100_000, 600_000)
        self.assertTrue(result["complete"])
        self.assertEqual(2, result["expected_keys"])

    def test_event_counts_split_by_side(self) -> None:
        rows = [
            {"symbol": "BTCUSDT", "exchange_event_time_ms": 10, "order_side": "SELL"},
            {"symbol": "BTCUSDT", "exchange_event_time_ms": 20, "order_side": "BUY"},
            {"symbol": "ETHUSDT", "exchange_event_time_ms": 15, "order_side": "SELL"},
        ]
        result = measure_liquidation_events(rows, "BTCUSDT", 0, 100)
        self.assertEqual(1, result["buy_count"])
        self.assertEqual(1, result["sell_count"])
        self.assertEqual(2, result["total_count"])


class BuildReadinessReportTest(unittest.TestCase):
    def test_gapless_full_history_is_ready(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            start = 0
            as_of = WARMUP_MS
            _seed_full_history(root, "BTCUSDT", start_ms=start, as_of_ms=as_of)
            report = build_readiness_report(root, ["BTCUSDT"], as_of_ms=as_of)
            self.assertEqual("READY", report["overall_status"])
            self.assertEqual([], report["reason_codes"])

    def test_insufficient_chronology_blocks_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            start = 0
            as_of = WARMUP_MS - DAY_MS
            _seed_full_history(root, "BTCUSDT", start_ms=start, as_of_ms=as_of)
            report = build_readiness_report(root, ["BTCUSDT"], as_of_ms=as_of)
            self.assertEqual("NOT_READY", report["overall_status"])
            self.assertIn("NOT_READY_WARMUP_INCOMPLETE", report["reason_codes"])

    def test_coverage_gap_blocks_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            start = 0
            as_of = WARMUP_MS
            _write_coverage(root, "BTCUSDT", start, as_of - DAY_MS)  # gap in the last day
            _write_oi(root, "BTCUSDT", start, as_of)
            _write_klines(root, "BTCUSDT", "1h", start - 3_600_000 * 200, as_of, 3_600_000)
            _write_klines(root, "BTCUSDT", "4h", start - 14_400_000 * 60, as_of, 14_400_000)
            report = build_readiness_report(root, ["BTCUSDT"], as_of_ms=as_of)
            self.assertEqual("NOT_READY", report["overall_status"])
            self.assertIn("NOT_READY_COVERAGE_GAP", report["reason_codes"])

    def test_missing_exact_oi_key_blocks_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            start = 0
            as_of = WARMUP_MS
            _write_coverage(root, "BTCUSDT", start, as_of)
            _write_oi(root, "BTCUSDT", start, as_of, skip={as_of - OI_STEP_MS})
            _write_klines(root, "BTCUSDT", "1h", start - 3_600_000 * 200, as_of, 3_600_000)
            _write_klines(root, "BTCUSDT", "4h", start - 14_400_000 * 60, as_of, 14_400_000)
            report = build_readiness_report(root, ["BTCUSDT"], as_of_ms=as_of)
            self.assertEqual("NOT_READY", report["overall_status"])
            self.assertIn("NOT_READY_OI_EXACT_KEY_MISSING", report["reason_codes"])

    def test_malformed_chain_is_reported_as_chain_integrity_failure(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            start = 0
            as_of = WARMUP_MS
            _seed_full_history(root, "BTCUSDT", start_ms=start, as_of_ms=as_of)
            coverage_path = next((root / "data_lake/market_events/binance_usdm/force_order_coverage").glob("date=*/coverage.jsonl"))
            lines = coverage_path.read_text(encoding="utf-8").splitlines()
            record = json.loads(lines[0])
            record["duration_ms"] = 999_999_999
            lines[0] = json.dumps(record)
            coverage_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            report = build_readiness_report(root, ["BTCUSDT"], as_of_ms=as_of)
            self.assertEqual("NOT_READY", report["overall_status"])
            self.assertIn("NOT_READY_CHAIN_INTEGRITY_COVERAGE", report["reason_codes"])

    def test_missing_price_bar_history_blocks_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            start = 0
            as_of = WARMUP_MS
            _write_coverage(root, "BTCUSDT", start, as_of)
            _write_oi(root, "BTCUSDT", start, as_of)
            # Only a short recent tail of price bars -- does not cover the warmup window.
            _write_klines(root, "BTCUSDT", "1h", as_of - 3_600_000 * 5, as_of, 3_600_000)
            _write_klines(root, "BTCUSDT", "4h", as_of - 14_400_000 * 5, as_of, 14_400_000)
            report = build_readiness_report(root, ["BTCUSDT"], as_of_ms=as_of)
            self.assertEqual("NOT_READY", report["overall_status"])
            self.assertIn("NOT_READY_PRICE_BAR_GAP_1H", report["reason_codes"])

    def test_in_window_gap_is_not_hidden_by_total_row_count(self) -> None:
        # Plenty of total rows exist (far more than required_bars), but one
        # bar inside the readiness window itself is missing. Counting rows
        # alone would pass this; anchored contiguity must not.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            start = 0
            as_of = WARMUP_MS
            _write_coverage(root, "BTCUSDT", start, as_of)
            _write_oi(root, "BTCUSDT", start, as_of)
            missing_open_time = as_of - 3_600_000 * 10  # well inside the window, not at either edge
            _write_klines_with_gap(
                root,
                "BTCUSDT",
                "1h",
                start - 3_600_000 * 200,
                as_of,
                3_600_000,
                skip_open_time=missing_open_time,
            )
            _write_klines(root, "BTCUSDT", "4h", start - 14_400_000 * 60, as_of, 14_400_000)
            report = build_readiness_report(root, ["BTCUSDT"], as_of_ms=as_of)
            self.assertEqual("NOT_READY", report["overall_status"])
            self.assertIn("NOT_READY_PRICE_BAR_GAP_1H", report["reason_codes"])
            price = report["symbols"]["BTCUSDT"]["price_bars"]["1h"]
            self.assertFalse(price["covers_window"])
            # The anchored contiguous tail must stop at the gap, not extend
            # all the way back to the (much older) first bar in the file.
            self.assertGreater(price["contiguous_tail_covers_from_open_time"], start)

    def test_deterministic_output_for_identical_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            start = 0
            as_of = WARMUP_MS
            _seed_full_history(root, "BTCUSDT", start_ms=start, as_of_ms=as_of)
            first = build_readiness_report(root, ["BTCUSDT"], as_of_ms=as_of)
            second = build_readiness_report(root, ["BTCUSDT"], as_of_ms=as_of)
            self.assertEqual(first["report_hash"], second["report_hash"])
            self.assertEqual(first, second)

    def test_no_symbol_data_yields_missing_source_reason(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            report = build_readiness_report(root, ["BTCUSDT"], as_of_ms=WARMUP_MS)
            self.assertEqual("NOT_READY", report["overall_status"])
            self.assertIn("NOT_READY_MISSING_SOURCE_DATA", report["reason_codes"])

    def test_report_has_no_strategy_or_order_fields(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            _seed_full_history(root, "BTCUSDT", start_ms=0, as_of_ms=WARMUP_MS)
            report = build_readiness_report(root, ["BTCUSDT"], as_of_ms=WARMUP_MS)
            forbidden = {"side", "action", "entry", "order_type", "quantity", "leverage", "signal"}
            self.assertFalse(forbidden.intersection(report))
            self.assertEqual("NONE", report["runtime_authority"])
            self.assertFalse(report["strategy_decision_authority"])
            self.assertFalse(report["execution_authority"])


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest

from research_lab.cpc_successor_v1.timing_evidence import FIVE_MINUTES_MS, build_timing_evidence


DECISION = 12 * FIVE_MINUTES_MS - 1


def bar(index: int, open_: float, high: float, low: float, close: float) -> dict:
    open_time = DECISION + 1 + index * FIVE_MINUTES_MS
    return {
        "open_time": open_time,
        "close_time": open_time + FIVE_MINUTES_MS - 1,
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
    }


class TimingEvidenceTest(unittest.TestCase):
    def test_missing_closed_bar_cannot_be_called_fresh(self):
        result = build_timing_evidence(symbol='BTCUSDT', side='long', decision_time=DECISION,
            as_of_ms=DECISION + FIVE_MINUTES_MS, signal_reference=100, risk_distance=2, closed_5m_bars=[])
        self.assertEqual(result['quality_codes'], ['first_post_decision_5m_missing'])

    def test_before_first_close_is_explicitly_fresh_not_proven(self):
        result = build_timing_evidence(
            symbol="BTCUSDT", side="long", decision_time=DECISION,
            as_of_ms=DECISION + FIVE_MINUTES_MS - 2,
            signal_reference=100, risk_distance=2, closed_5m_bars=[],
        )
        self.assertEqual("FRESH_NO_CLOSED_5M", result["status"])
        self.assertFalse(result["recovery_proven"])
        self.assertEqual("NONE", result["execution_authority"])

    def test_long_retracement_and_full_recovery(self):
        rows = [bar(0, 100, 100.5, 99, 99.4), bar(1, 99.4, 100.4, 99.2, 100.2)]
        result = build_timing_evidence(
            symbol="BTCUSDT", side="long", decision_time=DECISION,
            as_of_ms=rows[-1]["close_time"], signal_reference=100,
            risk_distance=2, closed_5m_bars=rows,
        )
        self.assertEqual("CLOSED_5M_EVIDENCE", result["status"])
        self.assertAlmostEqual(0.5, result["retracement_depth_r"])
        self.assertEqual(1.0, result["recovery_quality"])
        self.assertTrue(result["recovery_proven"])

    def test_short_is_symmetric(self):
        rows = [bar(0, 100, 101, 99.5, 100.6), bar(1, 100.6, 100.8, 99.4, 99.8)]
        result = build_timing_evidence(
            symbol="ETHUSDT", side="short", decision_time=DECISION,
            as_of_ms=rows[-1]["close_time"], signal_reference=100,
            risk_distance=2, closed_5m_bars=rows,
        )
        self.assertAlmostEqual(0.5, result["retracement_depth_r"])
        self.assertEqual(1.0, result["recovery_quality"])
        self.assertTrue(result["recovery_proven"])

    def test_future_bar_is_ignored_not_leaked(self):
        first = bar(0, 100, 100.5, 99, 99.5)
        future = bar(1, 99.5, 105, 99.4, 104)
        result = build_timing_evidence(
            symbol="BTCUSDT", side="long", decision_time=DECISION,
            as_of_ms=first["close_time"], signal_reference=100,
            risk_distance=2, closed_5m_bars=[first, future],
        )
        self.assertEqual(1, result["closed_5m_count"])
        self.assertFalse(result["recovery_proven"])

    def test_gap_and_duplicate_fail_closed(self):
        rows = [bar(0, 100, 101, 99, 100), bar(2, 100, 101, 99, 100)]
        gap = build_timing_evidence(
            symbol="BTCUSDT", side="long", decision_time=DECISION,
            as_of_ms=rows[-1]["close_time"], signal_reference=100,
            risk_distance=2, closed_5m_bars=rows,
        )
        self.assertEqual(["five_minute_history_not_contiguous"], gap["quality_codes"])
        duplicate = build_timing_evidence(
            symbol="BTCUSDT", side="long", decision_time=DECISION,
            as_of_ms=rows[0]["close_time"], signal_reference=100,
            risk_distance=2, closed_5m_bars=[rows[0], dict(rows[0])],
        )
        self.assertEqual(["duplicate_five_minute_close"], duplicate["quality_codes"])


if __name__ == "__main__":
    unittest.main()

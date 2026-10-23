from __future__ import annotations

import math
import unittest

from research_lab.cpc_successor_v1.causal_structure import (
    FOUR_HOUR_MS,
    HOUR_MS,
    build_causal_structure,
)


def bars(count: int = 1_600, *, drift: float = 0.0007) -> list[dict]:
    result = []
    price = 100.0
    for index in range(count):
        open_time = index * HOUR_MS
        seasonal = 0.0015 * math.sin(index / 9.0)
        open_price = price
        close = price * (1.0 + drift + seasonal)
        high = max(open_price, close) * 1.002
        low = min(open_price, close) * 0.998
        result.append({
            "open_time": open_time,
            "close_time": open_time + HOUR_MS - 1,
            "open": open_price,
            "high": high,
            "low": low,
            "close": close,
            "quote_volume": 25_000_000 + index * 1_000,
        })
        price = close
    return result


class CausalStructureTest(unittest.TestCase):
    def test_builds_only_from_closed_causal_bars(self):
        rows = bars()
        decision = rows[-1]["close_time"]
        result = build_causal_structure(
            symbol="BTCUSDT", side="long", decision_time=decision, closed_1h_bars=rows
        )
        self.assertIn(result["status"], {"EVIDENCE_READY", "EVIDENCE_PARTIAL"})
        self.assertTrue(result["closed_bar_only"])
        self.assertLessEqual(result["source_4h_close"], decision)
        self.assertEqual(0, (result["source_4h_close"] + 1) % FOUR_HOUR_MS)
        self.assertGreaterEqual(result["movement"]["pre_entry_extension_r"], 0)
        self.assertFalse(result.get("eligible_for_execution", False))
        self.assertEqual("NONE", result["execution_authority"])

    def test_future_bar_is_rejected(self):
        rows = bars()
        decision = rows[-2]["close_time"]
        result = build_causal_structure(
            symbol="BTCUSDT", side="long", decision_time=decision, closed_1h_bars=rows
        )
        self.assertEqual("UNAVAILABLE", result["status"])
        self.assertIn("future_bar_leakage", result["quality_codes"])

    def test_missing_decision_bar_is_rejected(self):
        rows = bars()
        decision = rows[-1]["close_time"] + HOUR_MS
        result = build_causal_structure(
            symbol="ETHUSDT", side="short", decision_time=decision, closed_1h_bars=rows
        )
        self.assertEqual("UNAVAILABLE", result["status"])
        self.assertIn("decision_bar_missing", result["quality_codes"])

    def test_gap_in_required_history_is_rejected(self):
        rows = bars(1_601)
        del rows[-100]
        result = build_causal_structure(
            symbol="SOLUSDT", side="long", decision_time=rows[-1]["close_time"], closed_1h_bars=rows
        )
        self.assertEqual("UNAVAILABLE", result["status"])
        self.assertIn("one_hour_history_not_contiguous", result["quality_codes"])

    def test_short_acceleration_is_sign_adjusted(self):
        rows = bars(drift=-0.0004)
        result = build_causal_structure(
            symbol="ETHUSDT", side="short", decision_time=rows[-1]["close_time"], closed_1h_bars=rows
        )
        self.assertIn(result["status"], {"EVIDENCE_READY", "EVIDENCE_PARTIAL"})
        self.assertTrue(math.isfinite(result["momentum"]["directional_acceleration"]))


if __name__ == "__main__":
    unittest.main()

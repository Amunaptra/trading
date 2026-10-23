from __future__ import annotations

import unittest

from research_lab.alpha_program_v1.feature_engine import build_causal_features
from research_lab.alpha_program_v1.tests.test_feature_engine import bars
from research_lab.alpha_program_v1.trend_v0 import EligibilityContext, evaluate_trend_v0


def context(**changes) -> EligibilityContext:
    base = {
        "liquidity_eligible": True,
        "symbol_flat": True,
        "cooldown_complete": True,
        "cost_gate_pass": True,
        "portfolio_gate_pass": True,
        "modeled_round_trip_cost_bps": 16.0,
        "stressed_round_trip_cost_bps": 24.0,
        "max_acceptable_execution_cost_bps": 20.0,
    }
    base.update(changes)
    return EligibilityContext(**base)


class TrendV0Test(unittest.TestCase):
    def setUp(self):
        self.one = build_causal_features(bars(800, 3_600_000, drift=0.003), "1h")
        self.four = build_causal_features(bars(220, 14_400_000, drift=0.006), "4h")

    def test_long_signal_contains_no_execution_mechanics(self):
        result = evaluate_trend_v0("BTCUSDT", self.one, self.four, context(), computed_at=9_999_999_999)
        self.assertTrue(result.eligible)
        payload = result.signal.to_dict()
        forbidden = {"order_type", "time_in_force", "limit_price", "client_order_id", "qty", "leverage", "margin"}
        self.assertFalse(forbidden.intersection(payload))
        self.assertEqual(payload["position_side"], "LONG")

    def test_liquidity_gate_is_fail_closed(self):
        result = evaluate_trend_v0(
            "BTCUSDT", self.one, self.four, context(liquidity_eligible=False), computed_at=9_999_999_999
        )
        self.assertFalse(result.eligible)
        self.assertIn("LIQUIDITY_INELIGIBLE", result.reason_codes)

    def test_snapshot_and_signal_are_deterministic(self):
        first = evaluate_trend_v0("BTCUSDT", self.one, self.four, context(), computed_at=9_999_999_999)
        second = evaluate_trend_v0("BTCUSDT", self.one, self.four, context(), computed_at=9_999_999_999)
        self.assertEqual(first.signal.signal_id, second.signal.signal_id)
        self.assertEqual(first.signal.feature_snapshot_hash, second.signal.feature_snapshot_hash)


if __name__ == "__main__":
    unittest.main()

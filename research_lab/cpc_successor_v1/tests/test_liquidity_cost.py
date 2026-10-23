from __future__ import annotations

import copy
import unittest

from research_lab.cpc_successor_v1.liquidity_cost import build_liquidity_cost_evidence


class LiquidityCostTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 1_800_000_000_000
        self.quote = {
            "symbol": "BTCUSDT", "market_environment": "binance_usdm_public",
            "best_bid": "99.9", "best_ask": "100.1", "observed_at_ms": self.now - 50,
            "source_ref": "quote:test",
        }
        self.depth = {
            "symbol": "BTCUSDT", "market_environment": "binance_usdm_public",
            "bids": [["99.9", "10"], ["99.8", "10"]],
            "asks": [["100.1", "10"], ["100.2", "10"]],
            "observed_at_ms": self.now - 40, "source_ref": "depth:test",
        }
        self.commission = {
            "symbol": "BTCUSDT", "execution_environment": "binance_futures_demo",
            "taker_rate": "0.0004", "observed_at_ms": self.now - 1_000,
            "source_ref": "commission:test",
        }

    def build(self, side: str = "long", **changes):
        values = dict(
            symbol="BTCUSDT", side=side, as_of_ms=self.now, signal_reference=100,
            risk_distance=2, gross_target_r=2, entry_notional_usdt=100,
            quote=self.quote, depth=self.depth, commission=self.commission,
            max_quote_age_ms=500, max_depth_age_ms=500, max_commission_age_ms=60_000,
        )
        values.update(changes)
        return build_liquidity_cost_evidence(**values)

    def test_long_cost_includes_book_and_two_fees_without_double_spread(self) -> None:
        row = self.build("long")
        self.assertNotEqual(row.get("status"), "UNAVAILABLE")
        self.assertAlmostEqual(row["bbo_spread_bps"], 20.0)
        self.assertAlmostEqual(row["roundtrip_book_cost_usdt"], 0.1998001998)
        self.assertAlmostEqual(row["roundtrip_fee_usdt"], 0.08)
        self.assertLess(row["cost_adjusted_target_r"], 2.0)
        self.assertFalse(row["eligible_for_execution"])

    def test_short_is_directionally_symmetric(self) -> None:
        long = self.build("long")
        short = self.build("short")
        self.assertAlmostEqual(long["estimated_cost_r"], short["estimated_cost_r"], places=3)

    def test_future_quote_fails_closed(self) -> None:
        quote = copy.deepcopy(self.quote)
        quote["observed_at_ms"] = self.now + 1
        row = self.build(quote=quote)
        self.assertEqual(row["status"], "UNAVAILABLE")
        self.assertEqual(row["quality_codes"], ["quote_observed_in_future"])

    def test_stale_depth_fails_closed(self) -> None:
        depth = copy.deepcopy(self.depth)
        depth["observed_at_ms"] = self.now - 501
        row = self.build(depth=depth)
        self.assertEqual(row["quality_codes"], ["depth_stale"])

    def test_insufficient_depth_fails_closed(self) -> None:
        row = self.build(entry_notional_usdt=5_000)
        self.assertEqual(row["quality_codes"], ["insufficient_visible_depth"])

    def test_bbo_depth_divergence_fails_closed(self) -> None:
        depth = copy.deepcopy(self.depth)
        depth["asks"][0][0] = "101"
        depth["asks"][1][0] = "102"
        row = self.build(depth=depth)
        self.assertEqual(row["quality_codes"], ["bbo_depth_divergence_exceeded"])


if __name__ == "__main__":
    unittest.main()

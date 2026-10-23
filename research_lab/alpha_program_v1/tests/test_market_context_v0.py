from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.feature_engine import build_causal_features
from research_lab.alpha_program_v1.market_context_v0 import classify_market_context


def row(**changes):
    values = {
        "close_time": 3_600_000,
        "core.valid": True,
        "indicator.adx.1h.14": 19.0,
        "context.direction_score.1h.dmi14": 0.0,
        "vol.percentile.1h.24.60d": 0.5,
        "shock.state": False,
    }
    values.update(changes)
    return pd.Series(values)


class MarketContextV0Test(unittest.TestCase):
    def test_exact_state_boundaries(self):
        ranging = classify_market_context("BTCUSDT", row(**{"indicator.adx.1h.14": 19.999}))
        transition = classify_market_context("BTCUSDT", row(**{"indicator.adx.1h.14": 20.0}))
        trending = classify_market_context("BTCUSDT", row(**{"indicator.adx.1h.14": 25.0}))
        self.assertEqual("RANGING", ranging.trendiness_state)
        self.assertEqual("TRANSITION", transition.trendiness_state)
        self.assertEqual("TRENDING", trending.trendiness_state)

    def test_direction_and_volatility_boundaries(self):
        up = classify_market_context("BTCUSDT", row(**{
            "context.direction_score.1h.dmi14": 0.20,
            "vol.percentile.1h.24.60d": 0.20,
        }))
        down = classify_market_context("BTCUSDT", row(**{
            "context.direction_score.1h.dmi14": -0.20,
            "vol.percentile.1h.24.60d": 0.80,
        }))
        self.assertEqual(("UP", "COMPRESSED"), (up.direction_state, up.volatility_state))
        self.assertEqual(("DOWN", "EXPANDED"), (down.direction_state, down.volatility_state))

    def test_shock_overrides_volatility_only(self):
        context = classify_market_context("BTCUSDT", row(**{"shock.state": True}))
        self.assertTrue(context.valid)
        self.assertEqual("RANGING", context.trendiness_state)
        self.assertEqual("SHOCK", context.volatility_state)

    def test_missing_feature_fails_closed(self):
        context = classify_market_context("BTCUSDT", row(**{"indicator.adx.1h.14": np.nan}))
        self.assertFalse(context.valid)
        self.assertEqual("UNAVAILABLE", context.trendiness_state)
        self.assertIn("ADX_UNAVAILABLE", context.quality_codes)

    def test_adx_dmi_measurements_exist_and_are_directional(self):
        count = 1_600
        close = 100.0 * np.exp(np.arange(count) * 0.001)
        open_time = np.arange(count, dtype="int64") * 3_600_000
        bars = pd.DataFrame({
            "open_time": open_time,
            "close_time": open_time + 3_600_000 - 1,
            "open": close * 0.999,
            "high": close * 1.002,
            "low": close * 0.998,
            "close": close,
            "quote_volume": np.full(count, 20_000_000.0),
        })
        features = build_causal_features(bars, "1h")
        last = features.iloc[-1]
        self.assertTrue(np.isfinite(last["indicator.adx.1h.14"]))
        self.assertGreater(float(last["context.direction_score.1h.dmi14"]), 0.20)

    def test_context_has_no_strategy_or_order_decision_fields(self):
        payload = classify_market_context("BTCUSDT", row()).to_dict()
        forbidden = {"side", "action", "entry", "order_type", "quantity", "leverage"}
        self.assertFalse(forbidden.intersection(payload))


if __name__ == "__main__":
    unittest.main()

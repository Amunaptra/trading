from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.feature_engine import align_completed_4h, build_causal_features


def bars(count: int, step_ms: int, drift: float = 0.001) -> pd.DataFrame:
    close = 100.0 * np.exp(np.arange(count) * drift)
    open_time = np.arange(count, dtype="int64") * step_ms
    return pd.DataFrame({
        "open_time": open_time,
        "close_time": open_time + step_ms - 1,
        "open": close * 0.999,
        "high": close * 1.002,
        "low": close * 0.998,
        "close": close,
        "volume": np.full(count, 1_000_000.0),
    })


class FeatureEngineTest(unittest.TestCase):
    def test_future_bar_perturbation_cannot_change_past_feature(self):
        source = bars(260, 3_600_000)
        original = build_causal_features(source, "1h")
        mutated = source.copy()
        mutated.loc[230:, "close"] *= 10.0
        mutated.loc[230:, "high"] *= 10.0
        mutated.loc[230:, "low"] *= 10.0
        changed = build_causal_features(mutated, "1h")
        pd.testing.assert_series_equal(
            original.loc[:229, "trend.score"], changed.loc[:229, "trend.score"], check_names=False
        )

    def test_warmup_is_fail_closed(self):
        frame = build_causal_features(bars(100, 3_600_000), "1h")
        self.assertFalse(bool(frame.iloc[-1]["core.valid"]))
        self.assertTrue(pd.isna(frame.iloc[-1]["trend.score"]))

    def test_structure_reference_excludes_current_bar(self):
        source = bars(260, 3_600_000)
        frame = build_causal_features(source, "1h")
        index = 200
        expected = source.iloc[index - 168 : index]["high"].max()
        self.assertAlmostEqual(float(expected), float(frame.iloc[index]["structure.resistance.168"]))

    def test_extended_feature_contract_is_emitted(self):
        source = bars(1_500, 3_600_000)
        source["quote_volume"] = 20_000_000.0
        frame = build_causal_features(source, "1h")
        required = {
            "vol.rv.24",
            "vol.rv.168",
            "vol.term_ratio.24_168",
            "vol.percentile.24.60d",
            "trend.efficiency.24",
            "trend.efficiency.72",
            "trend.persistence.24",
            "trend.age.72",
            "trend.ema.48",
            "trend.distance_ema_atr.48",
            "mom.slope.6",
            "mom.accel.6",
            "indicator.rsi.14",
            "volume.rvol.20",
            "structure.support.168",
            "structure.resistance.168",
            "liquidity.amihud.168",
            "mom.norm.1h.24",
            "vol.atr.1h.14",
            "trend.distance_ema_atr.1h.48",
            "volume.rvol.1h.20",
            "structure.support.1h.168",
        }
        self.assertFalse(required.difference(frame.columns))

    def test_rvol_uses_only_previous_reference_bars(self):
        source = bars(100, 3_600_000)
        source["quote_volume"] = 100.0
        source.loc[25, "quote_volume"] = 1_000.0
        frame = build_causal_features(source, "1h")
        self.assertAlmostEqual(10.0, float(frame.iloc[25]["volume.rvol.20"]))

    def test_4h_alignment_never_uses_future_close(self):
        one = build_causal_features(bars(260, 3_600_000), "1h")
        four = build_causal_features(bars(80, 14_400_000), "4h")
        aligned = align_completed_4h(one, four)
        known = aligned.dropna(subset=["source_4h_close"])
        self.assertTrue(bool((known["source_4h_close"] <= known["close_time"]).all()))


if __name__ == "__main__":
    unittest.main()

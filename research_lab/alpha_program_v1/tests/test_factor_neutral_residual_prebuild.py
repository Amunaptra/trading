from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.factor_neutral_residual_prebuild import (
    build_causal_residual_frame,
    replay_pair,
    summarize,
)


def bars(hours: int, *, beta: float, residual: np.ndarray | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    time = pd.date_range("2025-02-01", periods=hours, freq="1h", tz="UTC")
    btc_ret = 0.0002 * np.sin(np.arange(hours) / 13.0)
    eps = np.zeros(hours) if residual is None else residual
    alt_ret = beta * btc_ret + eps
    btc_close = 100.0 * np.exp(np.cumsum(btc_ret))
    alt_close = 50.0 * np.exp(np.cumsum(alt_ret))
    open_time = np.array([int(item.timestamp() * 1000) for item in time], dtype="int64")
    common = {"open_time": open_time, "close_time": open_time + 3_600_000 - 1}
    btc = pd.DataFrame({**common, "open": np.r_[100.0, btc_close[:-1]], "close": btc_close})
    alt = pd.DataFrame({**common, "open": np.r_[50.0, alt_close[:-1]], "close": alt_close})
    return alt, btc


def empty_funding() -> pd.DataFrame:
    return pd.DataFrame(columns=["timestamp", "funding_rate"])


class FactorNeutralResidualPrebuildTest(unittest.TestCase):
    def test_future_perturbation_does_not_change_prior_features(self):
        eps = 0.0001 * np.sin(np.arange(260) / 7.0)
        alt, btc = bars(260, beta=1.4, residual=eps)
        baseline = build_causal_residual_frame(alt, btc, lookback_hours=48)
        changed = alt.copy()
        changed.loc[220:, "close"] *= 1.25
        perturbed = build_causal_residual_frame(changed, btc, lookback_hours=48)
        pd.testing.assert_series_equal(baseline.loc[:219, "beta"], perturbed.loc[:219, "beta"])
        pd.testing.assert_series_equal(baseline.loc[:219, "z"], perturbed.loc[:219, "z"])

    def test_pair_cost_scales_with_frozen_beta_and_no_overlap(self):
        hours = 360
        eps = np.zeros(hours)
        eps[150:156] = -0.02
        eps[156:170] = 0.004
        alt, btc = bars(hours, beta=1.5, residual=eps)
        frame = build_causal_residual_frame(alt, btc, lookback_hours=48)
        episodes = replay_pair("ALTUSDT", frame, empty_funding(), empty_funding())
        self.assertTrue(episodes)
        for episode in episodes:
            self.assertAlmostEqual(episode["base_cost_bps"], 26.0 * (1.0 + abs(episode["beta"])))
        ordered = sorted(episodes, key=lambda item: item["entry_time"])
        self.assertTrue(all(a["exit_time"] <= b["entry_time"] for a, b in zip(ordered, ordered[1:])))

    def test_summary_fails_closed_on_no_events(self):
        self.assertEqual(summarize([]), {"episode_count": 0, "pass_development": False})

    def test_two_leg_funding_is_signed_and_does_not_break_replay(self):
        hours = 360
        eps = np.zeros(hours)
        eps[150:156] = -0.02
        eps[156:170] = 0.004
        alt, btc = bars(hours, beta=1.5, residual=eps)
        frame = build_causal_residual_frame(alt, btc, lookback_hours=48)
        event_time = int(frame.iloc[160]["close_time"])
        funding = pd.DataFrame({"timestamp": [event_time], "funding_rate": [0.0001]})
        episodes = replay_pair("ALTUSDT", frame, funding, funding)
        self.assertTrue(episodes)
        self.assertTrue(all(np.isfinite(item["funding_bps"]) for item in episodes))


if __name__ == "__main__":
    unittest.main()

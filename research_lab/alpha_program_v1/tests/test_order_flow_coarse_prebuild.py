from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.order_flow_coarse_prebuild import (
    build_flow_frame,
    replay_symbol,
    summarize,
)


def flow_bars(count: int) -> pd.DataFrame:
    start = pd.Timestamp("2025-02-01T00:00:00Z")
    open_time = np.array([int((start + pd.Timedelta(minutes=15 * i)).timestamp() * 1000) for i in range(count)])
    ofi = 0.6 * np.sin(np.arange(count) / 11.0)
    quote = np.full(count, 1000.0)
    taker = quote * (ofi + 1.0) / 2.0
    price = 100.0 * np.exp(np.cumsum(0.0002 * np.roll(ofi, 1)))
    return pd.DataFrame({
        "open_time": open_time,
        "close_time": open_time + 899_999,
        "open": np.r_[100.0, price[:-1]],
        "close": price,
        "quote_volume": quote,
        "taker_buy_quote_volume": taker,
    })


def empty_funding() -> pd.DataFrame:
    return pd.DataFrame(columns=["timestamp", "funding_rate"])


class OrderFlowCoarsePrebuildTest(unittest.TestCase):
    def test_future_flow_change_does_not_change_prior_quantiles(self):
        source = flow_bars(700)
        baseline = build_flow_frame(source, lookback_buckets=96)
        changed = source.copy()
        changed.loc[600:, "taker_buy_quote_volume"] = changed.loc[600:, "quote_volume"]
        perturbed = build_flow_frame(changed, lookback_buckets=96)
        pd.testing.assert_series_equal(baseline.loc[:599, "ofi_q10"], perturbed.loc[:599, "ofi_q10"])
        pd.testing.assert_series_equal(baseline.loc[:599, "ofi_q90"], perturbed.loc[:599, "ofi_q90"])

    def test_episode_entry_is_next_bucket_and_holds_exactly_one_hour(self):
        frame = build_flow_frame(flow_bars(700), lookback_buckets=96)
        episodes = replay_symbol("TESTUSDT", frame, empty_funding())
        self.assertTrue(episodes)
        self.assertTrue(all(item["exit_time"] - item["entry_time"] == 4 * 900_000 for item in episodes))
        ordered = sorted(episodes, key=lambda item: item["entry_time"])
        self.assertTrue(all(a["exit_time"] <= b["entry_time"] for a, b in zip(ordered, ordered[1:])))

    def test_summary_fails_closed_without_events(self):
        self.assertEqual(summarize([]), {"episode_count": 0, "pass_coarse_prebuild": False})


if __name__ == "__main__":
    unittest.main()

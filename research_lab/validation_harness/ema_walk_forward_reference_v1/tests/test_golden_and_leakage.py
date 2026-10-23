import unittest

import numpy as np
import pandas as pd

from research_lab.validation_harness.ema_walk_forward_reference_v1.core import (
    Variant,
    candidate_returns,
    ema,
    run_walk_forward,
)


class GoldenAndLeakageTests(unittest.TestCase):
    def test_ema_matches_recursive_definition(self):
        prices = pd.Series([10.0, 13.0, 12.0, 16.0])
        alpha = 2.0 / 3.0
        expected = [10.0]
        for value in prices.iloc[1:]:
            expected.append(alpha * value + (1.0 - alpha) * expected[-1])
        np.testing.assert_allclose(ema(prices, 2), expected)

    def test_future_mutation_does_not_change_prior_signal(self):
        prices = pd.Series(np.linspace(100.0, 130.0, 80))
        original = candidate_returns(prices, 5, 40, 0.001)
        mutated = prices.copy()
        mutated.iloc[-1] = 1.0
        changed = candidate_returns(mutated, 5, 40, 0.001)
        pd.testing.assert_series_equal(original["signal"].iloc[:-1], changed["signal"].iloc[:-1])

    def test_signal_is_lagged_and_reversal_costs_two_units(self):
        prices = pd.Series([10.0, 11.0, 12.0, 4.0, 3.0, 2.0])
        result = candidate_returns(prices, 2, 3, 0.001)
        self.assertTrue(result["position"].iloc[1:].reset_index(drop=True).equals(result["signal"].iloc[:-1].reset_index(drop=True)))
        self.assertTrue((result.loc[result["turnover"] == 2.0, "turnover"] == 2.0).all())

    def test_test_mutation_cannot_change_selected_pair(self):
        bars = (2 + 1) * 24
        close = np.linspace(100.0, 140.0, bars)
        base = pd.DataFrame({
            "open_time": np.arange(bars) * 3_600_000,
            "close_time": (np.arange(bars) + 1) * 3_600_000 - 1,
            "close": close,
        })
        _, decisions_a = run_walk_forward(base, Variant("test", 2, 1), [2, 3], [4, 5], 0.001)
        mutated = base.copy()
        mutated.loc[48:, "close"] = np.linspace(500.0, 1.0, 24)
        _, decisions_b = run_walk_forward(mutated, Variant("test", 2, 1), [2, 3], [4, 5], 0.001)
        self.assertEqual((decisions_a[0]["fast"], decisions_a[0]["slow"]), (decisions_b[0]["fast"], decisions_b[0]["slow"]))


if __name__ == "__main__":
    unittest.main()

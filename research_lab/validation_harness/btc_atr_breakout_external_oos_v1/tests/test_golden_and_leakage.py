from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from research_lab.validation_harness.btc_atr_breakout_external_oos_v1.core import (
    CONSERVATIVE_COST,
    SOURCE_COST,
    _apply_cost,
    atr,
    build_decisions,
    rma,
)
from research_lab.validation_harness.btc_atr_breakout_external_oos_v1.public_data import _archive_plan


class BTCATRExternalOOSTest(unittest.TestCase):
    def test_rma_matches_frozen_pandas_ta_definition(self) -> None:
        series = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
        expected = series.ewm(alpha=1 / 3, min_periods=3, adjust=True).mean()
        pd.testing.assert_series_equal(rma(series, 3), expected)

    def test_atr_uses_previous_close(self) -> None:
        frame = pd.DataFrame({"high": [10.0, 14.0], "low": [8.0, 11.0], "close": [9.0, 12.0]})
        result = atr(frame, 1)
        self.assertEqual(float(result.iloc[1]), 5.0)

    def test_conservative_cost_is_strictly_worse(self) -> None:
        source = _apply_cost(100.0, 102.0, SOURCE_COST)
        conservative = _apply_cost(100.0, 102.0, CONSERVATIVE_COST)
        self.assertLess(conservative, source)

    def test_future_bar_mutation_cannot_change_prior_decision(self) -> None:
        periods = 60 * 24 * 4
        open_time = np.arange(periods, dtype=np.int64) * 900_000
        close = 100.0 + np.linspace(0.0, 30.0, periods)
        frame = pd.DataFrame({
            "open_time": open_time,
            "close_time": open_time + 899_999,
            "open": close - 0.05,
            "high": close + 0.2,
            "low": close - 0.2,
            "close": close,
            "volume": 1000.0,
        })
        baseline = build_decisions(frame)
        cutoff = periods - 50
        mutated = frame.copy()
        mutated.loc[cutoff:, ["open", "high", "low", "close"]] *= 5.0
        changed = build_decisions(mutated)
        cols = ["atr", "hour_anchor", "bull", "trigger"]
        pd.testing.assert_frame_equal(baseline.loc[: cutoff - 1, cols], changed.loc[: cutoff - 1, cols])

    def test_exact_hour_decision_uses_prior_hour_anchor(self) -> None:
        periods = 60 * 24 * 4
        open_time = np.arange(periods, dtype=np.int64) * 900_000
        close = 100.0 + np.arange(periods, dtype=float) / 100.0
        frame = pd.DataFrame({
            "open_time": open_time,
            "close_time": open_time + 899_999,
            "open": close,
            "high": close + 0.1,
            "low": close - 0.1,
            "close": close,
            "volume": 1000.0,
        })
        decisions = build_decisions(frame)
        exact_hour_row = decisions.iloc[240]
        self.assertEqual(exact_hour_row["decision_ts"].minute, 15)
        expected_end_ms = int(exact_hour_row["decision_ts"].floor("1h").timestamp() * 1000)
        expected_close = frame.loc[frame["close_time"] + 1 == expected_end_ms, "close"].iloc[0]
        self.assertEqual(float(exact_hour_row["hour_anchor"]), float(expected_close))

    def test_public_archive_plan_uses_only_full_months(self) -> None:
        from datetime import date

        plan = _archive_plan("15m", date(2024, 8, 23), date(2024, 10, 2))
        self.assertIn("monthly/klines/BTCUSDT/15m/BTCUSDT-15m-2024-09.zip", plan)
        self.assertIn("daily/klines/BTCUSDT/15m/BTCUSDT-15m-2024-08-23.zip", plan)
        self.assertIn("daily/klines/BTCUSDT/15m/BTCUSDT-15m-2024-10-01.zip", plan)


if __name__ == "__main__":
    unittest.main()

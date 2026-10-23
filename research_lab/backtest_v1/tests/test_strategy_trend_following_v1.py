"""SMA(fast/slow) crossover candidate flags. Only the crossing bar itself
flags - not every bar where fast is already above/below slow."""
import unittest

import pandas as pd

from research_lab.backtest_v1.strategy_trend_following_v1 import signals


class CrossoverTests(unittest.TestCase):
    def test_long_cross_flags_only_the_crossing_bar(self):
        # closes: 10,10,10,10,20,20,20 ; fast=SMA(2), slow=SMA(3)
        # fast: nan,10,10,10,15,20,20   slow: nan,nan,10,10,13.33,16.67,20
        # idx4: fast15>slow13.33, prev(idx3) fast10<=slow10 -> CROSS
        # idx5: fast20>slow16.67, prev(idx4) fast15>slow13.33 -> NOT a new cross
        close = pd.Series([10, 10, 10, 10, 20, 20, 20], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close))
        result = signals(df, fast_period=2, slow_period=3, atr_period=2)
        self.assertTrue(bool(result['long_cross'].iloc[4]))
        self.assertFalse(bool(result['long_cross'].iloc[5]))
        self.assertFalse(result['short_cross'].any())

    def test_short_cross_flags_only_the_crossing_bar(self):
        close = pd.Series([20, 20, 20, 20, 10, 10, 10], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close))
        result = signals(df, fast_period=2, slow_period=3, atr_period=2)
        self.assertTrue(bool(result['short_cross'].iloc[4]))
        self.assertFalse(bool(result['short_cross'].iloc[5]))
        self.assertFalse(result['long_cross'].any())

    def test_nan_warmup_rows_never_flag(self):
        close = pd.Series([10, 11, 12], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close))
        result = signals(df, fast_period=2, slow_period=3, atr_period=2)
        self.assertFalse(result['long_cross'].any())
        self.assertFalse(result['short_cross'].any())

    def test_original_dataframe_is_not_mutated(self):
        close = pd.Series([10, 10, 10, 10, 20], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close))
        before = df.copy()
        signals(df, fast_period=2, slow_period=3, atr_period=2)
        pd.testing.assert_frame_equal(df, before)

    def test_adds_atr_column(self):
        close = pd.Series([10, 11, 12, 13], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close + 1, low=close - 1, close=close))
        result = signals(df, fast_period=2, slow_period=3, atr_period=2)
        self.assertIn('atr', result.columns)


if __name__ == '__main__':
    unittest.main()

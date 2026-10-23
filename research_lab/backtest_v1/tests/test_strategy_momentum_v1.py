"""EMA(20) cross + volume confirmation. Both must occur on the same closed
bar: a cross without above-average volume (and vice versa) never flags."""
import unittest

import pandas as pd

from research_lab.backtest_v1.strategy_momentum_v1 import signals


class CrossAndVolumeTests(unittest.TestCase):
    def test_long_signal_requires_cross_up_and_high_volume_same_bar(self):
        # closes rise steadily -> close crosses above its own EMA at some
        # early bar. Give that bar a volume spike (> 1.5x the rolling avg).
        close = pd.Series([10, 10, 10, 10, 20, 20, 20], dtype=float)
        volume = pd.Series([100, 100, 100, 100, 500, 100, 100], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close, volume=volume))
        result = signals(df, ema_period=3, volume_period=3, volume_multiplier=1.5, atr_period=2)
        self.assertTrue(bool(result['long_signal'].iloc[4]))

    def test_cross_without_volume_confirmation_does_not_flag(self):
        close = pd.Series([10, 10, 10, 10, 20, 20, 20], dtype=float)
        volume = pd.Series([100] * 7, dtype=float)  # flat volume, never 1.5x avg
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close, volume=volume))
        result = signals(df, ema_period=3, volume_period=3, volume_multiplier=1.5, atr_period=2)
        self.assertFalse(result['long_signal'].any())

    def test_high_volume_without_cross_does_not_flag(self):
        close = pd.Series([10.0] * 7, dtype=float)  # flat price, never crosses
        volume = pd.Series([100, 100, 100, 100, 500, 100, 100], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close, volume=volume))
        result = signals(df, ema_period=3, volume_period=3, volume_multiplier=1.5, atr_period=2)
        self.assertFalse(result['long_signal'].any())

    def test_short_signal_requires_cross_down_and_high_volume(self):
        close = pd.Series([20, 20, 20, 20, 10, 10, 10], dtype=float)
        volume = pd.Series([100, 100, 100, 100, 500, 100, 100], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close, volume=volume))
        result = signals(df, ema_period=3, volume_period=3, volume_multiplier=1.5, atr_period=2)
        self.assertTrue(bool(result['short_signal'].iloc[4]))

    def test_original_dataframe_is_not_mutated(self):
        close = pd.Series([10, 11, 12], dtype=float)
        volume = pd.Series([100, 100, 100], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close, volume=volume))
        before = df.copy()
        signals(df, ema_period=2, volume_period=2, volume_multiplier=1.5, atr_period=2)
        pd.testing.assert_frame_equal(df, before)


if __name__ == '__main__':
    unittest.main()

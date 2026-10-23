"""RSI, Bollinger Bands, and ATR - hand-verified against small series."""
import unittest

import pandas as pd

from research_lab.backtest_v1.indicators import rsi, bollinger_bands, atr, ema


class RsiTests(unittest.TestCase):
    def test_hand_computed_period_3(self):
        # closes: 10,12,11,13,14 -> deltas: nan,2,-1,2,1
        # gains: nan,2,0,2,1  losses: nan,0,1,0,0
        # rolling(3).mean() gains at idx3=(2,0,2)/3=1.333, idx4=(0,2,1)/3=1.0
        # rolling(3).mean() losses at idx3=(0,1,0)/3=0.333, idx4=(1,0,0)/3=0.333
        # rs idx3=4.0 -> rsi=100-100/5=80 ; rs idx4=3.0 -> rsi=100-100/4=75
        close = pd.Series([10, 12, 11, 13, 14], dtype=float)
        result = rsi(close, period=3)
        self.assertTrue(pd.isna(result.iloc[0]))
        self.assertTrue(pd.isna(result.iloc[1]))
        self.assertTrue(pd.isna(result.iloc[2]))
        self.assertAlmostEqual(result.iloc[3], 80.0, places=6)
        self.assertAlmostEqual(result.iloc[4], 75.0, places=6)

    def test_all_gains_is_100(self):
        close = pd.Series([1, 2, 3, 4, 5], dtype=float)
        result = rsi(close, period=3)
        self.assertAlmostEqual(result.iloc[-1], 100.0, places=6)

    def test_all_losses_is_0(self):
        close = pd.Series([5, 4, 3, 2, 1], dtype=float)
        result = rsi(close, period=3)
        self.assertAlmostEqual(result.iloc[-1], 0.0, places=6)


class BollingerBandsTests(unittest.TestCase):
    def test_hand_computed_period_3_std_2(self):
        # closes 1,2,3,4,5; period=3; pandas rolling std default ddof=1
        # idx2 window[1,2,3]: mean=2, std=1 -> upper=4, lower=0
        # idx3 window[2,3,4]: mean=3, std=1 -> upper=5, lower=1
        # idx4 window[3,4,5]: mean=4, std=1 -> upper=6, lower=2
        close = pd.Series([1, 2, 3, 4, 5], dtype=float)
        upper, middle, lower = bollinger_bands(close, period=3, std=2)
        self.assertAlmostEqual(middle.iloc[2], 2.0)
        self.assertAlmostEqual(upper.iloc[2], 4.0)
        self.assertAlmostEqual(lower.iloc[2], 0.0)
        self.assertAlmostEqual(middle.iloc[3], 3.0)
        self.assertAlmostEqual(upper.iloc[3], 5.0)
        self.assertAlmostEqual(lower.iloc[3], 1.0)
        self.assertAlmostEqual(middle.iloc[4], 4.0)
        self.assertAlmostEqual(upper.iloc[4], 6.0)
        self.assertAlmostEqual(lower.iloc[4], 2.0)

    def test_first_period_minus_one_bars_are_nan(self):
        close = pd.Series([1, 2, 3, 4, 5], dtype=float)
        upper, middle, lower = bollinger_bands(close, period=3, std=2)
        self.assertTrue(pd.isna(middle.iloc[0]))
        self.assertTrue(pd.isna(middle.iloc[1]))


class AtrTests(unittest.TestCase):
    def test_hand_computed_period_3(self):
        # bar0 (10,9,9.5): no prev_close -> TR=high-low=1
        # bar1 (11,10,10.5): prev_close=9.5 -> TR=max(1, |11-9.5|=1.5, |10-9.5|=0.5)=1.5
        # bar2 (10,8,9): prev_close=10.5 -> TR=max(2, |10-10.5|=0.5, |8-10.5|=2.5)=2.5
        # bar3 (12,11,11.5): prev_close=9 -> TR=max(1, |12-9|=3, |11-9|=2)=3
        # ATR(3) idx2=(1+1.5+2.5)/3=1.666667; idx3=(1.5+2.5+3)/3=2.333333
        high = pd.Series([10, 11, 10, 12], dtype=float)
        low = pd.Series([9, 10, 8, 11], dtype=float)
        close = pd.Series([9.5, 10.5, 9, 11.5], dtype=float)
        result = atr(high, low, close, period=3)
        self.assertTrue(pd.isna(result.iloc[0]))
        self.assertTrue(pd.isna(result.iloc[1]))
        self.assertAlmostEqual(result.iloc[2], 5 / 3, places=6)
        self.assertAlmostEqual(result.iloc[3], 7 / 3, places=6)


class EmaTests(unittest.TestCase):
    def test_hand_computed_period_3(self):
        # alpha=2/(3+1)=0.5. EMA0=10 (seed); EMA1=0.5*12+0.5*10=11;
        # EMA2=0.5*14+0.5*11=12.5; EMA3=0.5*16+0.5*12.5=14.25
        close = pd.Series([10, 12, 14, 16], dtype=float)
        result = ema(close, period=3)
        self.assertAlmostEqual(result.iloc[0], 10.0, places=6)
        self.assertAlmostEqual(result.iloc[1], 11.0, places=6)
        self.assertAlmostEqual(result.iloc[2], 12.5, places=6)
        self.assertAlmostEqual(result.iloc[3], 14.25, places=6)


if __name__ == '__main__':
    unittest.main()

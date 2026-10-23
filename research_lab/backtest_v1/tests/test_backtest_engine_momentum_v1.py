"""Bar-by-bar momentum simulator: fixed R-multiple target/stop, both set
at entry from the signal bar's ATR (1R stop, 2R target), plus a bar-count
timeout safety net. Tactical/fast exit, unlike trend-following's
ride-until-reversed philosophy."""
from decimal import Decimal
import unittest

import pandas as pd

from research_lab.backtest_v1.backtest_engine_momentum_v1 import run


def frame(rows):
    return pd.DataFrame(rows, columns=['open', 'high', 'low', 'close', 'atr', 'long_signal', 'short_signal'])


class TargetHitTests(unittest.TestCase):
    def test_long_target_is_entry_plus_2x_signal_atr(self):
        # Signal bar atr=1.0 -> stop=entry-1=99, target=entry+2=102.
        # bar3 high=103 >= target(102) -> target exit.
        df = frame([
            [10, 10, 10, 10, None, False, False],
            [10, 10, 10, 10, 1.0, True, False],
            [100, 101, 99.5, 100.5, None, False, False],
            [101, 103, 100, 102.5, None, False, False],
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_atr_multiplier=Decimal('1'), target_atr_multiplier=Decimal('2'), timeout_bars=24)
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade['side'], 'long')
        self.assertEqual(trade['entry_price'], Decimal('100'))
        self.assertEqual(trade['exit_reason'], 'target')
        self.assertEqual(trade['exit_index'], 3)
        self.assertEqual(trade['exit_price'], Decimal('102'))


class StopHitTests(unittest.TestCase):
    def test_long_stop_is_entry_minus_1x_signal_atr(self):
        df = frame([
            [10, 10, 10, 10, None, False, False],
            [10, 10, 10, 10, 1.0, True, False],
            [100, 101, 99.5, 100.5, None, False, False],
            [99, 99.5, 98, 98.5, None, False, False],  # low=98 <= stop(99) -> stop
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_atr_multiplier=Decimal('1'), target_atr_multiplier=Decimal('2'), timeout_bars=24)
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade['exit_reason'], 'stop')
        self.assertEqual(trade['exit_price'], Decimal('99'))


class ShortSideTests(unittest.TestCase):
    def test_short_target_below_entry_stop_above_entry(self):
        df = frame([
            [10, 10, 10, 10, None, False, False],
            [10, 10, 10, 10, 1.0, False, True],
            [100, 100.5, 99, 99.5, None, False, False],
            [99, 99.5, 97, 97.5, None, False, False],  # low=97 <= target(98) -> target
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_atr_multiplier=Decimal('1'), target_atr_multiplier=Decimal('2'), timeout_bars=24)
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade['side'], 'short')
        self.assertEqual(trade['exit_reason'], 'target')
        self.assertEqual(trade['exit_price'], Decimal('98'))


class TimeoutTests(unittest.TestCase):
    def test_closes_at_market_after_timeout_with_neither_target_nor_stop(self):
        rows = [[10, 10, 10, 10, None, False, False],
                [10, 10, 10, 10, 1.0, True, False]]
        for _ in range(5):
            rows.append([100, 100.5, 99.6, 100.1, None, False, False])
        df = frame(rows)
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_atr_multiplier=Decimal('1'), target_atr_multiplier=Decimal('2'), timeout_bars=3)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]['exit_reason'], 'timeout')
        self.assertEqual(trades[0]['exit_index'], 2 + 3)


class CostApplicationTests(unittest.TestCase):
    def test_net_pnl_pct_subtracts_commission_and_slippage(self):
        df = frame([
            [10, 10, 10, 10, None, False, False],
            [10, 10, 10, 10, 1.0, True, False],
            [100, 101, 99.5, 100.5, None, False, False],
            [101, 103, 100, 102.5, None, False, False],
        ])
        trades = run(df, commission_rate=Decimal('0.0004'), slippage_bp=Decimal('6'),
                     stop_atr_multiplier=Decimal('1'), target_atr_multiplier=Decimal('2'), timeout_bars=24)
        trade = trades[0]
        gross = (trade['exit_price'] - trade['entry_price']) / trade['entry_price']
        cost = Decimal('0.0004') * 2 + Decimal('6') / Decimal('10000')
        self.assertEqual(trade['net_pnl_pct'], gross - cost)


if __name__ == '__main__':
    unittest.main()

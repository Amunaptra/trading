"""Bar-by-bar trend-following simulator: exit on reverse-cross (next bar's
open, same one-bar-latency convention as entry) OR a static ATR-based
stop, whichever comes first. No fixed target, no timeout."""
from decimal import Decimal
import unittest

import pandas as pd

from research_lab.backtest_v1.backtest_engine_trend_v1 import run


def frame(rows):
    return pd.DataFrame(rows, columns=['open', 'high', 'low', 'atr', 'long_cross', 'short_cross'])


class ReverseCrossExitTests(unittest.TestCase):
    def test_exit_at_next_bars_open_after_reverse_cross(self):
        # bar1: long_cross signal, atr=1.0 -> entry at bar2 open=100, stop=98.
        # bar4: short_cross (reverse) -> exit at bar5's open=105.
        df = frame([
            [10, 10, 10, None, False, False],
            [10, 10, 10, 1.0, True, False],
            [100, 101, 99, None, False, False],   # entry bar
            [101, 102, 100, None, False, False],
            [102, 103, 99, None, False, True],    # reverse signal bar
            [105, 106, 104, None, False, False],  # exit bar (next after reverse)
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'), atr_stop_multiplier=Decimal('2'))
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade['side'], 'long')
        self.assertEqual(trade['entry_index'], 2)
        self.assertEqual(trade['entry_price'], Decimal('100'))
        self.assertEqual(trade['exit_reason'], 'reverse_cross')
        self.assertEqual(trade['exit_index'], 5)
        self.assertEqual(trade['exit_price'], Decimal('105'))


class StopExitTests(unittest.TestCase):
    def test_stop_is_entry_minus_atr_multiplier_times_signal_bar_atr(self):
        # Signal bar atr=1.0, atr_stop_multiplier=2 -> stop = 100 - 2 = 98.
        # bar3 low=97 <= 98 -> stop exit.
        df = frame([
            [10, 10, 10, None, False, False],
            [10, 10, 10, 1.0, True, False],
            [100, 101, 99, None, False, False],
            [99, 99.5, 97, None, False, False],
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'), atr_stop_multiplier=Decimal('2'))
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade['exit_reason'], 'stop')
        self.assertEqual(trade['exit_index'], 3)
        self.assertEqual(trade['exit_price'], Decimal('98'))


class ShortSideTests(unittest.TestCase):
    def test_short_entry_and_stop_above_entry(self):
        df = frame([
            [10, 10, 10, None, False, False],
            [10, 10, 10, 1.0, False, True],
            [100, 101, 99, None, False, False],
            [101, 103, 100, None, False, False],  # high=103 >= stop(102) -> stop exit
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'), atr_stop_multiplier=Decimal('2'))
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade['side'], 'short')
        self.assertEqual(trade['exit_reason'], 'stop')
        self.assertEqual(trade['exit_price'], Decimal('102'))


class UnresolvedAtEndOfDataTests(unittest.TestCase):
    def test_position_never_resolved_by_end_of_data_is_dropped_not_fabricated(self):
        df = frame([
            [10, 10, 10, None, False, False],
            [10, 10, 10, 1.0, True, False],
            [100, 101, 99, None, False, False],
            [101, 102, 100, None, False, False],
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'), atr_stop_multiplier=Decimal('2'))
        self.assertEqual(len(trades), 0)


class EntrySideFilterTests(unittest.TestCase):
    def test_entry_side_long_skips_short_entries_but_keeps_reverse_exit_live(self):
        # bar1: short_cross signal -> must be skipped entirely (entry_side='long').
        # bar2: long_cross signal, atr=1.0 -> entry at bar3 open=100, stop=98.
        # bar5: short_cross (reverse) -> must still fire as an EXIT for the
        # open long, even though short entries are disabled.
        df = frame([
            [10, 10, 10, 1.0, False, True],   # short signal - must not open a trade
            [10, 10, 10, None, False, False],
            [10, 10, 10, 1.0, True, False],   # long signal
            [100, 101, 99, None, False, False],   # entry bar
            [101, 102, 100, None, False, False],
            [102, 103, 99, None, False, True],    # reverse signal bar
            [105, 106, 104, None, False, False],  # exit bar (next after reverse)
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     atr_stop_multiplier=Decimal('2'), entry_side='long')
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade['side'], 'long')
        self.assertEqual(trade['exit_reason'], 'reverse_cross')
        self.assertEqual(trade['exit_price'], Decimal('105'))

    def test_entry_side_short_skips_long_entries(self):
        df = frame([
            [10, 10, 10, 1.0, True, False],   # long signal - must not open a trade
            [10, 10, 10, None, False, False],
            [10, 10, 10, 1.0, False, True],   # short signal
            [100, 101, 99, None, False, False],
            [101, 103, 100, None, False, False],  # high=103 >= stop(102) -> stop exit
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     atr_stop_multiplier=Decimal('2'), entry_side='short')
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]['side'], 'short')

    def test_entry_side_both_is_unrestricted_default(self):
        df = frame([
            [10, 10, 10, None, False, False],
            [10, 10, 10, 1.0, True, False],
            [100, 101, 99, None, False, False],
            [99, 99.5, 97, None, False, False],
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'), atr_stop_multiplier=Decimal('2'))
        self.assertEqual(len(trades), 1)


class CostApplicationTests(unittest.TestCase):
    def test_net_pnl_pct_subtracts_commission_and_slippage(self):
        df = frame([
            [10, 10, 10, None, False, False],
            [10, 10, 10, 1.0, True, False],
            [100, 101, 99, None, False, False],
            [102, 103, 99, None, False, True],
            [105, 106, 104, None, False, False],
        ])
        trades = run(df, commission_rate=Decimal('0.0004'), slippage_bp=Decimal('6'), atr_stop_multiplier=Decimal('2'))
        trade = trades[0]
        gross = (trade['exit_price'] - trade['entry_price']) / trade['entry_price']
        cost = Decimal('0.0004') * 2 + Decimal('6') / Decimal('10000')
        self.assertEqual(trade['gross_pnl_pct'], gross)
        self.assertEqual(trade['net_pnl_pct'], gross - cost)
        self.assertEqual(trade['bars_held'], trade['exit_index'] - trade['entry_index'])


if __name__ == '__main__':
    unittest.main()

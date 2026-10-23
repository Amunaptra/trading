"""Bar-by-bar walk-forward simulator. No lookahead: entry at the NEXT
bar's open after a candidate bar, never the candidate bar's own close."""
from decimal import Decimal
import unittest

import pandas as pd

from research_lab.backtest_v1.backtest_engine import run


def frame(rows):
    return pd.DataFrame(rows, columns=['open', 'high', 'low', 'close', 'long_candidate', 'short_candidate', 'bb_middle'])


class LongTargetHitSameBarTests(unittest.TestCase):
    def test_entry_next_bar_open_exit_when_high_reaches_middle_band(self):
        # bar0: ordinary. bar1: long_candidate flagged (low touched band
        # elsewhere - irrelevant here, just the flag matters to the engine).
        # bar2: entry at open=9.6; high=10.3 reaches bb_middle=10.3 -> target exit same bar.
        df = frame([
            [10.0, 10.0, 10.0, 10.0, False, False, 10.0],
            [9.8, 9.9, 9.0, 9.5, True, False, 10.2],
            [9.6, 10.3, 9.5, 10.3, False, False, 10.3],
            [10.3, 10.4, 10.2, 10.3, False, False, 10.3],
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=48)
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade['side'], 'long')
        self.assertEqual(trade['entry_index'], 2)
        self.assertEqual(trade['entry_price'], Decimal('9.6'))
        self.assertEqual(trade['exit_reason'], 'target')
        self.assertEqual(trade['exit_index'], 2)
        self.assertEqual(trade['exit_price'], Decimal('10.3'))


class LongStopHitTests(unittest.TestCase):
    def test_stop_is_signal_bars_low_times_buffer(self):
        # Signal bar (index1) low=9.0 -> stop = 9.0*0.995 = 8.955.
        # Entry bar (index2) open=9.6; next bar (index3) low=8.9 <= 8.955 -> stop exit.
        df = frame([
            [10.0, 10.0, 10.0, 10.0, False, False, 10.0],
            [9.8, 9.9, 9.0, 9.5, True, False, 10.2],
            [9.6, 9.7, 9.5, 9.6, False, False, 10.3],
            [9.5, 9.6, 8.9, 9.0, False, False, 10.4],
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=48)
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade['exit_reason'], 'stop')
        self.assertEqual(trade['exit_index'], 3)
        self.assertEqual(trade['exit_price'], Decimal('9.0') * Decimal('0.995'))


class TimeoutTests(unittest.TestCase):
    def test_closes_at_market_after_timeout_bars_with_neither_target_nor_stop(self):
        rows = [[10.0, 10.0, 10.0, 10.0, False, False, 10.0],
                [9.8, 9.9, 9.0, 9.5, True, False, 20.0]]  # bb_middle far away, never reached
        for _ in range(5):
            rows.append([9.6, 9.65, 9.55, 9.6, False, False, 20.0])
        df = frame(rows)
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=3)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]['exit_reason'], 'timeout')
        self.assertEqual(trades[0]['exit_index'], 2 + 3)


class OnlyOneOpenAtATimeTests(unittest.TestCase):
    def test_second_candidate_ignored_while_a_position_is_open(self):
        rows = [[10.0, 10.0, 10.0, 10.0, False, False, 10.0],
                [9.8, 9.9, 9.0, 9.5, True, False, 20.0],   # signal -> entry at bar2
                [9.6, 9.65, 9.55, 9.6, True, False, 20.0],  # second signal while bar2's position is open
                [9.6, 9.65, 9.55, 9.6, False, False, 20.0],
                [9.6, 9.65, 9.55, 9.6, False, False, 20.0]]
        df = frame(rows)
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=2)
        self.assertEqual(len(trades), 1)


class NanGapRobustnessTests(unittest.TestCase):
    def test_nan_bar_in_exit_window_is_skipped_not_a_crash(self):
        # Real market data has gaps (delistings, thin new listings). bar2
        # (first bar after entry) has NaN high/low/bb_middle - a data gap -
        # must not raise decimal.InvalidOperation; the engine should keep
        # looking forward and resolve against bar3's real values instead.
        df = frame([
            [10.0, 10.0, 10.0, 10.0, False, False, 10.0],
            [9.8, 9.9, 9.0, 9.5, True, False, 10.2],
            [9.6, float('nan'), float('nan'), float('nan'), False, False, float('nan')],
            [9.6, 10.3, 9.5, 10.3, False, False, 10.3],
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=48)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]['exit_reason'], 'target')
        self.assertEqual(trades[0]['exit_index'], 3)

    def test_nan_entry_bar_open_skips_the_signal_without_crashing(self):
        df = frame([
            [10.0, 10.0, 10.0, 10.0, False, False, 10.0],
            [9.8, 9.9, 9.0, 9.5, True, False, 10.2],
            [float('nan'), 10.3, 9.5, 10.3, False, False, 10.3],
            [10.3, 10.4, 10.2, 10.3, False, False, 10.3],
        ])
        trades = run(df, commission_rate=Decimal('0'), slippage_bp=Decimal('0'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=48)
        self.assertEqual(len(trades), 0)


class CostApplicationTests(unittest.TestCase):
    def test_net_pnl_pct_subtracts_commission_and_slippage(self):
        df = frame([
            [10.0, 10.0, 10.0, 10.0, False, False, 10.0],
            [9.8, 9.9, 9.0, 9.5, True, False, 10.2],
            [9.6, 10.3, 9.5, 10.3, False, False, 10.3],
        ])
        trades = run(df, commission_rate=Decimal('0.0004'), slippage_bp=Decimal('6'),
                     stop_buffer_pct=Decimal('0.005'), timeout_bars=48)
        trade = trades[0]
        gross = (trade['exit_price'] - trade['entry_price']) / trade['entry_price']
        cost = Decimal('0.0004') * 2 + Decimal('6') / Decimal('10000')
        self.assertEqual(trade['gross_pnl_pct'], gross)
        self.assertEqual(trade['net_pnl_pct'], gross - cost)


if __name__ == '__main__':
    unittest.main()

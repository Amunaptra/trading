"""Aggregates per-symbol trade lists into win-rate/net-pnl summary stats."""
from decimal import Decimal
import unittest

import pandas as pd

from research_lab.backtest_v1.run_backtest_once import aggregate_report, run_strategy, filter_side


class AggregateReportTests(unittest.TestCase):
    def test_aggregates_win_rate_and_net_pnl_across_symbols(self):
        all_trades = {
            'AAAUSDT': [
                dict(net_pnl_pct=Decimal('0.01')),
                dict(net_pnl_pct=Decimal('-0.02')),
            ],
            'BBBUSDT': [
                dict(net_pnl_pct=Decimal('0.03')),
            ],
        }
        report = aggregate_report(all_trades)
        self.assertEqual(report['overall']['trade_count'], 3)
        self.assertEqual(report['overall']['win_count'], 2)
        self.assertAlmostEqual(report['overall']['win_rate'], 2 / 3)
        self.assertEqual(report['overall']['net_pnl_pct_sum'], Decimal('0.02'))
        # avg_win/avg_loss: wins=(0.01,0.03)->avg 0.02; losses=(-0.02,)->avg -0.02
        self.assertEqual(report['overall']['avg_win_pct'], Decimal('0.02'))
        self.assertEqual(report['overall']['avg_loss_pct'], Decimal('-0.02'))
        # payoff_ratio = avg_win / abs(avg_loss) = 0.02/0.02 = 1.0
        self.assertEqual(report['overall']['payoff_ratio'], Decimal('1'))

    def test_overall_splits_net_pnl_by_side(self):
        all_trades = {
            'AAAUSDT': [
                dict(net_pnl_pct=Decimal('0.01'), side='long'),
                dict(net_pnl_pct=Decimal('-0.02'), side='short'),
            ],
            'BBBUSDT': [
                dict(net_pnl_pct=Decimal('0.03'), side='long'),
            ],
        }
        report = aggregate_report(all_trades)
        by_side = report['overall']['by_side']
        self.assertEqual(by_side['long']['trade_count'], 2)
        self.assertEqual(by_side['long']['net_pnl_pct_sum'], Decimal('0.04'))
        self.assertEqual(by_side['short']['trade_count'], 1)
        self.assertEqual(by_side['short']['net_pnl_pct_sum'], Decimal('-0.02'))

    def test_by_side_missing_entirely_for_a_side_is_none_not_an_error(self):
        all_trades = {'AAAUSDT': [dict(net_pnl_pct=Decimal('0.01'), side='long')]}
        report = aggregate_report(all_trades)
        self.assertEqual(report['overall']['by_side']['short']['trade_count'], 0)
        self.assertIsNone(report['overall']['by_side']['short']['win_rate'])

    def test_empty_trades_reports_zero_not_an_error(self):
        report = aggregate_report({'AAAUSDT': []})
        self.assertEqual(report['overall']['trade_count'], 0)
        self.assertEqual(report['overall']['win_rate'], None)
        self.assertEqual(report['overall']['avg_win_pct'], None)
        self.assertEqual(report['overall']['avg_loss_pct'], None)
        self.assertEqual(report['overall']['payoff_ratio'], None)

    def test_no_losses_gives_none_payoff_ratio_not_a_divide_by_zero(self):
        all_trades = {'AAAUSDT': [dict(net_pnl_pct=Decimal('0.01'))]}
        report = aggregate_report(all_trades)
        self.assertEqual(report['overall']['avg_loss_pct'], None)
        self.assertEqual(report['overall']['payoff_ratio'], None)


class RunStrategyDispatchTests(unittest.TestCase):
    def test_mean_reversion_is_the_default_strategy(self):
        close = pd.Series([10.0] * 25, dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close))
        trades = run_strategy(df, 'mean_reversion')
        self.assertIsInstance(trades, list)

    def test_trend_following_dispatches_to_its_own_engine(self):
        close = pd.Series([10.0 + i for i in range(60)], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close))
        trades = run_strategy(df, 'trend_following')
        self.assertIsInstance(trades, list)
        for trade in trades:
            self.assertIn(trade['exit_reason'], ('stop', 'reverse_cross'))

    def test_side_long_dispatches_entry_side_to_trend_engine(self):
        # Mechanism-level check (price-path-independent): trend_following
        # must thread side through as entry_side to the engine itself,
        # NOT through filter_side - zeroing short_cross would also kill
        # the reverse-cross exit for the kept long side.
        import research_lab.backtest_v1.run_backtest_once as module
        close = pd.Series([10.0 + i for i in range(60)], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close))
        calls = []
        original = module.run_trend_backtest
        module.run_trend_backtest = lambda *a, **kw: (calls.append(kw.get('entry_side')) or original(*a, **kw))
        try:
            run_strategy(df, 'trend_following', side='long')
        finally:
            module.run_trend_backtest = original
        self.assertEqual(calls, ['long'])

    def test_side_both_passes_entry_side_both_to_trend_engine(self):
        import research_lab.backtest_v1.run_backtest_once as module
        close = pd.Series([10.0 + i for i in range(60)], dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close))
        calls = []
        original = module.run_trend_backtest
        module.run_trend_backtest = lambda *a, **kw: (calls.append(kw.get('entry_side')) or original(*a, **kw))
        try:
            run_strategy(df, 'trend_following', side='both')
        finally:
            module.run_trend_backtest = original
        self.assertEqual(calls, ['both'])


class FilterSideTests(unittest.TestCase):
    def test_side_long_zeroes_the_short_column_only(self):
        df = pd.DataFrame(dict(long_cross=[True, False, True], short_cross=[False, True, True]))
        result = filter_side(df, 'long', 'long_cross', 'short_cross')
        self.assertEqual(list(result['long_cross']), [True, False, True])
        self.assertEqual(list(result['short_cross']), [False, False, False])

    def test_side_short_zeroes_the_long_column_only(self):
        df = pd.DataFrame(dict(long_cross=[True, False, True], short_cross=[False, True, True]))
        result = filter_side(df, 'short', 'long_cross', 'short_cross')
        self.assertEqual(list(result['long_cross']), [False, False, False])
        self.assertEqual(list(result['short_cross']), [False, True, True])

    def test_side_both_leaves_both_columns_unchanged(self):
        df = pd.DataFrame(dict(long_cross=[True, False], short_cross=[False, True]))
        result = filter_side(df, 'both', 'long_cross', 'short_cross')
        self.assertEqual(list(result['long_cross']), [True, False])
        self.assertEqual(list(result['short_cross']), [False, True])

    def test_does_not_mutate_the_input_frame(self):
        df = pd.DataFrame(dict(long_cross=[True], short_cross=[True]))
        before = df.copy()
        filter_side(df, 'long', 'long_cross', 'short_cross')
        pd.testing.assert_frame_equal(df, before)

    def test_unknown_strategy_raises(self):
        df = pd.DataFrame(dict(open=[1], high=[1], low=[1], close=[1]))
        with self.assertRaises(ValueError):
            run_strategy(df, 'not_a_real_strategy')

    def test_momentum_dispatches_to_its_own_engine(self):
        close = pd.Series([10.0] * 20 + [20.0] * 5, dtype=float)
        volume = pd.Series([100.0] * 20 + [500.0] + [100.0] * 4, dtype=float)
        df = pd.DataFrame(dict(open=close, high=close, low=close, close=close, volume=volume))
        trades = run_strategy(df, 'momentum')
        self.assertIsInstance(trades, list)
        for trade in trades:
            self.assertIn(trade['exit_reason'], ('target', 'stop', 'timeout'))


if __name__ == '__main__':
    unittest.main()

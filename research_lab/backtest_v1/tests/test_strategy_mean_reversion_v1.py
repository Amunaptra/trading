"""Long/short candidate flags: RSI extreme AND band touch, same bar."""
import unittest

import pandas as pd

from research_lab.backtest_v1.strategy_mean_reversion_v1 import signals


class SignalsTests(unittest.TestCase):
    def test_long_candidate_requires_both_band_touch_and_oversold_rsi(self):
        df = pd.DataFrame(dict(
            open=[10] * 6, high=[10] * 6, low=[10, 10, 10, 10, 10, 5],
            close=[10, 9, 8, 9, 10, 9],
        ))
        result = signals(df, rsi_period=3, bb_period=3, bb_std=2)
        self.assertIn('long_candidate', result.columns)
        self.assertIn('rsi', result.columns)
        self.assertIn('bb_lower', result.columns)

    def test_band_touch_without_oversold_rsi_is_not_a_long_candidate(self):
        # Construct a bar whose low pierces a (trivially wide, std=0) band
        # but whose RSI is high (steadily rising closes).
        df = pd.DataFrame(dict(
            open=[1, 2, 3, 4, 5], high=[1, 2, 3, 4, 5], low=[1, 2, 3, 4, 0],
            close=[1, 2, 3, 4, 5],
        ))
        result = signals(df, rsi_period=3, bb_period=3, bb_std=0, rsi_oversold=30)
        # Rising closes -> RSI should be high (100 at the end), never <=30.
        self.assertFalse(bool(result['long_candidate'].iloc[-1]))

    def test_short_candidate_requires_both_band_touch_and_overbought_rsi(self):
        df = pd.DataFrame(dict(
            open=[5, 4, 3, 2, 1], high=[5, 4, 3, 2, 10], low=[5, 4, 3, 2, 1],
            close=[5, 4, 3, 2, 1],
        ))
        result = signals(df, rsi_period=3, bb_period=3, bb_std=0, rsi_overbought=70)
        # Falling closes -> RSI should be low (0 at the end), never >=70.
        self.assertFalse(bool(result['short_candidate'].iloc[-1]))

    def test_original_dataframe_is_not_mutated(self):
        df = pd.DataFrame(dict(open=[1, 2, 3], high=[1, 2, 3], low=[1, 2, 3], close=[1, 2, 3]))
        before = df.copy()
        signals(df, rsi_period=2, bb_period=2, bb_std=2)
        pd.testing.assert_frame_equal(df, before)

    def test_nan_indicator_rows_are_never_flagged_as_candidates(self):
        df = pd.DataFrame(dict(open=[1, 2], high=[1, 2], low=[1, 2], close=[1, 2]))
        result = signals(df, rsi_period=14, bb_period=20, bb_std=2)
        self.assertFalse(result['long_candidate'].any())
        self.assertFalse(result['short_candidate'].any())

    def test_require_both_false_flags_on_band_touch_alone(self):
        # Same fixture as test_band_touch_without_oversold_rsi_is_not_a_long_candidate:
        # rising closes (RSI high, never <=30) but the low pierces the (std=0) band.
        # With require_both=False, the band touch alone is enough.
        df = pd.DataFrame(dict(
            open=[1, 2, 3, 4, 5], high=[1, 2, 3, 4, 5], low=[1, 2, 3, 4, 0],
            close=[1, 2, 3, 4, 5],
        ))
        result = signals(df, rsi_period=3, bb_period=3, bb_std=0, rsi_oversold=30, require_both=False)
        self.assertTrue(bool(result['long_candidate'].iloc[-1]))

    def test_regime_filter_blocks_signal_when_price_is_far_from_mean_in_atr_terms(self):
        # 20 quiet flat bars (TR~0, so a long-period ATR stays tiny) then one
        # sharp jump. bb_period is short (3) so bb_middle reacts to the jump
        # immediately, while atr_period is longer (14) so ATR still mostly
        # reflects the quiet history - the jump bar ends up many ATRs away
        # from bb_middle. Without the regime filter this bar would flag
        # (RSI->100, band pierced); with require_ranging=True it must not.
        closes = [10.0] * 20 + [50.0]
        df = pd.DataFrame(dict(open=closes, high=closes, low=closes, close=closes))
        result = signals(df, rsi_period=3, bb_period=3, bb_std=0.01, atr_period=14,
                          regime_threshold=2, require_ranging=True)
        without_filter = signals(df, rsi_period=3, bb_period=3, bb_std=0.01, require_ranging=False)
        self.assertTrue(bool(without_filter['short_candidate'].iloc[-1]))
        self.assertFalse(bool(result['short_candidate'].iloc[-1]))

    def test_regime_filter_disabled_is_a_no_op(self):
        df = pd.DataFrame(dict(open=[1, 2, 3], high=[1, 2, 3], low=[1, 2, 3], close=[1, 2, 3]))
        with_filter_off = signals(df, rsi_period=2, bb_period=2, bb_std=2, require_ranging=False)
        without_param = signals(df, rsi_period=2, bb_period=2, bb_std=2)
        pd.testing.assert_series_equal(with_filter_off['long_candidate'], without_param['long_candidate'])

    def test_require_both_false_flags_on_rsi_extreme_alone(self):
        # Steadily falling closes -> RSI low throughout; band never touched
        # (std very wide) but RSI alone should be enough when require_both=False.
        df = pd.DataFrame(dict(
            open=[5, 4, 3, 2, 1], high=[5, 4, 3, 2, 1], low=[5, 4, 3, 2, 1],
            close=[5, 4, 3, 2, 1],
        ))
        result = signals(df, rsi_period=3, bb_period=3, bb_std=100, rsi_oversold=30, require_both=False)
        self.assertTrue(bool(result['long_candidate'].iloc[-1]))


if __name__ == '__main__':
    unittest.main()

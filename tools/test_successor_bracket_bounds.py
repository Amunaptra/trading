from unittest import TestCase
from decimal import Decimal
from tools.analyze_successor_bracket_bounds import bounds


class BracketBoundsTests(TestCase):
    def test_censored_keeps_full_loss_and_target_alternatives(self):
        r=bounds(dict(signal_reference=100,stop_price=99,target_price=102),'long','CENSORED_AT_RETAINED_PREFIX_END')
        self.assertEqual((r['lower_trigger_r'],r['upper_trigger_r']),('-1','2'))
        self.assertTrue(r['unknown_path_retained'])

    def test_ambiguous_bar_does_not_choose_a_lucky_intrabar_order(self):
        r=bounds(dict(signal_reference=100,stop_price=101,target_price=98),'short','AMBIGUOUS_SAME_BAR_BOTH_LEVELS')
        self.assertEqual((r['lower_trigger_r'],r['upper_trigger_r']),('-1','2'))

    def test_known_stop_is_fixed_even_if_unexecuted(self):
        r=bounds(dict(signal_reference=100,stop_price=99,target_price=102),'long','PUBLIC_STOP_LEVEL_FIRST')
        self.assertEqual((r['lower_trigger_r'],r['upper_trigger_r']),('-1','-1'))
        self.assertEqual(Decimal(r['upper_100_notional_quote_arithmetic']),Decimal('-1.00'))

    def test_actual_target_ratio_not_forced_to_two(self):
        r=bounds(dict(signal_reference=100,stop_price=102,target_price=97),'short','PUBLIC_TARGET_LEVEL_FIRST')
        self.assertEqual(r['target_r'],'1.5')

    def test_bad_direction_or_nonfinite_geometry_rejected(self):
        with self.assertRaises(ValueError):bounds(dict(signal_reference=100,stop_price=101,target_price=102),'long','X')
        with self.assertRaises(ValueError):bounds(dict(signal_reference='NaN',stop_price=99,target_price=102),'long','X')

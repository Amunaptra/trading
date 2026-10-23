from unittest import TestCase
from tools.analyze_successor_entry_minute_bounds import upper_bound


class EntryMinuteBoundTests(TestCase):
    def test_below_both_existing_activations_excludes_even_with_pre_entry_high(self):
        r=upper_bound('long','100','99','1',dict(high='100.5',low='99.5'))
        self.assertTrue(r['both_activation_paths_excluded_in_whole_minute'])
        self.assertFalse(r['missed_lock_proved'])

    def test_threshold_contact_is_ambiguous_not_excluded_or_missed_proof(self):
        r=upper_bound('long','100','99','1',dict(high='101.2',low='99.5'))
        self.assertFalse(r['both_activation_paths_excluded_in_whole_minute'])
        self.assertFalse(r['missed_lock_proved'])

    def test_short_uses_low_and_cash_or_r_lower_floor(self):
        r=upper_bound('short','100','102','2',dict(high='101',low='99.5'))
        self.assertEqual(r['full_entry_minute_favorable_cash_upper_bound'],'1.0')
        self.assertEqual(r['activation_floor_before_fees'],'1.20')
        self.assertTrue(r['both_activation_paths_excluded_in_whole_minute'])

    def test_zero_risk_and_bad_geometry_fail(self):
        with self.assertRaises(ValueError):upper_bound('long','100','100','1',dict(high='101',low='99'))
        with self.assertRaises(ValueError):upper_bound('long','100','99','1',dict(high='98',low='99'))

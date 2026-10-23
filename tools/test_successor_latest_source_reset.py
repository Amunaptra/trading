"""Check temporal honesty for the public/private price compatibility audit."""
import unittest
from decimal import Decimal as D
from tools.analyze_successor_latest_source_reset import public_touch


def receipt(start, end, high, received):
    return dict(receipt=dict(symbol='X', open_time=start, close_time=end,
                             high=high, received_at_ms=received))


class ClockTests(unittest.TestCase):
    def test_exit_bar_touch_is_not_pre_exit_proof(self):
        result = public_touch([receipt(300,599,'12',610)], 'X', 310,450,D('11'))
        self.assertTrue(result['crossing_in_overlapping_exit_bar'])
        self.assertFalse(result['fully_post_entry_pre_exit_bar_crossing'])
        self.assertFalse(result['exact_private_trigger_cause_verified'])

    def test_full_bar_with_late_receipt_is_not_known_before_exit(self):
        result = public_touch([receipt(300,599,'12',710)], 'X', 250,650,D('11'))
        self.assertTrue(result['fully_post_entry_pre_exit_bar_crossing'])
        self.assertFalse(result['receipt_known_before_private_exit'])

    def test_full_bar_known_before_exit(self):
        result = public_touch([receipt(300,599,'12',610)], 'X', 250,650,D('11'))
        self.assertTrue(result['receipt_known_before_private_exit'])
        self.assertFalse(result['exact_private_trigger_cause_verified'])

    def test_duplicate_clock_rejected(self):
        r = receipt(300,599,'12',610)
        with self.assertRaises(ValueError):
            public_touch([r,r], 'X', 250,650,D('11'))


if __name__ == '__main__':
    unittest.main()

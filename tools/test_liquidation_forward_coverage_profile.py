import unittest
from tools.profile_liquidation_forward_coverage import merge_intervals,fully_covered


class CoverageProfileTests(unittest.TestCase):
    def test_adjacent_intervals_form_exact_coverage(self):
        merged=merge_intervals([(500,1000),(0,500)])
        self.assertEqual(merged,[[0,1000]])
        self.assertTrue(fully_covered(merged,0,1000))

    def test_one_millisecond_gap_is_unknown_not_zero(self):
        merged=merge_intervals([(0,500),(501,1000)])
        self.assertFalse(fully_covered(merged,0,1000))

    def test_partial_window_not_covered(self):
        merged=merge_intervals([(100,200)])
        self.assertFalse(fully_covered(merged,99,200))
        self.assertFalse(fully_covered(merged,100,201))

    def test_overlap_unioned_not_double_counted(self):
        self.assertEqual(merge_intervals([(0,200),(100,300)]),[[0,300]])

    def test_invalid_interval_rejected(self):
        with self.assertRaises(ValueError):merge_intervals([(1,1)])


if __name__=='__main__':unittest.main()

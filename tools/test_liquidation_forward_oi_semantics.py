import unittest
from tools.diagnose_liquidation_forward_oi_semantics import decompose,semantic_profile,HOUR


class OISemanticTests(unittest.TestCase):
    def test_flat_quantity_falling_value_not_position_destruction(self):
        d=decompose(100,100,1000,900)
        self.assertEqual(d['quantity_change'],0)
        self.assertTrue(d['value_down_without_quantity_down'])

    def test_quantity_drop_hidden_by_valuation_increase(self):
        d=decompose(100,90,1000,1080)
        self.assertTrue(d['quantity_down_without_value_down'])
        self.assertAlmostEqual(d['implied_valuation_factor_change'],.2)

    def test_future_backfill_cannot_create_known_pair(self):
        d=semantic_profile([(0,2*HOUR,100,1000),(HOUR,HOUR+1,100,900)],[HOUR+1])
        self.assertEqual(d['counts']['missing_exact_known_pair'],1)

    def test_no_zero_denominator(self):
        with self.assertRaises(ValueError):decompose(0,1,1,2)


if __name__=='__main__':unittest.main()

import unittest
from decimal import Decimal as D
from tools.evaluate_liquidation_causal_contrast import observed_funding, price_return


class ContrastArithmeticTests(unittest.TestCase):
    def test_cost_on_actual_exit_notional(self):
        gross, after = price_return('100', '110', 10)
        self.assertEqual(gross, D('.1'))
        self.assertEqual(after, D('.0979'))

    def test_losing_exit_has_lower_exit_fee(self):
        self.assertEqual(price_return('100', '90', 20)[1], D('-.1038'))

    def test_settlement_entry_excluded_exit_included(self):
        rows = {10: (D('.1'), D('100')), 20: (D('.01'), D('110'))}
        self.assertEqual(observed_funding(rows, 10, 20, D('100')), D('-.011'))

    def test_missing_mark_is_unknown_not_zero(self):
        self.assertIsNone(observed_funding({20: None}, 10, 20, D('100')))

    def test_absence_is_only_observed_cash_not_coverage(self):
        self.assertEqual(observed_funding({}, 10, 20, D('100')), D(0))


if __name__ == '__main__':
    unittest.main()

from copy import deepcopy
from decimal import Decimal as D
import unittest
from tools.analyze_successor_risk_weighting import summarize


def row(risk,gross,fees='0',outcome='fixture'):
    return dict(initial_risk=risk,gross=gross,commission=fees,net=str(D(gross)-D(fees)),outcome=outcome)


class WeightingTests(unittest.TestCase):
    def test_cash_negative_and_r_positive_distinguished_without_trade_simulation(self):
        rows=[row('10','-10'),row('1','2')];old=deepcopy(rows);out=summarize(rows)
        self.assertEqual(rows,old);self.assertEqual(D(out['net']),D(-8))
        self.assertEqual(D(out['net_r_sum']),D(1))
        self.assertEqual(D(out['mean_risk_times_net_r_sum']),D('5.5'))
        self.assertEqual(D(out['risk_return_weighting_identity_term']),D('-13.5'))

    def test_payoff_threshold_not_assumed_two_to_one(self):
        out=summarize([row('1','1'),row('1','-1')])
        self.assertEqual(D(out['implied_breakeven_if_same_payoff_magnitudes_repeat']),D('.5'))
        self.assertEqual(D(out['net_r_sum']),D(0))

    def test_fees_can_reverse_gross_not_silently_omitted(self):
        out=summarize([row('1','.1','.2')])
        self.assertEqual(D(out['gross_r_sum']),D('.1'))
        self.assertEqual(D(out['net_r_sum']),D('-.1'))
        self.assertIsNone(out['implied_breakeven_if_same_payoff_magnitudes_repeat'])

    def test_invalid_risk_nonfinite_and_cash_rejected(self):
        for item in (row('0','1'),row('NaN','1'),dict(row('1','1'),net='9')):
            with self.assertRaises(ValueError):summarize([item])
        with self.assertRaises(ValueError):summarize([])


if __name__=='__main__':unittest.main()

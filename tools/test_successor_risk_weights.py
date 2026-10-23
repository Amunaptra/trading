import unittest
from tools.attribute_successor_risk_weights import decompose,measure


class RiskWeightTests(unittest.TestCase):
    def test_positive_sum_r_can_be_negative_dollars(self):
        rows=[dict(initial_risk='1',net_r='2',net='2',outcome='tp1',candidate='a',symbol='A',actual_entry_notional='100'),
              dict(initial_risk='10',net_r='-1',net='-10',outcome='stop',candidate='b',symbol='B',actual_entry_notional='100')]
        r=decompose(rows)
        self.assertEqual(r['actual_net'],'-8');self.assertEqual(r['sum_observed_net_r'],'1')
        self.assertEqual(r['equal_weight_algebra_term'],'5.5');self.assertEqual(r['risk_return_covariance_term'],'-13.5')
        self.assertEqual(r,decompose(list(reversed(rows))))

    def test_equal_actual_risks_have_no_weight_drag(self):
        rows=[dict(initial_risk='2',net_r='1',net='2',outcome='tp1',candidate='a',symbol='A',actual_entry_notional='100')]
        self.assertEqual(decompose(rows)['risk_return_covariance_term'],'0')

    def test_initial_stop_side_is_not_current_profit_lock_stop(self):
        row=dict(entry_price='100',qty='1',side='long',net_pnl_usdt='2',successor_candidate_id='c',symbol='X',outcome='profit_lock',cohort='test')
        self.assertEqual(measure(row,'99',source='initial')['initial_risk'],'1')
        with self.assertRaises(ValueError):measure(row,'101',source='moved_profit_lock')

    def test_inconsistent_math_is_rejected(self):
        row=dict(initial_risk='2',net_r='1',net='9',outcome='tp1',candidate='a',symbol='A',actual_entry_notional='100')
        with self.assertRaisesRegex(ValueError,'residual'):decompose([row])


if __name__=='__main__':unittest.main()

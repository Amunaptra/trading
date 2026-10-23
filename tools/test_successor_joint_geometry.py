from decimal import Decimal as D
import unittest
from tools.analyze_successor_joint_geometry import payoff,stats


class GeometryTests(unittest.TestCase):
    def geometry(self,side='long',risk=1):
        return dict(signal_reference=100,stop_price=100-risk if side=='long' else 100+risk,
                    target_price=100+2*risk if side=='long' else 100-2*risk,risk_distance=risk)

    def test_both_sides_original_boundary_and_exact_turnover_fee(self):
        for side,net in (('long','1.899'),('short','1.901')):
            result=payoff(side,self.geometry(side),'TARGET_FIRST')
            self.assertEqual(D(net),D(result['net_r']))
            self.assertEqual('2',result['gross_r'])
            self.assertFalse(result['actual_fill'])

    def test_no_touch_mark_not_runtime_exit(self):
        result=payoff('long',self.geometry(),'NO_TOUCH','100.2')
        self.assertEqual('MARKED120M_NOT_RUNTIME_EXIT',result['valuation'])
        self.assertEqual(D('0.0999'),D(result['net_r']))

    def test_ambiguity_never_imputed_even_with_final_close(self):
        for state in ('PRE_VISIBLE_AMBIGUOUS','SAME_BAR_BOTH_AMBIGUOUS','CENSORED_OR_UNKNOWN','UNKNOWN'):
            self.assertFalse(payoff('long',self.geometry(),state,'105')['known'])

    def test_resolved_only_not_reported_as_all_denominator(self):
        rows=[dict(path_state='STOP_FIRST',payoff=payoff('long',self.geometry(),'STOP_FIRST')),
              dict(path_state='NO_TOUCH',payoff=payoff('long',self.geometry(),'NO_TOUCH','100.2')),
              dict(path_state='UNKNOWN',payoff=payoff('long',self.geometry(),'UNKNOWN'))]
        r=stats(rows)
        self.assertEqual((3,2,1,1),(r['n'],r['known120mproxy'],r['unknown'],r['resolved_only_n']))

    def test_percent_mean_and_r_mean_can_have_opposite_signs(self):
        first=payoff('long',self.geometry(risk=5),'TARGET_FIRST')
        second=payoff('long',self.geometry(risk=D('0.01')),'STOP_FIRST')
        measured=stats([dict(path_state='TARGET_FIRST',payoff=first),dict(path_state='STOP_FIRST',payoff=second)])
        self.assertGreater(D(measured['known120mproxy_net_fraction_mean']),0)
        self.assertLess(D(measured['known120mproxy_net_r_mean']),0)

    def test_invalid_direction_geometry_and_nonfinite_fail(self):
        for g in (dict(self.geometry(),risk_distance=0),dict(self.geometry(),stop_price=101),
                  dict(self.geometry(),target_price='NaN')):
            with self.assertRaises(ValueError):payoff('long',g,'TARGET_FIRST')


if __name__=='__main__':unittest.main()

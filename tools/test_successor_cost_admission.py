import unittest
from tools.audit_successor_cost_admission import bounds,near

class CostAdmissionTests(unittest.TestCase):
    def test_existing_predicates_are_two_sided(self):
        r=bounds('.1','1','2','.25','1.5')
        self.assertTrue(r['cost_pass']);self.assertTrue(r['net_pass'])
        self.assertEqual(r['lower'],'0.4')
    def test_wider_risk_can_fail_net_reward_floor(self):
        r=bounds('.1','2','2','.25','1.5')
        self.assertTrue(r['cost_pass']);self.assertFalse(r['net_pass'])
    def test_narrow_risk_can_fail_cost_ceiling(self):
        r=bounds('.1','.1','2','.25','1.5')
        self.assertFalse(r['cost_pass']);self.assertTrue(r['net_pass'])
    def test_geometric_target_scales_with_source_risk(self):
        narrow=bounds('.1','.1','.2','.25','1.5');wide=bounds('.1','1','2','.25','1.5')
        self.assertFalse(narrow['cost_pass']);self.assertTrue(wide['cost_pass'])
    def test_invalid_stop_denominator(self):
        with self.assertRaises(ValueError):bounds('.1',0,'2','.25','1.5')
    def test_actual_arithmetic_mismatch_not_silent(self):
        with self.assertRaisesRegex(ValueError,'disagreement'):near(1,2)

if __name__=='__main__':unittest.main()

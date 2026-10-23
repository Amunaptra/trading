import unittest
from copy import deepcopy
from decimal import Decimal as D
from tools.analyze_successor_source_invalidation_exit import exit_policy, pair, summarize


class PairedExitTests(unittest.TestCase):
    def setUp(self):
        self.c = dict(symbol='X', side='long', route='BREAKOUT', decision_time=0,
            signal_close_time=300000, reference=100, stop=90, target=120,
            paths={'120':'STOP_FIRST', '1440':'TARGET_FIRST'})
        self.e = dict(status='FAILURE_OBSERVED', month='2025-04', entry='95',
            failure_close=600000, original_touch_by_failure_close={'state':'NO_ORIGINAL_TOUCH_YET'})

    def test_early_exit_uses_original_risk(self):
        self.assertEqual(exit_policy(self.c, self.e)[1], D('-.5'))

    def test_stop_already_hit_not_saved(self):
        self.e['original_touch_by_failure_close']['state']='STOP_FIRST'
        self.assertEqual(pair(self.c,self.e,'120')['paired_delta_r'],'0')

    def test_target_already_hit_kept(self):
        self.e['original_touch_by_failure_close']['state']='TARGET_FIRST'
        self.assertEqual(pair(self.c,self.e,'1440')['policy_r'],'2')

    def test_dual_is_unknown(self):
        self.e['original_touch_by_failure_close']['state']='SAME_BAR_BOTH_AMBIGUOUS'
        self.assertIsNone(pair(self.c,self.e,'120')['policy_r'])

    def test_future_outcome_does_not_choose_action(self):
        other=deepcopy(self.c); other['paths']={'120':'TARGET_FIRST','1440':'NO_TOUCH'}
        self.assertEqual(exit_policy(self.c,self.e),exit_policy(other,self.e))

    def test_unresolved_baseline_not_fabricated(self):
        self.c['paths']['120']='NO_TOUCH'
        r=pair(self.c,self.e,'120')
        self.assertIsNone(r['paired_delta_r'])
        self.assertEqual(summarize([r])[0]['early_exit_original_unresolved'],1)

    def test_no_failure_unchanged(self):
        self.e['status']='NO_FAILURE_WITHIN_BOUND'
        self.assertEqual(pair(self.c,self.e,'120')['policy_r'],'-1')

    def test_short_mirror(self):
        self.c.update(side='short',stop=110,target=80); self.e['entry']='105'
        self.assertEqual(exit_policy(self.c,self.e)[1],D('-.5'))

    def test_conflicting_touch_unknown(self):
        self.e['original_touch_by_failure_close']['state']='STOP_FIRST'
        self.assertIsNone(pair(self.c,self.e,'1440')['policy_r'])

    def test_source_unavailable_unknown(self):
        self.e['status']='SOURCE_UNAVAILABLE'
        self.assertIsNone(pair(self.c,self.e,'120')['policy_r'])


if __name__=='__main__':
    unittest.main()

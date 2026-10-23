import unittest
from copy import deepcopy
from tools.analyze_successor_setup_hierarchy import natural_measure,event_groups
from tools import test_successor_impulse_origin_analysis as fixtures


class HierarchyAnalysisTests(unittest.TestCase):
    def fixture(self):return fixtures.AnalysisTests().fixture()

    def test_no_child_not_fresh_zero(self):
        r=natural_measure(self.fixture())
        self.assertEqual(r['hierarchy']['child_state'],'NO_OBSERVED_CHILD')
        self.assertIsNone(r['hierarchy']['child_age_bars'])
        self.assertTrue(r['original_root_exactly_preserved'])

    def test_late_receipt_gap_or_conflict_not_usable(self):
        for which in ('late','gap','conflict'):
            r=self.fixture()
            if which=='late':r['causal_pre_bars'][0]['received_at_ms']=3000001
            if which=='gap':del r['causal_pre_bars'][2]
            if which=='conflict':r['conflicting_close_times']=[299999]
            with self.assertRaises(ValueError):natural_measure(r)

    def test_future_outcomes_not_used_to_classify(self):
        r=self.fixture();before=natural_measure(r);changed=deepcopy(r)
        changed.update(outcome='tp1',net='2',public_post_bars=[dict(close_time=999999999,close=1000)])
        changed['pattern'].update(stop_price=1,target_price=1000,entry_extension_r=.99)
        self.assertEqual(before['hierarchy'],natural_measure(changed)['hierarchy'])

    def test_empty_child_population_not_profitable(self):
        g=event_groups([])
        self.assertTrue(g);self.assertTrue(all(r['n']==0 and r['ideal_mean_r'] is None for r in g))


if __name__=='__main__':unittest.main()

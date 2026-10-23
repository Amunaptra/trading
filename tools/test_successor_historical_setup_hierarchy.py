import unittest
from copy import deepcopy
from tools.analyze_successor_historical_setup_hierarchy import analyze_bars,accumulate,format_groups
from tools import test_successor_historical_impulse_origin as fixtures


class AnnualHierarchyTests(unittest.TestCase):
    def test_first_birth_unchanged_by_later_path(self):
        bars=fixtures.HistoricalOriginTests().fixture();a=analyze_bars('X',bars)
        changed=deepcopy(bars);changed[-1].update(open=80,close=80,high=81,low=79)
        b=analyze_bars('X',changed);self.assertTrue(a)
        for key in ('event_id','signal_close','reference','stop','target','owner'):
            self.assertEqual(a[0][key],b[0][key])

    def test_censor_in_streamed_denominator_not_win(self):
        rows=analyze_bars('X',fixtures.HistoricalOriginTests().fixture()[:11]);counts={}
        for row in rows:accumulate(counts,row)
        chosen=[g for g in format_groups(counts) if g['scope']=='overall' and g['structural_class']=='all' and g['side']=='all']
        self.assertTrue(chosen);self.assertTrue(all(g['resolved']==0 and g['ideal_mean_r'] is None for g in chosen))

    def test_invalid_side_not_silently_ignored(self):
        r=analyze_bars('X',fixtures.HistoricalOriginTests().fixture())[0];r['side']='invalid'
        with self.assertRaises(ValueError):accumulate({},r)

    def test_parent_and_child_denominators_separate(self):
        r=analyze_bars('X',fixtures.HistoricalOriginTests().fixture())[0];counts={}
        accumulate(counts,r);accumulate(counts,dict(r,event_kind='CHILD_BIRTH',structural_class='PROGRESSIVE'))
        chosen=[g for g in format_groups(counts) if g['scope']=='overall' and g['structural_class']=='all' and g['side']=='all']
        self.assertEqual({g['kind']:g['n'] for g in chosen},{'PARENT_BIRTH':1,'CHILD_BIRTH':1})


if __name__=='__main__':unittest.main()

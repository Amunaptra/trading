import unittest
from copy import deepcopy
from tools.join_successor_selected_formation_paths import join

class SameCellJoinTests(unittest.TestCase):
    def fixture(self):
        c=dict(close_time=299999,side='short',route='CLOSED_5M_BREAKOUT',versions={'policy':'a'},selected_count=2,waiting_count=3,selected_mean='.1',waiting_mean='.2',difference='-.1')
        p={k:deepcopy(c[k]) for k in ('close_time','side','versions')};p.update(selected=dict(denominator=2,mean='-.01'),waiting=dict(denominator=3,mean='.01'),mean_difference='-.02')
        return dict(contrasts=[dict(feature='x',cells=[c])]),dict(paired=[dict(field='structural',route=c['route'],cells=[p])])
    def test_identity_and_values(self):
        f,r=self.fixture();x=join(f,r)[0];self.assertEqual(x['groups'][0]['means']['future_difference'],'-0.02')
    def test_policy_versions_cannot_cross_match(self):
        f,r=self.fixture();r['paired'][0]['cells'][0]['versions']['policy']='b';self.assertEqual(join(f,r)[0]['formation_cells_without_complete_path'],1)
    def test_membership_changes_fail(self):
        f,r=self.fixture();r['paired'][0]['cells'][0]['selected']['denominator']=1
        with self.assertRaisesRegex(ValueError,'membership'):join(f,r)

if __name__=='__main__':unittest.main()

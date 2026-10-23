import unittest
from tools.profile_successor_selection_geometry import profile

class GeometryProfileTests(unittest.TestCase):
    def fixture(self):
        source=dict(pattern_observed=True,risk_distance=1,signal_reference=100,entry_extension_r=.2,remaining_target_space_r=3)
        inv=dict(patterns=[dict(candidate_id='a',versions={},result=source),dict(candidate_id='b',versions={},result={**source,'risk_distance':3})])
        rows=[dict(candidate_id=c,versions={},close_time=299999,side='short',structural=s) for c,s in (('a','PASS'),('b','WAIT'))]
        paths=dict(rows=rows,paired=[dict(field='structural',selected='PASS',waiting='WAIT',cells=[dict(close_time=299999,side='short',versions={})])])
        return inv,paths
    def test_original_risk_fraction_not_leverage(self):
        inv,paths=self.fixture();groups=profile(inv,paths)
        short=[g for g in groups if g['side']=='short']
        self.assertEqual(short[0]['means']['risk_fraction'],'0.01')
        self.assertEqual(short[1]['means']['risk_fraction'],'0.03')
    def test_missing_room_explicit(self):
        inv,paths=self.fixture();inv['patterns'][1]['result']['remaining_target_space_r']=None
        group=[g for g in profile(inv,paths) if g['side']=='short' and g['state']=='WAIT'][0]
        self.assertIsNone(group['means']['room_r']);self.assertEqual(group['cells'][0]['room_missing'],1)
    def test_identity_not_own_symbol_fallback(self):
        inv,paths=self.fixture();paths['rows'][1]['candidate_id']='unknown'
        with self.assertRaises(KeyError):profile(inv,paths)

if __name__=='__main__':unittest.main()

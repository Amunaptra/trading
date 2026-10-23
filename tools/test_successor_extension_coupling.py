import unittest
from decimal import Decimal as D
from tools.audit_successor_extension_coupling import measure

def fixture(side,entry,level,stop):
    s=D(1 if side=='long' else -1);e,l,sl=map(D,(entry,level,stop))
    return dict(candidate_id='c',side=side,result=dict(signal_reference=str(e),
        frozen_breakout_level=str(l),stop_price=str(sl),entry_extension_r=str(s*(e-l)/(s*(e-sl))),
        route='CLOSED_5M_BREAKOUT',status='ENTRY_WINDOW_OBSERVED'))

class CouplingTests(unittest.TestCase):
    def test_long_arbitrarily_large_displacement_passes(self):
        for e in ('101','110','200','10000'):
            r=measure(fixture('long',e,'100','99'))
            self.assertTrue(r['ceiling_one_automatically_satisfied'])
        self.assertEqual(r['displacement_pct_of_level'],'9900')
    def test_short_large_displacement_passes(self):
        r=measure(fixture('short','1','100','101'))
        self.assertTrue(r['ceiling_one_automatically_satisfied'])
        self.assertEqual(r['displacement_pct_of_level'],'99')
    def test_wider_stop_relabels_same_displacement(self):
        a=measure(fixture('long','110','100','99'))
        b=measure(fixture('long','110','100','50'))
        self.assertLess(D(b['extension_r']),D(a['extension_r']))
        self.assertEqual(a['displacement_pct_of_level'],b['displacement_pct_of_level'])
    def test_stop_at_level(self):
        r=measure(fixture('long','110','100','100'))
        self.assertEqual(r['extension_r'],'1')
        self.assertTrue(r['ceiling_one_automatically_satisfied'])
    def test_condition_not_universal_for_other_geometry(self):
        r=measure(fixture('long','110','100','105'))
        self.assertFalse(r['ceiling_one_automatically_satisfied'])
        self.assertEqual(r['extension_r'],'2')
    def test_bad_source_measurement_rejected(self):
        c=fixture('long','110','100','99');c['result']['entry_extension_r']='0'
        with self.assertRaises(ValueError):measure(c)
    def test_unchanged_native_accepts_large_first_cross(self):
        from research_lab.cpc_successor_v1.entry_window_v2 import build_entry_window
        from research_lab.cpc_successor_v1.tests.test_entry_window_v2 import fixture as native_fixture,POLICY
        for entry in (110,200,10000):
            structure,bars,barriers=native_fixture('long')
            bars[-1].update(close=entry,high=entry+1)
            barriers[0]['price']=entry*10
            result=build_entry_window(structure=structure,closed_5m_bars=bars,
                barriers=barriers,policy=POLICY,as_of_ms=bars[-1]['close_time'])
            self.assertEqual(result['status'],'ENTRY_WINDOW_OBSERVED')
            self.assertLessEqual(result['entry_extension_r'],1)
            self.assertNotIn('entry_extension_above_ceiling',result['reason_codes'])

if __name__=='__main__':unittest.main()

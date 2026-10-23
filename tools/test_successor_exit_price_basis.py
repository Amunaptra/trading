import unittest
from tools.analyze_successor_exit_price_basis import measure,analyze


class EnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.m=dict(candidate='a',symbol='X',side='long',outcome='tp1',ok=True,complete_grid=True,
            exit_ms=650000,interval_ms=60000,bars=[dict(open_time=600000,close_time=659999,low='110',high='112')])
        self.g=dict(candidate='a',symbol='X',side='long',outcome='tp1',filled_entry='100',raw_stop='90',exit_price='105')

    def test_long_adverse_outside(self):
        r=measure(self.m,self.g);self.assertEqual(r['state'],'ADVERSE_OUTSIDE_MARK_ENVELOPE');self.assertEqual(r['outside_distance_r'],'0.5')

    def test_inside_not_slippage_claim(self):
        self.g['exit_price']='111';self.assertEqual(measure(self.m,self.g)['state'],'INSIDE_MARK_ENVELOPE')

    def test_short_adverse_mirror(self):
        self.m['side']=self.g['side']='short';self.g.update(raw_stop='110',exit_price='115')
        self.assertEqual(measure(self.m,self.g)['state'],'ADVERSE_OUTSIDE_MARK_ENVELOPE')

    def test_favorable_separate(self):
        self.g['exit_price']='115';self.assertEqual(measure(self.m,self.g)['state'],'FAVORABLE_OUTSIDE_MARK_ENVELOPE')

    def test_unknown_retained(self):
        r=analyze({'rows':[self.m]},{'rows':[]});self.assertEqual(r['source_denominator'],1);self.assertEqual(r['rows'][0]['state'],'UNKNOWN_OWNER')

    def test_conflict_or_missing_exit_bar_fails(self):
        self.g['symbol']='Y'
        with self.assertRaises(ValueError):measure(self.m,self.g)
        self.g['symbol']='X';self.m['exit_ms']=660000
        with self.assertRaises(ValueError):measure(self.m,self.g)


if __name__=='__main__':unittest.main()

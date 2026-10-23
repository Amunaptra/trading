import unittest
from tools.analyze_successor_post_entry_path import measure


class PathTests(unittest.TestCase):
    def fixture(self,side='long'):
        row=dict(symbol='X',side=side,outcome='stop',net_pnl_usdt='-1',successor_candidate_id='x',closed_at='1970-01-01T00:10:02+00:00')
        owner=dict(signal_plan=dict(close_time=299999,stop_price='9' if side=='long' else '11',frozen_breakout_level='10'),entry_order=dict(avgPrice='10'))
        bar=dict(close_time=599999,received_at_ms=600001,source_ref='a',open='10',high='10.5',low='9',close='9.5')
        return row,owner,{599999:[bar]}

    def test_long(self):
        r=measure(*self.fixture());self.assertEqual(r['events'][0]['adverse_upper_r'],'1')
        self.assertEqual(r['events'][0]['favorable_upper_r'],'0.5');self.assertEqual(r['first_back_inside'],599999)

    def test_short(self):
        r=measure(*self.fixture('short'));self.assertEqual(r['events'][0]['favorable_upper_r'],'1')
        self.assertEqual(r['events'][0]['adverse_upper_r'],'0.5');self.assertIsNone(r['first_back_inside'])

    def test_missing_unknown(self):
        row,owner,_=self.fixture();self.assertEqual(measure(row,owner,{})['quality'],'UNKNOWN')

    def test_conflict_unknown(self):
        row,owner,v=self.fixture();v[599999].append(dict(v[599999][0],close='10'))
        self.assertEqual(measure(row,owner,v)['conflicts'],[599999])

    def test_later_bar_not_used(self):
        row,owner,v=self.fixture();a=measure(row,owner,v);v[899999]=[dict(v[599999][0],close_time=899999,high='100')]
        self.assertEqual(a,measure(row,owner,v))

    def test_outcome_not_feature(self):
        row,owner,v=self.fixture();a=measure(row,owner,v)['events'];row['outcome']='tp1'
        self.assertEqual(a,measure(row,owner,v)['events'])


if __name__=='__main__':unittest.main()

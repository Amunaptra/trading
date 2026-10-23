import unittest
from decimal import Decimal as D
from tools.analyze_successor_selection_paths import measure,paired,FIVE

class SelectionPathTests(unittest.TestCase):
    def fixture(self,side='long'):
        at=FIVE-1
        c=dict(symbol='XUSDT',side=side,close_time=at,
               result=dict(signal_close_time=at,as_of_ms=at+20,signal_reference='100'))
        obs={'XUSDT':{at:[dict(close='100',received_at_ms=at+1)]}}
        for i in range(1,25):obs['XUSDT'][at+i*FIVE]=[dict(close=str(100+i),received_at_ms=at+i*FIVE+1)]
        return c,obs
    def row(self,state,value,side='long'):
        return dict(structural=state,side=side,close_time=FIVE-1,versions={'policy':'fixed'},
                    path=dict(quality='COMPLETE_CLOSED_PUBLIC_PATH',signed_fraction=str(value)))
    def test_fixed_horizon_and_symmetric_direction(self):
        c,o=self.fixture();self.assertEqual(D(measure(c,o)['signed_fraction']),D('.24'))
        c['side']='short';self.assertEqual(D(measure(c,o)['signed_fraction']),D('-.24'))
        self.assertEqual(measure(c,o)['bars'],24)
    def test_one_missing_interior_bar_is_not_endpoint_complete(self):
        c,o=self.fixture();del o['XUSDT'][c['close_time']+2*FIVE]
        with self.assertRaisesRegex(ValueError,'MISSING_CAUSAL'):measure(c,o)
    def test_future_observation_does_not_repair_entry(self):
        c,o=self.fixture();o['XUSDT'][c['close_time']][0]['received_at_ms']=c['result']['as_of_ms']+1
        with self.assertRaisesRegex(ValueError,'MISSING_CAUSAL'):measure(c,o)
    def test_reference_mismatch_is_explicit(self):
        c,o=self.fixture();c['result']['signal_reference']='99'
        with self.assertRaisesRegex(ValueError,'reference_mismatch'):measure(c,o)
    def test_equal_cell_weights_not_coin_weights(self):
        rows=[self.row('A','.1'),self.row('A','.3'),self.row('B','.1')]
        r=paired(rows,'structural','A','B');self.assertEqual(D(r['splits'][0]['mean_difference']),D('.1'))
    def test_partial_cell_not_silently_shrunk(self):
        rows=[self.row('A','.1'),self.row('B','.1')]
        rows.append(self.row('B','.9'));rows[-1]['path']={'quality':'UNKNOWN','reason':'gap'}
        r=paired(rows,'structural','A','B');self.assertEqual(r['cells'],[])
        self.assertEqual(r['omitted_cells'],{'cell_has_incomplete_original_paths':1})
    def test_versions_and_sides_are_not_cross_matched(self):
        rows=[self.row('A','.1'),self.row('B','.2','short')]
        self.assertEqual(paired(rows,'structural','A','B')['cells'],[])
        rows[1]['side']='long';rows[1]['versions']={'policy':'other'}
        self.assertEqual(paired(rows,'structural','A','B')['cells'],[])

if __name__=='__main__':unittest.main()

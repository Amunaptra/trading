import unittest
from copy import deepcopy
from tools.analyze_successor_selected_formation import measure,contrasts,FIVE,FEATURES

class FormationControlsTests(unittest.TestCase):
    def fixture(self):
        base=12*FIVE-1;first=base+FIVE;signal=first+FIVE
        obs={'X':{t:[dict(close=str(100+i),received_at_ms=t+1)] for i,t in enumerate(range(FIVE-1,signal+1,FIVE))}}
        c=dict(symbol='X',side='long',close_time=signal,result=dict(base_close_time=base,first_breakout_close_time=first,signal_close_time=signal,as_of_ms=signal+10,signal_reference=113))
        return c,obs
    def test_mirrored_side_without_future_outcomes(self):
        c,o=self.fixture();a=measure(c,o);c['side']='short';b=measure(c,o)
        for k in FEATURES:self.assertEqual(float(a['features'][k]),-float(b['features'][k]))
    def test_future_receipt_not_used(self):
        c,o=self.fixture();o['X'][FIVE-1][0]['received_at_ms']=c['result']['as_of_ms']+1
        with self.assertRaisesRegex(ValueError,'MISSING'):measure(c,o)
    def test_conflicting_close_not_selected(self):
        c,o=self.fixture();o['X'][FIVE-1].append(dict(close='99',received_at_ms=FIVE))
        with self.assertRaisesRegex(ValueError,'CONFLICT'):measure(c,o)
    def test_missing_base_is_unknown(self):
        c,o=self.fixture();del o['X'][FIVE-1]
        with self.assertRaisesRegex(ValueError,'MISSING'):measure(c,o)
    def test_flat_base_efficiency_not_zero(self):
        c,o=self.fixture()
        for t,v in o['X'].items():
            if t<=c['result']['base_close_time']:v[0]['close']='100'
        self.assertIsNone(measure(c,o)['features']['signed_base_efficiency'])
    def test_future_prices_and_exit_labels_do_not_change_measurement(self):
        c,o=self.fixture();a=measure(c,o);c['net']='999';c['outcome']='stop';o['X'][c['close_time']+FIVE]=[dict(close='1',received_at_ms=c['close_time']+FIVE+1)]
        self.assertEqual(a,measure(c,o))
    def row(self,status,value):
        return dict(close_time=FIVE-1,side='short',route='CLOSED_5M_BREAKOUT',versions={},status=status,phase=dict(features={k:value for k in FEATURES}))
    def test_incomplete_control_preserves_whole_cell(self):
        rows=[self.row('ENTRY_WINDOW_OBSERVED','1'),self.row('WAIT_GEOMETRY','2'),self.row('WAIT_GEOMETRY',None)]
        self.assertTrue(all(not c['cells'] for c in contrasts(rows)))
    def test_role_not_cross_matched(self):
        rows=[self.row('ENTRY_WINDOW_OBSERVED','1'),self.row('WAIT_GEOMETRY','2')];rows[1]['route']='CLOSED_5M_RETEST_RECLAIM'
        self.assertTrue(all(not c['cells'] for c in contrasts(rows)))

if __name__=='__main__':unittest.main()

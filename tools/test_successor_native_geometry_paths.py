import unittest
from tools.analyze_successor_native_geometry_paths import measure,FIVE

class NativePathTests(unittest.TestCase):
    def fixture(self):
        at=FIVE-1
        c=dict(symbol='X',side='long',close_time=at,result=dict(signal_close_time=at,as_of_ms=at+10,signal_reference=100,stop_price=99,target_price=102,risk_distance=1,barrier_price=101))
        o={'X':{at:[dict(open='100',high='100',low='100',close='100',open_time=0,received_at_ms=at+1)]}}
        for i in range(1,25):o['X'][at+i*FIVE]=[dict(open='100',high='100.5',low='99.5',close='100',open_time=i*FIVE,received_at_ms=at+i*FIVE+1)]
        return c,o
    def test_target_preserves_original_geometry(self):
        c,o=self.fixture();o['X'][c['close_time']+2*FIVE][0]['high']='103'
        self.assertEqual(measure(c,o)['state'],'TARGET_FIRST')
    def test_first_bar_pre_visibility_not_assumed_fill(self):
        c,o=self.fixture();o['X'][c['close_time']+FIVE][0]['high']='103'
        self.assertEqual(measure(c,o)['state'],'PRE_VISIBLE_AMBIGUOUS')
    def test_both_touches_unknown_order(self):
        c,o=self.fixture();b=o['X'][c['close_time']+2*FIVE][0];b.update(high='103',low='98')
        self.assertEqual(measure(c,o)['state'],'SAME_BAR_BOTH_AMBIGUOUS')
    def test_gap_not_no_touch_or_loss(self):
        c,o=self.fixture();del o['X'][c['close_time']+FIVE]
        self.assertEqual(measure(c,o)['state'],'CENSORED_OR_UNKNOWN')
    def test_conflicting_signal_not_chosen(self):
        c,o=self.fixture();o['X'][c['close_time']].append(dict(open='100',high='101',low='100',close='101',open_time=0,received_at_ms=c['close_time']+2))
        with self.assertRaisesRegex(ValueError,'CONFLICT'):measure(c,o)
    def test_reference_identity(self):
        c,o=self.fixture();o['X'][c['close_time']][0]['close']='100.1'
        with self.assertRaisesRegex(ValueError,'REFERENCE'):measure(c,o)
    def test_short_mirror_stop(self):
        c,o=self.fixture();c['side']='short';c['result'].update(stop_price=101,target_price=98,barrier_price=99)
        o['X'][c['close_time']+2*FIVE][0]['high']='102'
        self.assertEqual(measure(c,o)['state'],'STOP_FIRST')

if __name__=='__main__':unittest.main()

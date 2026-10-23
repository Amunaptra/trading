import unittest
from tools.analyze_successor_retest_forensics import describe,FIVE

class RetestPhaseTests(unittest.TestCase):
    def fixture(self):
        ends=[FIVE-1+i*FIVE for i in range(4)]
        bars=[dict(close_time=t,close=c,low=l,high=120,received_at_ms=t+1) for t,c,l in zip(ends,[101,103,102,104],[99,101,101,102])]
        return dict(side='long',causal_pre_bars=bars,conflicting_close_times=[],pattern=dict(route='CLOSED_5M_RETEST_RECLAIM',first_breakout_close_time=ends[1],signal_close_time=ends[3],as_of_ms=ends[3]+10,stop_price=101,risk_distance=3,signal_reference=104))
    def test_observed_closed_pullback_and_exact_stop_owners(self):
        r=describe(self.fixture());self.assertTrue(r['separate_closed_pullback_observed'])
        self.assertEqual(len(r['stop_anchor_close_times']),2);self.assertEqual(r['since_cross_minutes'],10)
    def test_future_bar_is_not_original_evidence(self):
        r=self.fixture();r['causal_pre_bars'][2]['received_at_ms']=r['pattern']['as_of_ms']+1
        with self.assertRaisesRegex(ValueError,'future'):describe(r)
    def test_conflicts_not_conveniently_chosen(self):
        r=self.fixture();r['conflicting_close_times']=[r['causal_pre_bars'][2]['close_time']]
        with self.assertRaisesRegex(ValueError,'conflict'):describe(r)
    def test_no_closed_pullback_does_not_infer_intrabar_order(self):
        r=self.fixture();r['causal_pre_bars'][2]['close']=103.5;x=describe(r)
        self.assertFalse(x['separate_closed_pullback_observed']);self.assertEqual(x['intrabar_order'],'NOT_OBSERVED_FROM_OHLC')
    def test_source_stop_mismatch_visible(self):
        r=self.fixture();r['pattern']['stop_price']=100
        with self.assertRaisesRegex(ValueError,'owner_mismatch'):describe(r)

if __name__=='__main__':unittest.main()

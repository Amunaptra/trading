import copy,unittest
from research_lab.cpc_successor_v1.entry_context_evidence_v3 import build_context
from research_lab.cpc_successor_v1.tests.test_entry_window_v2 import fixture,POLICY
from research_lab.cpc_successor_v1.entry_window_v2 import build_entry_window

class ContextTests(unittest.TestCase):
    def fixture(self):
        s,bars,barriers=fixture()
        cutoff=bars[-1]['close_time']+1
        p=build_entry_window(structure=s,closed_5m_bars=bars,barriers=barriers,policy=POLICY,as_of_ms=cutoff)
        for b in bars:b['received_at_ms']=b['close_time']+1
        return dict(symbol=s['symbol'],side=s['side'],pattern=p,causal_bars=bars,conflicting_close_times=[])
    def test_components_separate_no_admission(self):
        r=build_context(**self.fixture())
        self.assertEqual(r['quality'],'CAUSAL_PREFIX_OBSERVED')
        self.assertEqual(r['displacement']['quality'],'OBSERVED')
        self.assertEqual(r['admission_decision'],'NOT_PROVIDED')
        self.assertFalse(r['eligible_for_execution'])
        self.assertTrue(r['unknown_pre_prefix_history'])
    def test_risk_outcome_and_regime_do_not_change_context(self):
        args=self.fixture();baseline=build_context(**args);saved=copy.deepcopy(args)
        args['pattern'].update(stop_price=1,target_price=999,risk_distance=101,
                               entry_extension_r=.0001,regime_context={'confidence':1},outcome='winner')
        self.assertEqual(build_context(**args),baseline)
        self.assertEqual(saved['causal_bars'],args['causal_bars'])
    def test_future_receipts_conflicts_gaps_rejected(self):
        for mode in ('late','conflict','gap'):
            args=self.fixture()
            if mode=='late':args['causal_bars'][0]['received_at_ms']=args['pattern']['as_of_ms']+1
            elif mode=='conflict':args['conflicting_close_times']=[args['causal_bars'][0]['close_time']]
            else:args['causal_bars'].pop(3)
            self.assertEqual(build_context(**args)['quality'],'UNAVAILABLE')
    def test_wrong_owner_rejected(self):
        args=self.fixture();args['symbol']='OTHER'
        self.assertEqual(build_context(**args)['quality'],'UNAVAILABLE')
    def test_input_unchanged(self):
        args=self.fixture();saved=copy.deepcopy(args)
        build_context(**args);self.assertEqual(args,saved)
    def test_reference_must_match_original_signal_close(self):
        args=self.fixture();args['pattern']['signal_reference']=999
        r=build_context(**args)
        self.assertEqual(r['quality'],'UNAVAILABLE')
        self.assertEqual(r['reason'],'signal_reference_price_mismatch')

if __name__=='__main__':unittest.main()

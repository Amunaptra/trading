import unittest
from copy import deepcopy
from tools.extract_successor_remaining_entry_sources import assemble


class SourceTests(unittest.TestCase):
    def fixture(self):
        at=299999
        signal=dict(source_evidence_id='exact',close_time=at,prepared_at_ms=300030)
        cohort=dict(rows=[dict(successor_candidate_id='a',symbol='X',side='long',outcome='stop',net_pnl_usdt='-1',opened_at='x',closed_at='y',cohort='later')],
                    owners=dict(a=dict(signal_plan=signal,intent=dict(source_plan={}))))
        p=dict(source_evidence_id='exact',signal_close_time=at,as_of_ms=300020,decision_time=-1,regime_context={})
        b=dict(close_time=at,open='100',high='101',low='99',close='100',received_at_ms=300010)
        return cohort,{('X','long',at):[p]}, {'X':{at:[b]}},{}

    def test_exact_original_source_and_future_receipt(self):
        c,p,b,x=self.fixture();result=assemble(c,p,b,x)
        self.assertEqual(len(result['rows']),1);self.assertEqual(len(result['rows'][0]['causal_pre_bars']),1)
        b['X'][299999][0]['received_at_ms']=300040
        self.assertEqual(assemble(c,p,b,x)['rows'][0]['causal_pre_bars'],[])

    def test_other_or_future_pattern_is_not_fallback(self):
        c,p,b,x=self.fixture();p[('X','long',299999)][0]['source_evidence_id']='other'
        self.assertEqual(assemble(c,p,b,x)['unknown'][0]['reason'],'exact_causal_pattern_missing')

    def test_price_conflict_retained_and_later_outcome_does_not_change_source(self):
        c,p,b,x=self.fixture();b['X'][299999].append(dict(b['X'][299999][0],close='100.1'))
        a=assemble(c,p,b,x)['rows'][0];self.assertEqual(a['conflicting_close_times'],[299999])
        c['rows'][0].update(outcome='tp1',net_pnl_usdt='2')
        z=assemble(c,p,b,x)['rows'][0];self.assertEqual(a['pattern'],z['pattern']);self.assertEqual(a['causal_pre_bars'],z['causal_pre_bars'])


if __name__=='__main__':unittest.main()

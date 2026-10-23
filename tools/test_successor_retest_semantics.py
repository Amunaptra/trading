import copy
import unittest
from tools.audit_successor_retest_semantics import measure,analyze


def fixture(side='long',retreat=False,peak=False):
    values=[(100,101,99,100)]*12+[(100,105,100,104)]
    if retreat:values += [(104,104.2,101.2,102),(102,106 if peak else 104.3,101,105.5 if peak else 103)]
    else:values += [(104,105,101,104.5)]
    rows=[]
    for i,(o,h,l,c) in enumerate(values):
        if side=='short':o,h,l,c=200-o,200-l,200-h,200-c
        rows.append(dict(close_time=(i+1)*300000-1,open_time=i*300000,open=o,high=h,low=l,close=c))
    return dict(candidate='test',symbol='TESTUSDT',side=side,outcome='fixture_not_trade',net='0',
        conflicting_close_times=[],causal_pre_bars=rows,pattern=dict(decision_time=3599999,
        signal_close_time=rows[-1]['close_time'],frozen_breakout_level=101 if side=='long' else 99,
        first_breakout_close_time=3899999,signal_reference=rows[-1]['close'],route='CLOSED_5M_RETEST_RECLAIM'))


class RetestSemanticsTests(unittest.TestCase):
    def test_native_same_bar_rejection_valid_but_strict_not_resume_both_sides(self):
        for side in ('long','short'):
            r=measure(fixture(side))
            self.assertTrue(r['native_contract_predicates_match'])
            self.assertEqual(r['description'],'NATIVE_SAME_BAR_LEVEL_REJECTION_NO_PRIOR_CLOSED_RETREAT')
            self.assertFalse(r['strict_current_retest_resume']);self.assertFalse(r['is_proven_invalid_entry'])
            self.assertEqual(r['intrabar_touch_reversal_sequence'],'UNKNOWN_FROM_CLOSED_5M_OHLC')

    def test_closed_retreat_reclaim_does_not_require_old_peak_for_native(self):
        for side in ('long','short'):
            r=measure(fixture(side,retreat=True))
            self.assertEqual(len(r['prior_closed_retreat_clocks']),1)
            self.assertEqual(r['description'],'NATIVE_LEVEL_RECLAIM_WITH_PRIOR_CLOSED_RETREAT')
            self.assertEqual(r['strict_v3_phase'],'CLOSED_CORRECTION_NOT_RESUMED')
            self.assertTrue(r['native_contract_predicates_match'])

    def test_old_peak_recross_is_a_distinct_strict_fact_not_economic_approval(self):
        for side in ('long','short'):
            self.assertTrue(measure(fixture(side,retreat=True,peak=True))['strict_current_retest_resume'])

    def test_future_candle_cannot_change_past_label_and_input_not_mutated(self):
        source=fixture();before=copy.deepcopy(source);result=measure(source)
        self.assertEqual(source,before)
        source['causal_pre_bars'].append(dict(source['causal_pre_bars'][-1],close_time=5999999,open_time=5700000))
        self.assertEqual(result,measure(source))

    def test_native_contract_violation_counted_not_silently_called_strict_difference(self):
        row=fixture();row['pattern']['route']='CLOSED_5M_BREAKOUT'
        result=analyze(dict(rows=[row]))
        self.assertEqual(result['comparables'],0);self.assertEqual(result['observed_native_contract_disagreements'],1)

    def test_price_conflict_unknown_not_false_invalid_trade(self):
        row=fixture();row['conflicting_close_times']=[row['pattern']['signal_close_time']]
        result=analyze(dict(rows=[row]))
        self.assertEqual(result['observed_native_contract_disagreements'],0)
        self.assertEqual(result['unavailable'][0]['reason'],'causal_price_conflict')

if __name__=='__main__':unittest.main()

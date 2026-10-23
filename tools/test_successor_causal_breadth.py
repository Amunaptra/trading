from copy import deepcopy
from unittest import TestCase
from tools.analyze_successor_causal_breadth import analyze,market_at


def receipt(symbol,clock,close,*,received=None,recorded=None):
    return dict(symbol=symbol,open_time=clock-299999,close_time=clock,open='100',high=str(max(100,close)),
        low=str(min(100,close)),close=str(close),received_at_ms=clock+10 if received is None else received,
        recorded_at_ms=clock+12 if recorded is None else recorded)


def fixture():
    cohort=dict(symbols=['AAAUSDT','BTCUSDT','BBBUSDT'],rows=[dict(candidate='one',symbol='AAAUSDT',
        side='long',close_time=599999,native=dict(as_of_ms=600030))])
    bars=[receipt(s,t,99 if t==299999 else 101) for s in cohort['symbols'] for t in (299999,599999,899999)]
    capture=dict(expected_symbols=cohort['symbols'],rows=bars)
    paths=dict(rows=[dict(candidate='one',selection_stage='NO_ATTEMPT_LEDGER',
        source_price_diagnostic=dict(status='CENSORED_AT_RETAINED_PREFIX_END'),actual_cash=None,canonical_outcome=None)])
    return cohort,capture,paths


class CausalBreadthTests(TestCase):
    def test_source_symbol_excluded_and_complete_denominator(self):
        cohort,capture,paths=fixture();before=analyze(cohort,capture,paths)
        for r in capture['rows']:
            if r['symbol']=='AAAUSDT':r.update(open='100',high='2000',low='100',close='2000')
        self.assertEqual(before,analyze(cohort,capture,paths))
        row=before['rows'][0];self.assertEqual(row['prior_alignment'],'OPPOSED')
        self.assertEqual(row['prior_closed_bar_market']['observed_symbols'],2)
        self.assertTrue(row['prior_closed_bar_market']['complete_universe'])

    def test_next_bar_cannot_change_causal_context(self):
        cohort,capture,paths=fixture();before=analyze(cohort,capture,paths)['rows'][0]
        for r in capture['rows']:
            if r['close_time']==899999:r.update(high='100',low='90',close='90')
        after=analyze(cohort,capture,paths)['rows'][0]
        self.assertEqual(before['prior_closed_bar_market'],after['prior_closed_bar_market'])
        self.assertEqual(before['source_bar_visible_market'],after['source_bar_visible_market'])
        self.assertNotEqual(before['next_alignment_POSTHOC'],after['next_alignment_POSTHOC'])

    def test_received_early_but_recorded_late_is_not_backdated(self):
        cohort,capture,paths=fixture()
        for r in capture['rows']:
            if r['symbol']=='BTCUSDT' and r['close_time']==299999:r['recorded_at_ms']=700000
        row=analyze(cohort,capture,paths)['rows'][0]
        self.assertEqual(row['prior_closed_bar_market']['observed_symbols'],1)
        self.assertFalse(row['prior_closed_bar_market']['complete_universe'])

    def test_late_duplicate_does_not_hide_early_receipt(self):
        early=receipt('BTCUSDT',299999,99);late=deepcopy(early);late.update(received_at_ms=700000,recorded_at_ms=700010)
        result=market_at({299999:[late,early]},299999,symbol='AAAUSDT',cutoff=600030,expected=2)
        self.assertEqual(result['observed_symbols'],1)

    def test_conflict_or_wrong_universe_rejected(self):
        a=receipt('BTCUSDT',299999,99);b=receipt('BTCUSDT',299999,98)
        with self.assertRaisesRegex(ValueError,'conflict'):market_at({299999:[a,b]},299999,symbol='AAAUSDT',cutoff=600030,expected=2)
        cohort,capture,paths=fixture();capture['expected_symbols']=['OTHERUSDT']
        with self.assertRaisesRegex(ValueError,'universe'):analyze(cohort,capture,paths)

    def test_missing_market_not_imputed(self):
        cohort,capture,paths=fixture();capture['rows']=[];out=analyze(cohort,capture,paths)
        self.assertEqual(out['rows'][0]['prior_alignment'],'UNKNOWN')
        self.assertEqual(out['groups']['ALL']['count'],1)
        self.assertTrue(out['next_bar_is_not_known_at_entry'])

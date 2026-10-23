import unittest
from datetime import datetime,timezone
from decimal import Decimal as D
from tools.analyze_successor_market_component import measure,summarize,FIVE

class ComponentTests(unittest.TestCase):
    def fixture(self):
        at=100*FIVE-1;obs={'A':{},'BTCUSDT':{}}
        for i in range(39,125):
            t=i*FIVE-1;b=D(100)+D(i%7)/10+D(i)/100
            # Exactly matching returns gives beta1 and zero descriptive remainder.
            for s in obs:obs[s][t]=[dict(close=str(b),received_at_ms=t+1)]
        row=dict(candidate='x',symbol='A',side='long',outcome='stop',net='-1',
            closed_at=datetime.fromtimestamp((at+12*FIVE+1)/1000,timezone.utc).isoformat(),
            pattern=dict(signal_close_time=at,as_of_ms=at+1,signal_reference=obs['A'][at][0]['close']))
        return row,obs

    def test_exact_fit_and_path(self):
        r,o=self.fixture();m=measure(r,o)
        self.assertEqual(D(m['beta']),1);self.assertEqual(m['fit_returns'],60)
        self.assertEqual(m['fit_last'],r['pattern']['signal_close_time']-FIVE)
        self.assertEqual(D(m['paths']['fixed120m']['descriptive_remainder_fraction']),0)

    def test_future_receipt_not_causal(self):
        r,o=self.fixture();old=measure(r,o);t=r['pattern']['signal_close_time']-FIVE
        o['A'][t].append(dict(close='1',received_at_ms=r['pattern']['as_of_ms']+1))
        self.assertEqual(old,measure(r,o))

    def test_causal_conflict_not_selected(self):
        r,o=self.fixture();t=r['pattern']['signal_close_time']-FIVE
        o['A'][t].append(dict(close='1',received_at_ms=t+1))
        with self.assertRaisesRegex(ValueError,'CONFLICTING'):measure(r,o)

    def test_signal_excluded_from_fit(self):
        r,o=self.fixture();old=measure(r,o);at=r['pattern']['signal_close_time']
        o['A'][at][0]['close']='200';r['pattern']['signal_reference']='200'
        changed=measure(r,o);self.assertEqual(old['beta'],changed['beta'])
        self.assertNotEqual(old['paths'],changed['paths'])

    def test_missing_forward_grid_unknown(self):
        r,o=self.fixture();o['A'].pop(r['pattern']['signal_close_time']+FIVE)
        self.assertEqual(measure(r,o)['paths']['fixed120m']['quality'],'UNKNOWN')

    def test_exit_before_closed_bar_and_side_mirror(self):
        r,o=self.fixture();at=r['pattern']['signal_close_time'];before=measure(r,o)
        r['side']='short';after=measure(r,o)
        self.assertEqual(D(before['paths']['fixed120m']['signed_own_fraction']),-D(after['paths']['fixed120m']['signed_own_fraction']))
        r['closed_at']=datetime.fromtimestamp((at+1000)/1000,timezone.utc).isoformat()
        self.assertEqual(measure(r,o)['paths']['last_complete_before_actual_exit']['quality'],'EXIT_BEFORE_NEXT_COMPLETE_5M')

    def test_zero_variance_and_group_unknown_denominator(self):
        r,o=self.fixture()
        for x in o['BTCUSDT'].values():x[0]['close']='100'
        with self.assertRaisesRegex(ValueError,'ZERO_VARIANCE'):measure(r,o)
        g=summarize([dict(candidate='x',side='long',outcome='stop',quality='UNKNOWN')])[0]
        self.assertEqual(g['denominator'],1);self.assertEqual(g['complete'],0)
        self.assertTrue(all(v is None for v in g['means'].values()))

if __name__=='__main__':unittest.main()

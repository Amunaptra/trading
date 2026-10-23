import copy
import unittest
from tools.analyze_successor_prior_level_trading import measure,FIVE

def fixture(side='long'):
    decision=FIVE-1;first=decision+3*FIVE
    c=dict(side=side,symbol='TEST',result=dict(decision_time=decision,
        first_breakout_close_time=first,signal_close_time=first,as_of_ms=first+1,
        frozen_breakout_level=100))
    obs={'TEST':{decision+i*FIVE:[dict(open=99,high=100,low=98,close=99 if i<3 else 101,
        received_at_ms=decision+i*FIVE+1)] for i in (1,2,3)}}
    obs['TEST'][first][0]['high']=102
    if side=='short':
        for variants in obs['TEST'].values():
            b=variants[0];o,h,l,cl=(b[k] for k in ('open','high','low','close'))
            b.update(open=200-o,high=200-l,low=200-h,close=200-cl)
    return c,obs

class PriorTradingTests(unittest.TestCase):
    def test_strict_beyond_and_mirror(self):
        for side in ('long','short'):
            c,o=fixture(side);self.assertEqual(measure(c,o)['prior_bar_count'],0)
            first=c['result']['first_breakout_close_time']
            o['TEST'][first-FIVE][0]['high' if side=='long' else 'low']=101 if side=='long' else 99
            r=measure(c,o);self.assertEqual(r['prior_bar_count'],1)
            self.assertEqual(r['prior_bar_close_to_first_close_ms'],FIVE)
            self.assertIsNone(r['exact_intrabar_first_cross_time'])

    def test_later_bars_and_outcomes_do_not_change_observer(self):
        c,o=fixture();expected=measure(c,o);c['outcome']='stop'
        first=c['result']['first_breakout_close_time']
        o['TEST'][first+FIVE]=[dict(open=1,high=999,low=1,close=900,received_at_ms=first+FIVE+1)]
        self.assertEqual(measure(c,o),expected)

    def test_missing_conflicting_future_receipt_unknown(self):
        for mode in ('missing','conflict','late'):
            c,o=fixture();at=c['result']['first_breakout_close_time']-FIVE
            if mode=='missing':del o['TEST'][at]
            elif mode=='conflict':o['TEST'][at].append(dict(o['TEST'][at][0],high=101))
            else:o['TEST'][at][0]['received_at_ms']=c['result']['as_of_ms']+1
            with self.assertRaises(ValueError):measure(c,o)

    def test_prior_closed_cross_contradicts_metadata(self):
        c,o=fixture();at=c['result']['first_breakout_close_time']-FIVE
        o['TEST'][at][0].update(close=101,high=102)
        with self.assertRaisesRegex(ValueError,'first_closed_cross_mismatch'):measure(c,o)

if __name__=='__main__':unittest.main()

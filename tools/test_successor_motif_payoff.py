from copy import deepcopy
import unittest
from tools.analyze_successor_motif_payoff import plan,follow,validate_history,MODES
from research_lab.cpc_successor_v1.tests import test_formation_motif_v3 as fixtures
from research_lab.cpc_successor_v1 import formation_motif_v3 as m


class PayoffTests(unittest.TestCase):
    def setup(self):
        bars=fixtures.FormationTests().bars()
        bars.append(dict(close_time=bars[-1]['close_time']+m.FIVE,open=100,high=100.1,low=99.9,close=100))
        bars.append(dict(close_time=bars[-1]['close_time']+m.FIVE,open=103,high=103.1,low=102.9,close=103))
        state=m.create('X')
        for b in bars:
            b.update(open_time=b['close_time']-m.FIVE+1,received_at_ms=b['close_time']+10,
                     symbol='X',timeframe='5m',market_environment='binance_usdm_public',
                     closed=True,receipt_origin='LIVE_WS_CLOSED_EVENT')
            state=m.advance(state,b,as_of_ms=b['received_at_ms'])
        return state,bars

    def future(self,p):
        at=p['signal_close'];price=float(p['reference'])
        return [dict(close_time=at+i*m.FIVE,open_time=at+(i-1)*m.FIVE+1,
                     open=price,high=price+.01,low=price-.01,close=price) for i in range(1,25)]

    def test_three_causal_stop_geometries(self):
        state,bars=self.setup();original=deepcopy(bars)
        plans=[plan(state,bars,len(bars)-1,mode) for mode in MODES]
        self.assertEqual(len({p['event_id'] for p in plans}),1)
        self.assertEqual(plans[1]['stop'],'98.3');self.assertEqual(plans[2]['stop'],'97.8')
        self.assertEqual(bars,original)

    def test_first_forward_bar_touch_not_fill(self):
        s,b=self.setup();p=plan(s,b,len(b)-1,MODES[0]);future=self.future(p)
        future[0]['high']=float(p['target'])
        r=follow(p,future);self.assertEqual(r['state'],'PRE_VISIBLE_TOUCH_AMBIGUOUS')
        self.assertIsNone(r['ideal_gross_r'])

    def test_long_short_target_and_stop_symmetry(self):
        s,b=self.setup();base=plan(s,b,len(b)-1,MODES[0])
        for side in ('long','short'):
            p=dict(base,side=side,reference='100',stop='99' if side=='long' else '101',
                   target='102' if side=='long' else '98',risk='1')
            for label,bound in (('TARGET_FIRST','target'),('STOP_FIRST','stop')):
                future=self.future(p);future[1]['high' if (side=='long')==(bound=='target') else 'low']=float(p[bound])
                r=follow(p,future);self.assertEqual(r['state'],label)
                self.assertEqual(r['stress_10bp_r'],'1.900' if bound=='target' else '-1.100')

    def test_dual_gap_censor_and_no_touch_not_gross_wins(self):
        s,b=self.setup();p=plan(s,b,len(b)-1,MODES[0])
        future=self.future(p);future[1].update(high=float(p['target']),low=float(p['stop']))
        self.assertEqual(follow(p,future)['state'],'SAME_BAR_BOTH_AMBIGUOUS')
        future=self.future(p);future[1].update(open=float(p['target']),high=float(p['target'])+.1)
        self.assertEqual(follow(p,future)['state'],'GAP_TOUCH_NOT_FILL')
        self.assertEqual(follow(p,self.future(p)[:2])['state'],'RIGHT_CENSORED')
        self.assertEqual(follow(p,self.future(p))['state'],'NO_TOUCH')

    def test_forward_gap_and_source_contamination_fail(self):
        s,b=self.setup();p=plan(s,b,len(b)-1,MODES[0]);future=self.future(p);future.pop(1)
        with self.assertRaisesRegex(ValueError,'forward_gap'):follow(p,future)
        b[0]['market_environment']='binance_futures_demo'
        with self.assertRaisesRegex(ValueError,'invalid_public'):validate_history('X',b,b[-1]['received_at_ms'])

    def test_pre_signal_invalidation_not_reset(self):
        s,b=self.setup();p=plan(s,b,len(b)-1,MODES[1]);altered=deepcopy(b)
        altered[-2]['low']=98.2
        q=plan(s,altered,len(b)-1,MODES[1])
        self.assertTrue(q['invalidated_before_signal'])
        self.assertEqual(p['stop'],q['stop'])
        self.assertEqual(follow(q,self.future(q))['state'],'GEOMETRY_INVALIDATED_BEFORE_SIGNAL')

    def test_after_horizon_cannot_change_result(self):
        s,b=self.setup();p=plan(s,b,len(b)-1,MODES[0]);future=self.future(p)
        a=follow(p,future);extra=dict(future[-1],close_time=future[-1]['close_time']+m.FIVE,high=999)
        self.assertEqual(a,follow(p,future+[extra]))

    def test_arrival_clock_not_only_price_clock_is_validated(self):
        _,bars=self.setup();saved=bars[-1]['received_at_ms']+m.FIVE
        validate_history('X',bars,saved)
        bad=deepcopy(bars);bad[0]['received_at_ms']=saved
        with self.assertRaisesRegex(ValueError,'nonmonotone_receipt'):validate_history('X',bad,saved)
        bad=deepcopy(bars);bad[0].pop('open_time')
        with self.assertRaisesRegex(ValueError,'invalid_public'):validate_history('X',bad,saved)


if __name__=='__main__':unittest.main()

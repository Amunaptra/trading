import unittest
from decimal import Decimal as D
from tools.analyze_successor_failed_breakout_transitions import observe,plan,follow,summarize,original_touch,FIVE,MODES


class FailureTests(unittest.TestCase):
    def fixture(self):
        bars=[dict(open_time=i*FIVE,close_time=(i+1)*FIVE-1,open=D(10),high=D(11),low=D(9),close=D(10)) for i in range(50)]
        bars[12].update(open=D(11),high=D(13),low=D(10),close=D(12))
        bars[13].update(open=D(12),high=D(12),low=D(10),close=D('10.5'))
        c=dict(symbol='X',side='long',route='CLOSED_5M_BREAKOUT',decision_time=bars[11]['close_time'],signal_close_time=bars[12]['close_time'],frozen_level=11,reference=12,stop=10,target=16,paths={'120':'STOP_FIRST'})
        return c,bars

    def test_first_failure_and_geometry(self):
        c,b=self.fixture();e=observe(c,b,12,11)
        self.assertEqual(e['failure_close'],b[13]['close_time']);self.assertEqual(e['side'],'short')
        self.assertEqual(plan(e,MODES[0])['target'],'5.5');self.assertEqual(plan(e,MODES[1])['target'],'9')

    def test_outcome_and_future_independence(self):
        c,b=self.fixture();e=observe(c,b,12,11);c['paths']={'120':'TARGET_FIRST'};b[14]['high']=D(100)
        again=observe(c,b,12,11)
        for k in ('failure_id','failure_close','entry','stop'):self.assertEqual(e[k],again[k])

    def test_wick_only_not_failure(self):
        c,b=self.fixture()
        for r in b[13:25]:r.update(high=D(13),low=D(8),close=D(12))
        self.assertEqual(observe(c,b,12,11)['status'],'NO_FAILURE_WITHIN_BOUND')

    def test_censor_and_gap(self):
        c,b=self.fixture();self.assertEqual(observe(c,b[:13],12,11)['status'],'RIGHT_CENSORED_BEFORE_FAILURE')
        b[13]['close_time']+=1;self.assertEqual(observe(c,b,12,11)['status'],'HISTORY_GAP_BEFORE_FAILURE')

    def test_no_failure_candle_target_lookahead(self):
        c,b=self.fixture();e=observe(c,b,12,11);p=plan(e,MODES[1]);b[13]['low']=D(1)
        b[14].update(open=D('10.5'),high=D(11),low=D(8),close=D(10))
        self.assertEqual(follow(p,b,13)['path_state'],'TARGET_FIRST')
        self.assertEqual(follow(p,b,13)['observed_bars'],1)

    def test_ambiguity_gap_and_variable_reward(self):
        c,b=self.fixture();e=observe(c,b,12,11);p=plan(e,MODES[1]);b[14].update(open=D(10),high=D(14),low=D(8))
        self.assertEqual(follow(p,b,13)['path_state'],'SAME_BAR_BOTH_AMBIGUOUS')
        b[14].update(open=D(8),high=D(10));self.assertEqual(follow(p,b,13)['path_state'],'GAP_TOUCH_NOT_FILL')
        b[14]['open']=D(10);r=follow(p,b,13);self.assertEqual(r['ideal_resolved_r'],'0.6')

    def test_wrong_range_target_and_full_denominator(self):
        c,b=self.fixture();e=observe(c,b,12,11);e['entry']='8';e['stop']='13'
        p=plan(e,MODES[1]);self.assertEqual(p['status'],'ORIGINAL_BASE_TARGET_NOT_FORWARD')
        e['month']='2025-02';e['plans']=[follow(p,b,13)]
        s=summarize([e,dict(status='NO_FAILURE_WITHIN_BOUND',month='2025-02',symbol='X',original_side='long',original_route='CLOSED_5M_BREAKOUT')]);self.assertEqual(sum(s['source_states'].values()),2)

    def test_mirrored_failure(self):
        c,b=self.fixture();c.update(side='short',frozen_level=9,reference=8,stop=10,target=4)
        for r in b:
            old=dict(r);r.update(open=D(20)-old['open'],close=D(20)-old['close'],high=D(20)-old['low'],low=D(20)-old['high'])
        e=observe(c,b,12,11);self.assertEqual(e['side'],'long');self.assertEqual(plan(e,MODES[0])['target'],'14.5')

    def test_original_touch_known_by_failure_not_future(self):
        c,b=self.fixture();e=observe(c,b,12,11)
        self.assertEqual(e['original_touch_by_failure_close']['state'],'STOP_FIRST')
        b[14]['high']=D(100)
        self.assertEqual(observe(c,b,12,11)['original_touch_by_failure_close'],e['original_touch_by_failure_close'])

    def test_original_dual_touch_not_chosen(self):
        c,b=self.fixture();b[13]['high']=D(20)
        self.assertEqual(original_touch(c,b[13:14])['state'],'SAME_BAR_BOTH_AMBIGUOUS')


if __name__=='__main__':unittest.main()

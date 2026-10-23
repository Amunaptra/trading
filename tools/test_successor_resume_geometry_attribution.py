import unittest
from decimal import Decimal as D
from tools.analyze_successor_resume_geometry_attribution import touch,measure,FIVE


class AttributionTests(unittest.TestCase):
    def bar(self,side='long',both=False):
        return dict(close_time=2*FIVE-1,open_time=FIVE,open=100,close=100,
            high=104 if both or side=='short' else 102,
            low=96 if both or side=='long' else 98,symbol='X',timeframe='5m',
            market_environment='binance_usdm_public',closed=True)

    def test_stop_direction_symmetry(self):
        for side,stop,target in [('long',97,103),('short',103,97)]:
            self.assertEqual(touch([self.bar(side)],'X',side,FIVE-1,FIVE,D(stop),D(target),2*FIVE-1)['state'],'STOP_FIRST')

    def test_both_and_visibility_are_not_win(self):
        b=self.bar(both=True)
        self.assertEqual(touch([b],'X','long',FIVE-1,FIVE,D(97),D(103),2*FIVE-1)['state'],'SAME_BAR_BOTH_AMBIGUOUS')
        self.assertEqual(touch([b],'X','long',FIVE-1,FIVE+1,D(97),D(103),2*FIVE-1)['state'],'PRE_VISIBLE_BAR_AMBIGUOUS')

    def test_censored_not_loss(self):
        self.assertEqual(touch([],'X','long',FIVE-1,FIVE,D(97),D(103),2*FIVE-1)['state'],'RIGHT_CENSORED')

    def test_source_identity(self):
        b=self.bar();b['symbol']='Y'
        with self.assertRaisesRegex(ValueError,'source_geometry'):touch([b],'X','long',FIVE-1,FIVE,D(97),D(103),2*FIVE-1)

    def test_same_clock_geometry_can_change_touch_without_new_entry(self):
        b=self.bar();b['low']=98
        self.assertEqual(touch([b],'X','long',FIVE-1,FIVE,D(97),D(103),2*FIVE-1)['state'],'NO_TOUCH')
        self.assertEqual(touch([b],'X','long',FIVE-1,FIVE,D(99),D(103),2*FIVE-1)['state'],'STOP_FIRST')

    def fixture(self):
        event=dict(entry=dict(symbol='X',signal_receipt=dict(close_time=FIVE-1,received_at_ms=FIVE+10)))
        pair=dict(event_id='e',side='long',resume_type='LOCAL_LEVEL_CONTACT_RESUME',delay_minutes=10,
            baseline=dict(reference='100',stop='98',target='104',risk_price='2'),
            resume=dict(reference='102',stop='100',target='106'))
        first=self.bar();first.update(low=99,high=102)
        last=dict(first,close_time=3*FIVE-1,open_time=2*FIVE,close=102,
            received_at_ms=3*FIVE+10,high=103)
        return event,pair,[first,last]

    def test_original_stopped_plan_not_resurrected(self):
        event,pair,history=self.fixture();history[-1]['low']=97
        result=measure(event,pair,history)
        self.assertEqual(result['prior_original_plan']['state'],'STOP_FIRST')
        self.assertNotIn('paths',result)

    def test_original_completed_target_not_reentered(self):
        event,pair,history=self.fixture();history[-1]['high']=105
        result=measure(event,pair,history)
        self.assertEqual(result['prior_original_plan']['state'],'TARGET_FIRST')
        self.assertNotIn('paths',result)

    def test_fixed_levels_later_reference_changes_remaining_payoff(self):
        event,pair,history=self.fixture();result=measure(event,pair,history)
        self.assertEqual(result['status'],'SURVIVING_MATCHED_CLOCK')
        self.assertEqual(D(result['remaining_original_reward_risk']),D('0.5'))
        self.assertEqual(D(result['signed_entry_displacement_original_r']),D('1'))


if __name__=='__main__':unittest.main()

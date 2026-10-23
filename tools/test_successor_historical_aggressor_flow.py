import copy,unittest
from tools.analyze_successor_historical_aggressor_flow import parse,features,summarize


class FlowTests(unittest.TestCase):
    def fixture(self):
        bars=[]
        for i in range(14):
            bars.append(parse(dict(open_time=str(i*300000),close_time=str((i+1)*300000-1),open='10',high='11',low='9',close='10',volume='100',quote_volume='1000',taker_buy_volume='75',taker_buy_quote_volume='750',count='10')))
        candidate=dict(symbol='X',side='long',decision_time=299999,signal_close_time=bars[12]['close_time'],reference=10,route='CLOSED_5M_BREAKOUT',paths={'120':'STOP_FIRST','1440':'TARGET_FIRST'})
        return candidate,bars

    def test_exact_balance_and_mirror(self):
        c,b=self.fixture();f=features(c,b,12);self.assertEqual(set(f.values()),{'0.5'})
        c['side']='short';self.assertEqual(set(features(c,b,12).values()),{'-0.5'})

    def test_future_and_outcome_independent(self):
        c,b=self.fixture();before=features(c,b,12);b[13]['taker_buy_volume']=0;c['paths']={}
        self.assertEqual(before,features(c,b,12))

    def test_zero_undefined(self):
        c,b=self.fixture()
        for k in ('volume','quote_volume','taker_buy_volume','taker_buy_quote_volume'):b[12][k]=0
        self.assertIsNone(features(c,b,12)['signal_base_balance'])

    def test_invalid_total_or_count(self):
        c,b=self.fixture();raw={k:str(v) for k,v in b[0].items()};raw['taker_buy_volume']='101'
        with self.assertRaisesRegex(ValueError,'buy_exceeds_total'):parse(raw)
        raw['taker_buy_volume']='1';raw['count']='1.5'
        with self.assertRaisesRegex(ValueError,'trade_count_invalid'):parse(raw)

    def test_gap_and_wrong_price(self):
        c,b=self.fixture();b[0]['close_time']-=1
        with self.assertRaisesRegex(ValueError,'causal_window_gap'):features(c,b,12)
        c,b=self.fixture();c['reference']=11
        with self.assertRaisesRegex(ValueError,'native_reference_conflict'):features(c,b,12)

    def test_all_states_preserved_without_resolved_denominator(self):
        c,b=self.fixture();r=dict(c,features=features(c,b,12),month='2025-02',first_eligible_per_hour_side=True)
        other=copy.deepcopy(r);other['paths']['120']='NO_TOUCH';other['first_eligible_per_hour_side']=False
        s=summarize([r,other]);g=next(g for g in s['groups'] if g['population']=='all_observations' and g['scope']=='overall' and g['feature']=='signal_base_balance' and g['minutes']==120)
        self.assertEqual(g['counts'],{'STOP_FIRST':1,'NO_TOUCH':1})


if __name__=='__main__':unittest.main()

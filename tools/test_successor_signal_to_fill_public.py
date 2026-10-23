import unittest
from tools.collect_successor_signal_to_fill_public import classify


class SignalToFillTests(unittest.TestCase):
    def check(self,trades,side='long'):
        return classify(trades,start=1000,end=2000,side=side,level='100')

    def trade(self,i,price,time=None):
        return dict(a=i,p=str(price),q='1',T=1000+i if time is None else time)

    def test_empty_is_unknown(self):
        self.assertEqual(self.check([])['assessment'],'UNKNOWN')

    def test_observation_is_not_erased_by_recovery(self):
        result=self.check([self.trade(1,101),self.trade(2,99),self.trade(3,102)])
        self.assertEqual(result['first_inside_ms'],1002)
        self.assertFalse(result['latest_trade_inside'])

    def test_short_is_mirrored(self):
        self.assertTrue(self.check([self.trade(1,99),self.trade(2,101)],'short')['latest_trade_inside'])

    def test_equality_is_contact(self):
        self.assertTrue(self.check([self.trade(1,100)])['latest_trade_inside'])

    def test_no_cross_does_not_assert_continuous_path(self):
        result=self.check([self.trade(1,101)])
        self.assertEqual(result['assessment'],'NOT_OBSERVED_IN_RETURNED_TRADES')
        self.assertEqual(result['tail_gap_to_recorded_fill_ms'],999)
        self.assertFalse(result['causal_latency_effect_proved'])

    def test_saturated_is_unknown(self):
        self.assertEqual(self.check([self.trade(i,101) for i in range(1000)])['assessment'],'UNKNOWN')

    def test_wrong_clock_or_duplicate_rejected(self):
        for rows in ([self.trade(1,99,time=999)],[self.trade(1,99),self.trade(1,98)]):
            with self.assertRaises(ValueError):self.check(rows)

    def test_bad_price_rejected(self):
        with self.assertRaises(ValueError):self.check([self.trade(1,'NaN')])


if __name__=='__main__':unittest.main()

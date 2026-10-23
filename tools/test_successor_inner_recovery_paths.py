import unittest
from decimal import Decimal as D
from tools.analyze_successor_inner_recovery_paths import follow,FIVE,DAY


def bar(n,op=100,hi=100.1,lo=99.9,close=100):
    return dict(open_time=n*FIVE,close_time=(n+1)*FIVE-1,open=op,high=hi,low=lo,close=close)


class PathTests(unittest.TestCase):
    def test_own_target_not_forced_2r_both_sides(self):
        long=[bar(1),bar(2,hi=100.6,close=100.5)]
        short=[dict(r,open=220-r['open'],high=220-r['low'],low=220-r['high'],close=220-r['close']) for r in long]
        for side,entry,stop,target,rows in [('long',100,99,100.5,long),('short',120,121,119.5,short)]:
            r=follow(side,entry,stop,target,FIVE-1,FIVE+100,rows)
            self.assertEqual('TARGET_FIRST',r['state']);self.assertEqual(D('.5'),D(r['gross_target_r']))

    def test_previsible_first_bar_not_called_profit(self):
        r=follow('long',100,99,100.5,FIVE-1,FIVE+100,[bar(1,hi=100.6)])
        self.assertEqual('PRE_VISIBLE_TOUCH_UNKNOWN_CLOCK',r['state']);self.assertFalse(r['known_price_payoff'])

    def test_both_touches_and_open_gap_unknown(self):
        for raw,state in [(bar(2,hi=101,lo=98),'SAME_BAR_BOTH_UNKNOWN'),
                          (bar(2,op=100.7,hi=100.8,lo=100.6,close=100.7),'OPEN_GAP_TOUCH_NOT_FILL')]:
            r=follow('long',100,99,100.5,FIVE-1,FIVE+100,[bar(1),raw])
            self.assertEqual(state,r['state']);self.assertIsNone(r['stress_net_r'])

    def test_censor_gap_and_full_horizon_mark_separate(self):
        args=('long',100,99,100.5,FIVE-1,FIVE+100)
        self.assertEqual('RIGHT_CENSORED',follow(*args,[bar(1)])['state'])
        self.assertEqual('UNKNOWN_FORWARD_GAP',follow(*args,[bar(2)])['state'])
        r=follow(*args,[bar(i) for i in range(1,289)])
        self.assertEqual('HORIZON_PRICE_MARK_NOT_FILL',r['state']);self.assertEqual(D('-.001'),D(r['stress_net_fraction']))

    def test_stop_cost_arithmetic_and_original_geometry(self):
        r=follow('long',100,99,100.5,FIVE-1,FIVE+100,[bar(1),bar(2,hi=100.1,lo=98.8,close=99)])
        self.assertEqual('STOP_FIRST',r['state']);self.assertEqual(D('-1'),D(r['gross_r']))
        self.assertEqual(D('-.011'),D(r['stress_net_fraction']));self.assertEqual('100.5',r['target'])

    def test_bad_clock_and_geometry_fail(self):
        with self.assertRaises(ValueError):follow('long',100,101,102,FIVE-1,FIVE+100,[])
        with self.assertRaises(ValueError):follow('long',100,99,102,FIVE-1,FIVE-2,[])


if __name__=='__main__':unittest.main()

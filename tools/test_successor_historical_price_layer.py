import unittest
from tools.analyze_successor_historical_price_layer import pivots,projection,path_states,FIVE,HOUR
from research_lab.cpc_successor_v1.barrier_inventory_v2 import build_inventory


class HistoricalPriceTests(unittest.TestCase):
    def hourly(self,n):
        return [dict(open_time=i*HOUR,close_time=(i+1)*HOUR-1,open=100,close=100,
            high=101+(i%7),low=99-(i%5)) for i in range(n)]

    def test_projection_exact_native_ties_and_expiry_both_sides(self):
        bars=self.hourly(740)
        for side in ('long','short'):
            pp=pivots(bars,side)
            for j in (719,720,739):
                full=build_inventory(bars[:j+1],bars[j]['close_time'],side)
                self.assertEqual([(r['price'],r['confirmed_at_ms']) for r in full],
                    [(r['price'],r['confirmed_at_ms']) for r in projection(pp,j)])

    def test_future_cannot_confirm_earlier_pivot(self):
        bars=self.hourly(20)
        for side in ('long','short'):
            a=projection(pivots(bars[:10],side),9)
            b=projection(pivots(bars,side),9)
            self.assertEqual(a,b)

    def fixture(self,side):
        bars=[dict(close_time=(i+1)*FIVE-1,open=100,close=100,high=100.5,low=99.5) for i in range(4)]
        window=dict(side=side,signal_reference=100,stop_price=99 if side=='long' else 101,
            target_price=102 if side=='long' else 98)
        return bars,window

    def test_stop_symmetry(self):
        for side in ('long','short'):
            bars,w=self.fixture(side);bars[1].update(low=98.9 if side=='long' else 99.5,high=101.1 if side=='short' else 100.5)
            self.assertEqual(path_states(bars,0,w)['15'],'STOP_FIRST')

    def test_dual_touch_unknown_and_right_censor_not_loss(self):
        bars,w=self.fixture('long');bars[1].update(low=98,high=103)
        self.assertEqual(path_states(bars,0,w)['15'],'SAME_BAR_BOTH_AMBIGUOUS')
        bars,w=self.fixture('long')
        self.assertEqual(path_states(bars,0,w)['15'],'NO_TOUCH')
        self.assertEqual(path_states(bars,0,w)['60'],'RIGHT_CENSORED')


if __name__=='__main__':unittest.main()

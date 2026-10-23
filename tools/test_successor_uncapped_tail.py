import unittest
from tools.analyze_successor_uncapped_tail import policy_path, summarize


class TailTest(unittest.TestCase):
    def fixture(self, side='long'):
        row=dict(side=side,reference=100,stop=90 if side=='long' else 110,
                 target=120 if side=='long' else 80,signal_close_time=299999)
        bars=[dict(close_time=299999+i*300000,open=100,high=101,low=99,close=100) for i in range(289)]
        return bars,row

    def test_tail_and_horizon(self):
        bars,row=self.fixture(); bars[1].update(high=121,close=120)
        bars[-1].update(open=130,high=150,low=129,close=150)
        self.assertEqual(policy_path(bars,0,row,True)['r'],'2')
        self.assertEqual(policy_path(bars,0,row,False)['r'],'5')

    def test_stop_both_sides(self):
        for side in ('long','short'):
            bars,row=self.fixture(side)
            bars[1].update(low=89 if side=='long' else 99,high=111 if side=='short' else 101)
            self.assertEqual(policy_path(bars,0,row,False)['r'],'-1')

    def test_dual_not_paired(self):
        bars,row=self.fixture(); bars[1].update(high=121,low=89)
        capped=policy_path(bars,0,row,True); uncapped=policy_path(bars,0,row,False)
        self.assertIsNone(capped['r']); self.assertEqual(uncapped['r'],'-1')
        self.assertEqual(summarize([dict(capped=capped,uncapped=uncapped)])['common_known'],0)

    def test_gap_unknown(self):
        bars,row=self.fixture();bars[1].update(open=89,low=88)
        self.assertIsNone(policy_path(bars,0,row,False)['r'])
        bars,row=self.fixture();bars[1].update(open=121,high=122)
        self.assertIsNone(policy_path(bars,0,row,True)['r'])
        self.assertEqual(policy_path(bars,0,row,False)['state'],'HORIZON_MARK')

    def test_censor_and_clock(self):
        bars,row=self.fixture()
        self.assertEqual(policy_path(bars[:288],0,row,False)['state'],'RIGHT_CENSORED')
        bars[2]['close_time']+=1
        with self.assertRaises(ValueError): policy_path(bars,0,row,False)

    def test_partial_entry_and_no_touch(self):
        bars,row=self.fixture();bars[0].update(low=1,high=1000)
        self.assertEqual(policy_path(bars,0,row,True)['r'],'0')
        self.assertEqual(policy_path(bars,0,row,False)['r'],'0')


if __name__=='__main__': unittest.main()

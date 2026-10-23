import copy,unittest
from research_lab.cpc_successor_v1.entry_displacement_v3 import measure_displacement,FIVE

class IndependentDisplacementTests(unittest.TestCase):
    def fixture(self,side='long'):
        base=[dict(open_time=i*FIVE,close_time=(i+1)*FIVE-1,received_at_ms=(i+1)*FIVE,
                   open=100,high=101,low=99,close=100) for i in range(12)]
        return dict(side=side,entry=103 if side=='long' else 97,frozen_level=101 if side=='long' else 99,
                    base_bars=base,base_close_time=12*FIVE-1,signal_close_time=13*FIVE-1,as_of_ms=13*FIVE)
    def test_both_sides_physical_scale(self):
        for side in ('long','short'):
            r=measure_displacement(**self.fixture(side))
            self.assertEqual(r['quality'],'OBSERVED')
            self.assertEqual(r['displacement_in_base_widths'],'1')
            self.assertEqual(r['displacement_in_base_mean_ranges'],'1')
            self.assertFalse(r['risk_inputs_consumed'])
            self.assertEqual(r['impulse_freshness'],'NOT_IDENTIFIED')
    def test_large_move_is_not_normalized_by_its_own_range(self):
        args=self.fixture();small=measure_displacement(**args)
        args['entry']=201;large=measure_displacement(**args)
        self.assertEqual(large['displacement_in_base_mean_ranges'],'50')
        self.assertEqual(small['pretrigger_mean_candle_range'],large['pretrigger_mean_candle_range'])
    def test_future_receipt_unavailable(self):
        args=self.fixture();args['base_bars'][0]['received_at_ms']=args['as_of_ms']+1
        self.assertEqual(measure_displacement(**args)['quality'],'UNAVAILABLE')
    def test_missing_and_mutation(self):
        args=self.fixture();saved=copy.deepcopy(args)
        measure_displacement(**args);self.assertEqual(args,saved)
        args['base_bars'].pop()
        self.assertEqual(measure_displacement(**args)['quality'],'UNAVAILABLE')
    def test_wrong_level_and_future_base(self):
        args=self.fixture();args['frozen_level']=100
        self.assertEqual(measure_displacement(**args)['quality'],'UNAVAILABLE')
        args=self.fixture();args['base_close_time']=args['signal_close_time']
        self.assertEqual(measure_displacement(**args)['quality'],'UNAVAILABLE')

if __name__=='__main__':unittest.main()

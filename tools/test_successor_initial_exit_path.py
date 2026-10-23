import unittest
from tools.analyze_successor_initial_exit_path import first_touch


class FirstTouchTest(unittest.TestCase):
    def fixture(self,side='long'):
        row=dict(candidate='c',symbol='X',side=side,outcome='profit_lock',actual_entry='100',
            entry_ms=0,exit_ms=30_000,interval_ms=60_000,market_environment='binance_futures_demo',
            ok=True,complete_grid=True,net='1',bars=[dict(open_time=i*60_000,close_time=(i+1)*60_000-1,
                open='100',high='101',low='99',close='100') for i in range(16)])
        geo=dict(candidate='c',symbol='X',side=side,outcome='profit_lock',filled_entry='100',
            emitted_stop='98' if side=='long' else '102',emitted_target='104' if side=='long' else '96')
        return row,geo

    def test_target_and_stop_order_both_sides(self):
        for side in ('long','short'):
            row,geo=self.fixture(side)
            row['bars'][1]['high' if side=='long' else 'low']=geo['emitted_target']
            row['bars'][2]['low' if side=='long' else 'high']=geo['emitted_stop']
            r=first_touch(row,geo,15)
            self.assertEqual(r['state'],'TARGET_FIRST');self.assertIs(r['touch_after_actual_exit'],True)

    def test_both_unknown(self):
        row,geo=self.fixture();row['bars'][1].update(high='104',low='98')
        self.assertEqual(first_touch(row,geo,15)['state'],'SAME_BAR_BOTH_AMBIGUOUS')

    def test_entry_partial_cannot_infer_order(self):
        row,geo=self.fixture();row['entry_ms']=10_000;row['bars'][0]['high']='104'
        self.assertEqual(first_touch(row,geo,15)['state'],'ENTRY_PARTIAL_AMBIGUOUS')

    def test_right_censor_not_no_touch(self):
        row,geo=self.fixture();row['bars']=row['bars'][:2]
        self.assertEqual(first_touch(row,geo,15)['state'],'RIGHT_CENSORED')

    def test_horizon_partial_not_target(self):
        row,geo=self.fixture();row['entry_ms']=10_000;row['bars'][15]['high']='104'
        self.assertEqual(first_touch(row,geo,15)['state'],'HORIZON_PARTIAL_AMBIGUOUS')

    def test_gap_and_wrong_owner_fail(self):
        row,geo=self.fixture();row['bars'].pop(1)
        with self.assertRaises(ValueError):first_touch(row,geo,15)
        row,geo=self.fixture();geo['symbol']='Y'
        with self.assertRaises(ValueError):first_touch(row,geo,15)


if __name__=='__main__':unittest.main()

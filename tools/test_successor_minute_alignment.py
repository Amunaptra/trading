from decimal import Decimal as D
import unittest
from unittest.mock import patch
from pathlib import Path
from tools.verify_successor_minute_archives import compare_block,verify_month


def fixture():
    minutes=[dict(open_time=i*60000,close_time=(i+1)*60000-1,open=D(100+i),high=D(102+i),
        low=D(99+i),close=D(101+i),count=1,volume=D(2),quote_volume=D(3),taker_buy_volume=D(1),taker_buy_quote_volume=D(2)) for i in range(5)]
    five=dict(open_time=0,close_time=299999,open=D(100),high=D(106),low=D(99),close=D(105),count=5,
        volume=D(10),quote_volume=D(15),taker_buy_volume=D(5),taker_buy_quote_volume=D(10))
    return minutes,five


class MinuteAlignmentTests(unittest.TestCase):
    def test_exact_price_and_count_aggregation(self):
        m,f=fixture();self.assertTrue(all(v==0 for v in compare_block(m,f,0).values()))

    def test_missing_or_future_grid_rejected(self):
        m,f=fixture()
        with self.assertRaisesRegex(ValueError,'missing'):compare_block(m[:-1],f,0)
        m[-1]['close_time']+=1
        with self.assertRaisesRegex(ValueError,'grid'):compare_block(m,f,0)

    def test_bad_price_or_trade_count_not_tolerated(self):
        m,f=fixture();f['high']+=D('0.00000001')
        with self.assertRaisesRegex(ValueError,'ohlc'):compare_block(m,f,0)
        m,f=fixture();f['count']=4
        with self.assertRaisesRegex(ValueError,'count'):compare_block(m,f,0)

    def test_amount_difference_recorded_not_faked_exact(self):
        m,f=fixture();f['quote_volume']+=D('0.00000001')
        self.assertEqual(compare_block(m,f,0)['quote_volume'],D('-0.00000001'))

    def test_multiple_same_field_conflicts_counted_without_masking(self):
        m,f=fixture();f['open']+=D('0.01')
        later=[dict(x,open_time=x['open_time']+300000,close_time=x['close_time']+300000) for x in m]
        other=dict(f,open_time=300000,close_time=599999)
        def mocked_rows(path):return iter(m+later if path.name=='one' else [f,other])
        with patch('tools.verify_successor_minute_archives.rows',side_effect=mocked_rows),patch(
                'tools.verify_successor_minute_archives.month_bounds',return_value=(0,600000)):
            r=verify_month(Path('one'),Path('five'),'test')
        self.assertEqual(r['changed_fields'],{'open':2})
        self.assertEqual(r['conflict_groups'],2)
        self.assertFalse(r['all_price_and_trade_counts_exact'])


if __name__=='__main__':unittest.main()

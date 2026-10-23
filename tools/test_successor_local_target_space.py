import unittest
from tools.analyze_successor_local_target_space import local_inventory,measure


def bar(i,h=101,l=99,c=100):
    return dict(close_time=(i+1)*300000-1,open=100,high=h,low=l,close=c)


class LocalTargetTests(unittest.TestCase):
    def test_pivot_cannot_use_future_right_confirmation(self):
        rows=[bar(i,h=103 if i==3 else 101) for i in range(8)]
        self.assertFalse(any(p['price']==103 for p in local_inventory(rows,side='long',cutoff=rows[4]['close_time'])))
        self.assertTrue(any(p['price']==103 for p in local_inventory(rows,side='long',cutoff=rows[5]['close_time'])))

    def test_short_pivot_and_closed_breach_roles(self):
        rows=[bar(i,l=97 if i==3 else 99) for i in range(8)]
        pivot=next(p for p in local_inventory(rows,side='short',cutoff=rows[-1]['close_time']) if p['price']==97)
        self.assertEqual('UNBROKEN_SINCE_CONFIRMATION',pivot['role'])
        rows.append(dict(close_time=9*300000-1,open=100,high=101,low=95,close=96))
        pivot=next(p for p in local_inventory(rows,side='short',cutoff=rows[-1]['close_time']) if p['price']==97)
        self.assertEqual('CROSSED_STILL_BEYOND',pivot['role'])

    def test_gap_duplicate_and_bad_geometry_rejected(self):
        rows=[bar(i) for i in range(8)]
        for bad in (rows[:3]+rows[4:],rows+[rows[-1]],rows[:-1]+[bar(7,h=98)]):
            with self.assertRaises(ValueError):local_inventory(bad,side='long',cutoff=rows[-1]['close_time'])

    def test_nearest_obstacle_is_not_infinite_room_or_automatic_rejection(self):
        rows=[bar(i,h=103 if i==3 else 101) for i in range(8)]
        pattern=dict(signal_close_time=rows[-1]['close_time'],signal_reference=100,stop_price=99,
            target_price=104,remaining_target_space_r=4,route='CLOSED_5M_BREAKOUT')
        row=dict(candidate='fixture',symbol='TESTUSDT',side='long',outcome='stop',net='-1',
            pattern=pattern,causal_pre_bars=rows,conflicting_close_times=[])
        result=measure(row)
        self.assertTrue(result['target_has_local_obstacle'])
        self.assertNotIn('eligible_for_execution',result)
        row['pattern']={**pattern,'signal_reference':104,'stop_price':103,'target_price':106}
        result=measure(row)
        self.assertIsNone(result['local_room_r'])


if __name__=='__main__':unittest.main()

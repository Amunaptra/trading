from copy import deepcopy
from decimal import Decimal as D
import unittest
from tools.analyze_successor_minute_timing import Bar,aggregate,geometry,minute_entry,controlled_wait,path,stop_at,MINUTE

POLICY=dict(gross_target_r=2.,max_entry_extension_r=1.,min_remaining_target_space_r=2.25)


def bar(i,o=100,h=101,l=99,c=100):
    return Bar(i*MINUTE,(i+1)*MINUTE-1,*map(lambda x:D(str(x)),(o,h,l,c)),D(1))


class MinuteTimingTests(unittest.TestCase):
    def fixture(self):
        bars=[bar(i) for i in range(25)]
        bars[15]=bar(15,100,103,100,102)
        return bars,aggregate(bars,5)

    def test_future_parent_low_cannot_change_early_stop(self):
        b,f=self.fixture();p,_=minute_entry(b,f,14,101,[dict(price=120)],POLICY,'long')
        changed=deepcopy(f);changed[3]['low']=1.
        q,_=minute_entry(b,changed,14,101,[dict(price=120)],POLICY,'long')
        self.assertEqual(p,q);self.assertEqual(p['stop'],'99.0')
        self.assertEqual(p['index'],15)

    def test_equal_close_parent_is_available_not_a_future_bar(self):
        b,f=self.fixture();f[3]['low']=98.
        self.assertEqual(stop_at(18,f,'long'),99.)
        self.assertEqual(stop_at(19,f,'long'),98.)

    def test_wait_same_stop_and_no_five_confirmation_not_selected_away(self):
        b,f=self.fixture();p,_=minute_entry(b,f,14,101,[dict(price=120)],POLICY,'long')
        waited,state=controlled_wait(p,b,101,[dict(price=120)],POLICY,'long')
        self.assertIsNone(waited);self.assertEqual(state['state'],'LEVEL_NOT_HELD')
        b[19]=bar(19,102,104,101,103)
        waited,state=controlled_wait(p,b,101,[dict(price=120)],POLICY,'long')
        self.assertEqual(waited['stop'],p['stop']);self.assertEqual(waited['entry'],'103')
        self.assertEqual(waited['index'],19)

    def test_exact_decimal_two_r_and_side_mirror(self):
        p,_=geometry('100','99','99.5',[dict(price=104)],POLICY,'long')
        self.assertEqual(D(p['target']),D(102))
        q,_=geometry('100','101','100.5',[dict(price=96)],POLICY,'short')
        self.assertEqual(D(q['target']),D(98))

    def test_price_path_dual_and_gap_are_unknown_not_winning_fills(self):
        p,_=geometry(100,99,99.5,[dict(price=104)],POLICY,'long');p.update(index=0,signal_close=59999)
        b=[bar(0),bar(1,100,103,98,100)]
        self.assertEqual(path(p,b)['state'],'SAME_MINUTE_BOTH_UNKNOWN')
        b[1]=bar(1,103,104,100,103)
        self.assertEqual(path(p,b)['state'],'OPEN_GAP_UNKNOWN')
        self.assertIsNone(path(p,b)['stress_bp'])

    def test_stop_target_and_missing_horizon_retained(self):
        p,_=geometry(100,99,99.5,[dict(price=104)],POLICY,'long');p.update(index=0,signal_close=59999)
        b=[bar(0),bar(1,100,103,100,102)]
        self.assertEqual(path(p,b)['state'],'TARGET_FIRST')
        self.assertEqual(path(p,b)['stress_bp'],190.)
        b[1]=bar(1,100,101,98,99)
        self.assertEqual(path(p,b)['state'],'STOP_FIRST')
        self.assertEqual(path(p,b)['stress_bp'],-110.)
        self.assertEqual(path(p,[bar(0)])['state'],'RIGHT_CENSORED')

    def test_future_or_gapped_clock_not_accepted(self):
        p,_=geometry(100,99,99.5,[dict(price=104)],POLICY,'long');p.update(index=0,signal_close=59999)
        with self.assertRaisesRegex(ValueError,'gap'):path(p,[bar(0),bar(2)])
        p['signal_close']=1
        with self.assertRaisesRegex(ValueError,'entry_clock'):path(p,[bar(0)])


if __name__=='__main__':unittest.main()

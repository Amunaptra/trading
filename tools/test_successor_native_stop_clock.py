import unittest
from copy import deepcopy
from datetime import datetime,timezone
from tools.audit_successor_native_stop_clock import measure,FIVE


class NativeStopTests(unittest.TestCase):
    def fixture(self,side='long'):
        at=3*FIVE-1;fill=at+5000;known=at+1000
        rows=[dict(close_time=at-(2-i)*FIVE,open=100,high=101,low=99,close=100,received_at_ms=known) for i in range(3)]
        stop='99' if side=='long' else '101'
        r=dict(candidate='c',symbol='X',side=side,outcome='stop',net='-1',opened_at=datetime.fromtimestamp(fill/1000,timezone.utc).isoformat(),
               pattern=dict(signal_close_time=at,as_of_ms=known,signal_reference=100,stop_price=float(stop)),causal_pre_bars=rows,conflicting_close_times=[])
        minute=(known//60000)*60000
        path=dict(candidate='c',symbol='X',side=side,market_environment='binance_futures_demo',http_status=200,ok=True,
                  interval_ms=60000,complete_grid=True,entry_ms=fill,actual_entry='100',original_stop=stop,
                  bars=[dict(open_time=minute,close_time=minute+59999,open='100',high='100.5',low='99.5',close='100')])
        return r,path

    def test_native_geometry_and_safe_fill_both_sides(self):
        for side in ('long','short'):
            r,p=self.fixture(side);x=measure(r,p)
            self.assertTrue(x['stop_matches_three_bar_extreme']);self.assertTrue(x['actual_fill_safe_side'])
            self.assertEqual(x['prefill_state'],'NO_MARK_STOP_TOUCH_IN_COVERING_MINUTES')

    def test_partial_minute_touch_cannot_be_assigned_before_fill(self):
        r,p=self.fixture();p['bars'][0]['low']='98'
        self.assertEqual(measure(r,p)['prefill_state'],'PARTIAL_MINUTE_TOUCH_TIMING_UNKNOWN')

    def test_historical_touch_is_not_post_creation_stop_failure(self):
        r,_=self.fixture();x=measure(r)
        self.assertTrue(x['precreation_wicks_are_not_post_creation_invalidation'])
        self.assertEqual(x['prefill_state'],'DEMO_MARK_PATH_NOT_AVAILABLE')

    def test_complete_prefill_minute_can_prove_a_touch(self):
        r,p=self.fixture();first=p['bars'][0]['open_time'];fill=first+125000
        p['entry_ms']=fill;r['opened_at']=datetime.fromtimestamp(fill/1000,timezone.utc).isoformat()
        template=deepcopy(p['bars'][0])
        p['bars']=[dict(template,open_time=first+i*60000,close_time=first+(i+1)*60000-1) for i in range(3)]
        p['bars'][1]['low']='98'
        self.assertEqual(measure(r,p)['prefill_state'],'DEFINITE_PREFILL_MARK_STOP_TOUCH')

    def test_native_stop_mismatch_is_reported_not_normalized(self):
        r,p=self.fixture();r['pattern']['stop_price']=98.9
        self.assertFalse(measure(r,p)['stop_matches_three_bar_extreme'])

    def test_future_conflict_gap_and_misjoined_market_are_rejected(self):
        r,p=self.fixture()
        for kind in ('future','conflict','gap','market'):
            a,b=deepcopy(r),deepcopy(p)
            if kind=='future':a['causal_pre_bars'][0]['received_at_ms']+=1
            elif kind=='conflict':a['conflicting_close_times']=[a['causal_pre_bars'][0]['close_time']]
            elif kind=='gap':a['causal_pre_bars'].pop(0)
            else:b['market_environment']='binance_usdm_public'
            with self.assertRaises(ValueError):measure(a,b)


if __name__=='__main__':unittest.main()

import copy
import unittest
from tools.analyze_successor_joint_participation import context_hour,identity,pressure,join


class JointTests(unittest.TestCase):
    def raw(self,**change):
        return dict(volume='10',quote_volume='1000',taker_buy_base='6',taker_buy_quote='600',
                    trade_count=10,close_time=3599999,received_at_ms=3600100,**change)

    def test_native_hour_boundary_is_not_backfilled_at_simultaneous_close(self):
        self.assertEqual(3599999,context_hour(3899999))
        self.assertEqual(-1,context_hour(3599999))

    def test_flow_side_signs_and_future_receipt_fail(self):
        for side,sign in (('long','ALIGNED'),('short','OPPOSED')):
            self.assertEqual(sign,pressure(self.raw(),side=side,as_of=3900000,hourly_close=3599999)['sign'])
        raw=self.raw();raw['received_at_ms']=4000000
        with self.assertRaisesRegex(ValueError,'clock'):pressure(raw,side='long',as_of=3900000,hourly_close=3599999)

    def test_missing_and_zero_trades_are_not_balanced_pressure(self):
        self.assertEqual('MISSING',pressure(None,side='long',as_of=3900000,hourly_close=3599999)['state'])
        raw=self.raw();raw.update(volume='0',quote_volume='0',taker_buy_base='0',taker_buy_quote='0',trade_count=0)
        measured=pressure(raw,side='long',as_of=3900000,hourly_close=3599999)
        self.assertEqual('NO_RECORDED_TRADES',measured['state']);self.assertEqual('UNKNOWN',measured['sign'])

    def test_all_original_identity_unknown_price_and_waiting_retained(self):
        versions={'version':'a'};path={'quality':'UNKNOWN'}
        c=dict(candidate_id='abc',versions=versions,symbol='AAAUSDT',side='long',close_time=3899999,
            structural='WAIT_GEOMETRY',path=path,original_geometry={'as_of_ms':3900000})
        r=dict(candidate='abc',versions=versions,symbol='AAAUSDT',side='long',close_time=3899999,
            structural='WAIT_GEOMETRY',price_path=path,oi_sign='BUILDUP',oi={'oi_quantity_change_30m':'0.1'})
        source={'rows':[c]};oi={'rows':[r]};flows={identity(c):dict(selected=self.raw(),conflicts=[])}
        result=join(source,oi,flows)
        self.assertEqual(1,result['denominator']);self.assertEqual(path,result['rows'][0]['price_path'])
        self.assertTrue(all(g['price_unknown']==1 and g['price_known']==0 for g in result['groups']))
        bad=copy.deepcopy(oi);bad['rows'][0]['price_path']={'quality':'COMPLETE_CLOSED_PUBLIC_PATH'}
        with self.assertRaisesRegex(ValueError,'path_changed'):join(source,bad,flows)


if __name__=='__main__':unittest.main()

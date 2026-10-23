import unittest
from tools.analyze_successor_fresh_price_response import measure


class ResponseTests(unittest.TestCase):
    def price(self):return dict(open=100,high=104,low=99,close=102,close_time=299999)
    def flow(self):return dict(quality='OK',values=dict(quote_volume='1000000',signed_quote_delta='200000'))
    def test_both_side_signs_and_quote_units(self):
        for side,expected in (('long','200.00'),('short','-200.00')):
            result=measure(self.price(),100,self.flow(),side)
            self.assertEqual(expected,result['directional_close_step_bps'])
            self.assertFalse('prediction' in result)

    def test_price_scale_invariant_notional_activity_ratio(self):
        a=measure(self.price(),100,self.flow(),'long')
        p={k:v*10 if k!='close_time' else v for k,v in self.price().items()}
        b=measure(p,1000,self.flow(),'long')
        for k in ('directional_body_bps','close_location_relative_to_side','close_step_bps_per_million_traded_quote'):
            self.assertEqual(a[k],b[k])

    def test_flat_range_and_unknown_flow_are_explicit(self):
        result=measure(dict(open=100,high=100,low=100,close=100,close_time=299999),100,
                       dict(quality='MISSING',values=None),'long')
        self.assertIsNone(result['directional_body_range_fraction'])
        self.assertIsNone(result['aggressor_pressure'])
        self.assertIsNone(result['close_step_bps_per_million_traded_quote'])

    def test_inconsistent_price_or_side_fail(self):
        for side,price in (('bad',self.price()),('long',dict(self.price(),high=98))):
            with self.assertRaises(ValueError):measure(price,100,self.flow(),side)


if __name__=='__main__':unittest.main()

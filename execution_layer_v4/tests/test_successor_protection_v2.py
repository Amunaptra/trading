"""Actual protection builder + simulated exchange enforcing price grid."""
import unittest
from decimal import Decimal
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
from execution_layer_v4.tests.test_successor_v4_intent_v2 import verified_fixture
from execution_layer_v4.src.successor_v4_intent_v2 import build_verified_fill_intent

class ExchangeGrid:
    def __init__(self,tick):self.tick=Decimal(tick);self.orders=[]
    def open_algo_orders(self,symbol):return dict(ok=True,data=self.orders)
    def demo_get(self,path,params):
        matches=[r for r in self.orders if r.get('clientAlgoId')==params.get('clientAlgoId')]
        return dict(ok=True,data=matches[0]) if matches else dict(ok=False,error=dict(code=-2013))
    def submit_algo_order(self,request):
        if Decimal(request['triggerPrice'])%self.tick:
            return dict(ok=False,error=dict(code=-1111))
        self.orders.append(dict(request,algoId=len(self.orders)+1,orderType=request['type'],algoStatus='NEW'))
        return dict(ok=True,data=self.orders[-1])

class ProtectionTests(unittest.TestCase):
    def test_rejected_leg_is_not_verified_and_lost_ack_uses_exchange_proof(self):
        for reject in ('STOP_MARKET','TAKE_PROFIT_MARKET',None):
            args=verified_fixture();intent=build_verified_fill_intent(**args)['intent']
            gateway=DemoGateway.__new__(DemoGateway);gateway.settings={}
            gateway.symbol_ticks={intent['symbol']:'0.01'};gateway.client=ExchangeGrid('0.01')
            original=gateway.client.submit_algo_order
            def submit(request):
                if request['type']==reject:return dict(ok=False,error=dict(code=-2021))
                original(request)
                # Accepted exchange write with lost HTTP response.
                return dict(ok=False,error=dict(code='TIMEOUT'))
            gateway.client.submit_algo_order=submit
            out=gateway.ensure_protection(intent,args['position'])
            self.assertEqual(out['verified'],reject is None)
            if reject:
                self.assertEqual(out['missing_leg'],reject)
                self.assertIn(dict(leg=reject,code=-2021),out['submit_failures'])
            else:
                self.assertEqual(len(gateway.client.orders),2)
                self.assertTrue(gateway.ensure_protection(intent,args['position'])['verified'])
                self.assertEqual(len(gateway.client.orders),2)

    def test_float_noise_and_off_grid_transport_preserve_original_plan(self):
        for side in ('long','short'):
            args=verified_fixture(side);intent=build_verified_fill_intent(**args)['intent']
            intent['source_plan']['stop']='0.43113' if side=='long' else '0.47088'
            intent['source_plan']['initial_stop']=intent['source_plan']['stop']
            intent['source_plan']['tp1']='0.47087999999999997' if side=='long' else '0.43113000000000003'
            gateway=DemoGateway.__new__(DemoGateway);gateway.settings={}
            gateway.symbol_ticks={intent['symbol']:'0.00001'};gateway.client=ExchangeGrid('0.00001')
            expected_target='0.47088' if side=='long' else '0.43113'
            before=dict(intent['source_plan'])
            self.assertTrue(gateway.ensure_protection(intent,args['position'])['verified'])
            self.assertEqual(gateway.client.orders[1]['triggerPrice'],expected_target)
            self.assertEqual(intent['source_plan'],before)
            self.assertTrue(gateway.ensure_protection(intent,args['position'])['verified'])
            self.assertEqual(len(gateway.client.orders),2)
            # Genuine sub-tick plan values round conservatively, not via an
            # invented fill-based target or a wider stop.
            intent['plan_hash']='b'*64;intent['source_plan']['stop']='0.431134' if side=='long' else '0.470886'
            intent['source_plan']['initial_stop']=intent['source_plan']['stop']
            intent['source_plan']['tp1']='0.470886' if side=='long' else '0.431134'
            gateway.client=ExchangeGrid('0.00001')
            self.assertTrue(gateway.ensure_protection(intent,args['position'])['verified'])
            self.assertEqual(gateway.client.orders[0]['triggerPrice'],'0.43114' if side=='long' else '0.47088')
            self.assertEqual(gateway.client.orders[1]['triggerPrice'],'0.47088' if side=='long' else '0.43114')

if __name__=='__main__':unittest.main()

import copy
import re
import unittest
from execution_layer_v4.src.protection_client_ids import protection_client_id
from execution_layer_v4.protect_position_once import protection_plan, algo_request
from execution_layer_v4.profit_lock_mirror_once import managed_algo_kind
from execution_layer_v4.sync_closed_trades_once import expected_algo_ids
from execution_layer_v4.tests.test_successor_protection_v2 import ExchangeGrid
from execution_layer_v4.tests.test_successor_v4_intent_v2 import verified_fixture
from execution_layer_v4.src.successor_v4_intent_v2 import build_verified_fill_intent
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway


class UnicodeProtectionIdentityTests(unittest.TestCase):
    def intent(self, symbol='币安人生USDT', side='short'):
        args=verified_fixture(side)
        intent=build_verified_fill_intent(**args)['intent']
        intent['symbol']=symbol;intent['source_plan']['symbol']=symbol
        return intent,args['position']

    def test_accepted_ascii_ids_byte_identical(self):
        for symbol in ('ETHUSDT','SOLUSDT','SPXUSDT','1000PEPEUSDT'):
            for prefix in ('v4stop','v4tp1','v4tp2'):
                self.assertEqual(protection_client_id(prefix,symbol,'a'*12),f'{prefix}_{symbol}_'+ 'a'*12)

    def test_unicode_distinct_deterministic_bounded(self):
        ids=[protection_client_id('v4stop',s,'a'*12) for s in ('币安人生USDT','哈基米USDT','牛来USDT')]
        self.assertEqual(len(set(ids)),3)
        for value in ids:self.assertRegex(value,r'^[.A-Za-z0-9_:/-]{1,36}$')
        self.assertEqual(ids[0],protection_client_id('v4stop','币安人生USDT','a'*12))
        self.assertNotEqual(ids[0],protection_client_id('v4stop','币安人生USDT','b'*12))

    def test_long_or_custom_identity_stays_safe(self):
        for prefix,symbol,suffix in (('v4stop','X'*40,'a'*12),('非法前缀','币安人生USDT','a'*80)):
            self.assertRegex(protection_client_id(prefix,symbol,suffix),r'^[.A-Za-z0-9_:/-]{1,36}$')

    def test_geometry_and_symbol_not_changed(self):
        intent,_=self.intent();before=copy.deepcopy(intent);plan=protection_plan(intent)
        self.assertEqual(intent,before)
        for name in ('stop_loss','take_profit_1','take_profit_2'):
            self.assertEqual(plan[name]['symbol'],intent['symbol'])
            self.assertRegex(algo_request(dict(plan[name],quantity='1'))['clientAlgoId'],r'^[.A-Za-z0-9_:/-]{1,36}$')

    def test_profit_lock_and_closed_attribution_share_identity(self):
        intent,_=self.intent();plan=protection_plan(intent);ids=expected_algo_ids(intent['symbol'],intent['plan_hash'])
        for name,kind in (('stop_loss','stop'),('take_profit_1','tp1'),('take_profit_2','tp2')):
            row=algo_request(dict(plan[name],quantity='1'))
            self.assertIn(row['clientAlgoId'],ids)
            self.assertEqual(managed_algo_kind(intent['symbol'],row,intent['plan_hash'],'BUY'),kind)

    def test_real_gateway_ascii_exchange_contract_and_recovery(self):
        for side in ('long','short'):
            intent,position=self.intent(side=side)
            gateway=DemoGateway.__new__(DemoGateway);gateway.settings={}
            gateway.symbol_ticks={intent['symbol']:'0.01'};gateway.client=ExchangeGrid('0.01')
            submit=gateway.client.submit_algo_order
            def checked(request):
                if not re.fullmatch(r'[.A-Za-z0-9_:/-]{1,36}',request['clientAlgoId']):
                    return dict(ok=False,error={'code':-1100})
                return submit(request)
            gateway.client.submit_algo_order=checked
            self.assertTrue(gateway.ensure_protection(intent,position)['verified'])
            self.assertTrue(gateway.ensure_protection(intent,position)['verified'])
            self.assertEqual(len(gateway.client.orders),2)


if __name__=='__main__':
    unittest.main()

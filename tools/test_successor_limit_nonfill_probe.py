import copy
from unittest import TestCase
from tools.successor_limit_nonfill_probe import build_request, validate_conditional, validate_child,lookup_supplemental
from tools.test_successor_parallel_demo import batch_passed,validate_nonfill_observation
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock,patch


class LimitNonfillProbeTests(TestCase):
    def test_longer_observation_requires_nonfill_opt_in(self):
        validate_nonfill_observation(True,90);validate_nonfill_observation(False,40)
        with self.assertRaises(ValueError):validate_nonfill_observation(False,90)

    def test_observation_is_bounded_and_not_a_deadline_change(self):
        for seconds in (0,89,91,True):
            with self.assertRaises(ValueError):validate_nonfill_observation(True,seconds)
        validate_nonfill_observation(True,90)
        args=([dict(candidate_id='x')],[dict(candidate_id='x',status='PROTECTED_OPEN',finished_at_ms=315000)],
              [dict(candidate_id='x',result=dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED'))],[],300000,False)
        self.assertFalse(batch_passed(*args,nonfill=True))

    def inputs(self):
        row=dict(state='FILLED',symbol='ETHUSDT',signal_plan=dict(synthetic_test=True),
            entry_order=dict(side='SELL',orderId=123,executedQty='0.039'),verified_protection=[{},{}])
        return row,dict(symbol='ETHUSDT',time=10000,markPrice='2500'),dict(best_bid='2499.9'),'0.01',11000

    def test_short_reduce_only_and_bounded_geometry(self):
        request=build_request(*self.inputs())
        self.assertEqual(request['side'],'BUY');self.assertEqual(request['reduceOnly'],'true')
        self.assertEqual(request['quantity'],'0.039')
        self.assertLess(Decimal(request['price']),Decimal(request['triggerPrice']))
        self.assertLess(Decimal(request['triggerPrice']),Decimal('2499.9'))
        self.assertEqual(request['clientAlgoId'],'v4tp2_qalim_123')

    def test_never_accepts_natural_or_unprotected_or_long(self):
        for change in ('natural','unprotected','long','notfilled'):
            args=list(self.inputs());args[0]=copy.deepcopy(args[0])
            if change=='natural':args[0]['signal_plan']['synthetic_test']=False
            if change=='unprotected':args[0]['verified_protection']=[]
            if change=='long':args[0]['entry_order']['side']='BUY'
            if change=='notfilled':args[0]['state']='RESERVED'
            with self.subTest(change=change),self.assertRaises(ValueError):build_request(*args)

    def test_stale_or_foreign_mark_rejected(self):
        for mark in (dict(symbol='ETHUSDT',time=1,markPrice='2500'),dict(symbol='SOLUSDT',time=10000,markPrice='2500')):
            args=list(self.inputs());args[1]=mark
            with self.assertRaises(ValueError):build_request(*args)

    def test_invalid_prices_rejected(self):
        for value in ('NaN','0','-1'):
            args=list(self.inputs());args[1]=dict(args[1],markPrice=value)
            with self.assertRaises(ValueError):build_request(*args)

    def test_nonfill_one_is_not_other_capacity_acceptance(self):
        args=([dict(candidate_id='x')],[dict(candidate_id='x',status='PROTECTED_OPEN',finished_at_ms=310000)],
              [dict(candidate_id='x',result=dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED'))],[],300000,False)
        self.assertTrue(batch_passed(*args,nonfill=True));self.assertFalse(batch_passed(*args))
        self.assertFalse(batch_passed(*args,nonfill=True,single_limit=True))
        args[1][0]['finished_at_ms']=315000
        self.assertFalse(batch_passed(*args,nonfill=True))

    def owned_orders(self):
        request=build_request(*self.inputs())
        parent=dict(request,orderType=request['type'],algoId=987,actualOrderId=456)
        child=dict(symbol=request['symbol'],side=request['side'],positionSide='BOTH',
                   timeInForce='GTC',type='LIMIT',reduceOnly=True,orderId=456,
                   price=request['price'],origQty=request['quantity'])
        return request,parent,child

    def test_exact_parent_and_child_accept_numeric_formatting(self):
        request,parent,child=self.owned_orders()
        parent['quantity']='0.0390';child['origQty']='0.03900'
        validate_conditional(request,parent);validate_child(request,parent,child)

    def test_foreign_conditional_fields_rejected(self):
        for key,value in dict(symbol='SOLUSDT',side='SELL',positionSide='LONG',
                timeInForce='IOC',workingType='CONTRACT_PRICE',clientAlgoId='foreign',
                orderType='STOP',reduceOnly=False,quantity='0.040',price='1',
                triggerPrice='1',algoId=0).items():
            request,parent,_=self.owned_orders();parent[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                validate_conditional(request,parent)

    def test_foreign_child_cannot_reach_cancel(self):
        for key,value in dict(symbol='SOLUSDT',side='SELL',positionSide='LONG',
                timeInForce='IOC',type='MARKET',reduceOnly=False,orderId=457,
                price='1',origQty='0.040').items():
            request,parent,child=self.owned_orders();child[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                validate_child(request,parent,child)

    def test_missing_or_invalid_numbers_rejected(self):
        for value in (None,'NaN','Infinity','broken'):
            request,parent,child=self.owned_orders();child['origQty']=value
            with self.subTest(value=value),self.assertRaises(ValueError):
                validate_child(request,parent,child)
        request,parent,child=self.owned_orders();parent['actualOrderId']=0
        with self.assertRaises(ValueError):validate_child(request,parent,child)

    def test_foreign_child_stops_generator_before_cancellation(self):
        from tools.successor_limit_nonfill_probe import run
        request,parent,child=self.owned_orders();child['orderId']=457
        row,mark,quote,tick,now=self.inputs();row['candidate_id']='owned'
        client=MagicMock();client.demo_get.return_value=dict(ok=True,data=parent)
        client.submit_algo_order.return_value=dict(ok=True,data=parent)
        consumer=SimpleNamespace(ledger=SimpleNamespace(active=lambda:[row]),
            gateway=SimpleNamespace(client=client,market=lambda s:quote,
                                    symbol_ticks={'ETHUSDT':tick}))
        session=MagicMock();session.__enter__.return_value=session
        session.get.return_value.json.return_value=mark
        observation=dict(trigger_observed=True,algo=dict(ok=True,data=parent),
                         child=dict(ok=True,data=child))
        with patch('tools.successor_writer_namespace.require_manager_namespace'),\
             patch('requests.Session',return_value=session),\
             patch('execution_layer_v4.successor_demo_gateway_v2.milliseconds',return_value=now),\
             patch('tools.test_successor_tp_limit_capability.probe_child',return_value=observation),\
             patch('tools.test_successor_tp_limit_capability.cancel_child') as cancel:
            probe=run(consumer,dict(candidate_id='owned',symbol='ETHUSDT'))
            self.assertTrue(next(probe)['supplemental_write_claimed'])
            with self.assertRaisesRegex(ValueError,'supplemental_exact_child_required'):next(probe)
            cancel.assert_not_called()
        client.submit_algo_order.assert_called_once_with(request)
        client.cancel_algo_order.assert_not_called()

    def test_ack_visibility_lag_repeats_get_by_exact_id_only(self):
        request,parent,_=self.owned_orders();client=MagicMock()
        client.demo_get.side_effect=[dict(ok=False,error=dict(code=-2013)),dict(ok=True,data=parent)]
        at=[1000]
        def sleep(seconds):at[0]+=int(seconds*1000)
        result=lookup_supplemental(client,request,dict(ok=True,data=parent),clock=lambda:at[0],sleep=sleep)
        self.assertTrue(result['ok']);self.assertEqual(client.demo_get.call_count,2)
        for call in client.demo_get.call_args_list:self.assertEqual(call.args,('/fapi/v1/algoOrder',{'algoId':987}))
        client.submit_algo_order.assert_not_called()

    def test_ack_visibility_wait_is_bounded(self):
        request,parent,_=self.owned_orders();client=MagicMock()
        client.demo_get.return_value=dict(ok=False,error=dict(code=-2013));at=[1000]
        def sleep(seconds):at[0]+=int(seconds*1000)
        result=lookup_supplemental(client,request,dict(ok=True,data=parent),clock=lambda:at[0],sleep=sleep)
        self.assertFalse(result['ok']);self.assertEqual(at[0],3000)
        self.assertLessEqual(client.demo_get.call_count,11);client.submit_algo_order.assert_not_called()

    def test_foreign_ack_and_transport_failure_never_repost(self):
        request,parent,_=self.owned_orders();client=MagicMock();parent['symbol']='SOLUSDT'
        with self.assertRaises(ValueError):
            lookup_supplemental(client,request,dict(ok=True,data=parent),clock=lambda:0,sleep=lambda s:None)
        client.demo_get.assert_not_called()
        client.demo_get.return_value=dict(ok=False,error=dict(code='ConnectTimeout'))
        lookup_supplemental(client,request,dict(ok=False),clock=lambda:0,sleep=lambda s:None)
        client.demo_get.assert_called_once();client.submit_algo_order.assert_not_called()

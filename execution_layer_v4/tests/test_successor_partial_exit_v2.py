"""Actual dispatcher/ledger recovery with owned partial-exit evidence."""
import copy
from decimal import Decimal
import unittest
from unittest.mock import Mock

from execution_layer_v4.tests import test_successor_dispatch_v2 as dispatch_fixtures
from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher
from execution_layer_v4.src.successor_exit_execution_v2 import exit_progress
from execution_layer_v4.src.successor_v4_intent_v2 import build_verified_fill_intent
from execution_layer_v4.tests.test_successor_v4_intent_v2 import verified_fixture
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
from execution_layer_v4.protect_position_once import protection_plan,algo_request,fmt
from research_lab.cpc_successor_v1.signal_plan_v2 import digest


class EvidenceGateway(dispatch_fixtures.FakeGateway):
    def __init__(self,binding,side):
        super().__init__(binding,side);self.evidence=[];self.ids=[];self.cleaned=False
    def owned_exit_evidence(self,reservation):
        return dict(orders=copy.deepcopy(self.evidence),owned_order_ids=self.ids[:])
    def cleanup_owned_protection(self,reservation):
        self.cleaned=True
        for order in self.evidence:
            if order['status']=='PARTIALLY_FILLED':order['status']='CANCELED'
        return self.owned_exit_evidence(reservation)
    def emergency_close(self,order,position,*,exit_evidence=None,claim_submit=None,**options):
        if exit_evidence is None and Decimal(position['positionAmt'])!=Decimal(self.order['executedQty']):
            return dict(verified=False)
        return super().emergency_close(order,position,claim_submit=claim_submit,**options)


class PartialExitTests(unittest.TestCase):
    def case(self,side='long'):
        fixture=dispatch_fixtures.DispatcherTests();fixture.addCleanup=lambda callback:self.addCleanup(callback)
        args,ledger,row,unused,clock,dispatcher=fixture.setup_case(side)
        gateway=EvidenceGateway(row['binding'],side);gateway.order['time']=clock[0]
        dispatcher=DemoDispatcher(ledger,gateway,dispatcher.intent_path,lambda:clock[0])
        self.assertEqual(dispatcher.dispatch_reserved(row)['status'],'PROTECTED_OPEN')
        qty=Decimal(gateway.order['executedQty'])
        def order(identity,filled,status='FILLED',original=None):
            return dict(orderId=identity,symbol=row['symbol'],positionSide='BOTH',
                side='SELL' if side=='long' else 'BUY',reduceOnly=True,status=status,
                origQty=str(filled if original is None else original),executedQty=str(filled),updateTime=clock[0]+1)
        return ledger,gateway,clock,dispatcher,qty,order

    def test_partial_then_restart_preserves_intent_and_no_second_entry(self):
        for side in ('long','short'):
            ledger,gateway,clock,dispatcher,qty,order=self.case(side)
            original=copy.deepcopy(ledger.active()[0]['intent'])
            gateway.evidence=[order(91,qty/2,'PARTIALLY_FILLED',qty)];gateway.ids=[91]
            gateway.pos['positionAmt']=str(qty/2*(1 if side=='long' else -1))
            self.assertEqual(dispatcher.recover(ledger.active()[0])['status'],'PROTECTED_OPEN')
            self.assertEqual(ledger.active()[0]['intent'],original)
            self.assertTrue(ledger.active()[0]['exit_progress']['partial_exit'])
            restarted=DemoDispatcher(ledger,gateway,dispatcher.intent_path,lambda:clock[0]+30000)
            self.assertEqual(restarted.recover(ledger.active()[0])['status'],'PROTECTED_OPEN')
            self.assertEqual(gateway.sends,1);self.assertEqual(gateway.exits,0)

    def test_partial_tp_then_stop_requires_cleanup_before_capacity_release(self):
        for side in ('long','short'):
            ledger,gateway,clock,dispatcher,qty,order=self.case(side)
            gateway.evidence=[order(91,qty/2,'PARTIALLY_FILLED',qty),order(92,qty/2)]
            gateway.ids=[91,92];gateway.pos['positionAmt']='0'
            self.assertEqual(dispatcher.recover(ledger.active()[0])['status'],'CLOSED')
            self.assertTrue(gateway.cleaned);self.assertEqual(ledger.active(),[])
            self.assertEqual(gateway.sends,1);self.assertEqual(gateway.exits,0)

    def test_missing_or_unowned_partial_exit_does_not_release_or_claim_close(self):
        for missing in (True,False):
            ledger,gateway,clock,dispatcher,qty,order=self.case()
            gateway.pos['positionAmt']=str(qty/2)
            gateway.evidence=[] if missing else [order(91,qty/2)]
            gateway.ids=[]
            result=dispatcher.recover(ledger.active()[0])
            self.assertFalse(result['emergency_close_verified']);self.assertEqual(gateway.exits,0)
            self.assertEqual(len(ledger.active()),1)

    def test_partial_emergency_exit_only_sends_authenticated_remainder(self):
        entry=dict(symbol='ETHUSDT',side='BUY',orderId=1,time=1000,executedQty='10',avgPrice='100')
        position=dict(symbol='ETHUSDT',positionSide='BOTH',positionAmt='6',entryPrice='100')
        prior=dict(orderId=91,symbol='ETHUSDT',side='SELL',positionSide='BOTH',reduceOnly=True,
            status='CANCELED',origQty='10',executedQty='4',updateTime=2000)
        gateway=DemoGateway.__new__(DemoGateway);gateway.client=Mock()
        gateway.position=Mock(side_effect=[position,dict(position,positionAmt='0')])
        gateway.lookup=Mock(side_effect=[dict(status='NOT_FOUND'),dict(status='FOUND',order=dict(status='FILLED'))])
        claim=Mock(return_value=True)
        result=gateway.emergency_close(entry,position,exit_evidence=dict(orders=[prior],owned_order_ids=[91]),claim_submit=claim)
        self.assertTrue(result['verified']);self.assertEqual(gateway.client.submit_order.call_args.args[0]['quantity'],'6')
        claim.assert_called_once()

    def test_capacity_is_not_released_for_missing_cleanup_or_resting_child(self):
        ledger,gateway,clock,dispatcher,qty,order=self.case()
        gateway.pos['positionAmt']='0'
        witness=dict(orders=[order(91,qty)],owned_order_ids=[91])
        with self.assertRaises(ValueError):ledger.save_closure(candidate_id=ledger.active()[0]['candidate_id'],position=gateway.pos,exit_evidence=witness)
        self.assertEqual(len(ledger.active()),1)

    def test_moved_stop_is_durable_without_overwriting_verified_tp(self):
        from execution_layer_v4.profit_lock_mirror_once import persist_successor_profit_lock_stop
        from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
        for side in ('long','short'):
            ledger,gateway,clock,dispatcher,qty,make_order=self.case(side)
            original=ledger.active()[0];before=copy.deepcopy(original['verified_protection'])
            stop=dict(algoId=98,clientAlgoId='v4pl_owned',symbol=original['symbol'],
                side='SELL' if side=='long' else 'BUY',positionSide='BOTH',reduceOnly=True,
                orderType='STOP_MARKET',algoStatus='NEW',quantity=str(qty),triggerPrice='100')
            # The production helper uses the canonical ledger name; fixture
            # storage is copied only inside this disposable test directory.
            import shutil
            target=ledger.path.parent/'successor_reservations_v2.sqlite3'
            shutil.copy2(ledger.path,target)
            settings=dict(runtime_dir=str(target.parent))
            row=dict(plan_meta=dict(engine='cpc_successor_entry_v2',candidate_id=original['candidate_id'],
                entry_order_id=original['entry_order']['orderId']))
            verification=dict(ok=True,matched_by='clientAlgoId',order=stop)
            persist_successor_profit_lock_stop(settings,row,verification,'v4pl_owned')
            saved=SuccessorReservations(target).active()[0]
            self.assertEqual(saved['verified_protection'],before)
            self.assertIn(98,[r['algoId'] for r in saved['protection_history']])
            with self.assertRaises(ValueError):
                persist_successor_profit_lock_stop(settings,row,dict(verification,matched_by='triggerPrice'),'v4pl_owned')
            row['plan_meta']['entry_order_id']+=1
            with self.assertRaises(ValueError):persist_successor_profit_lock_stop(settings,row,verification,'v4pl_owned')


class FrozenLimitTests(unittest.TestCase):
    def test_frozen_binding_mode_preserves_plan_and_ignores_later_settings(self):
        args=verified_fixture();before=copy.deepcopy(args['signal_plan'])
        args['binding']['protection_spec']['tp_order_type']='TAKE_PROFIT'
        args['binding']['binding_hash']=digest({k:v for k,v in args['binding'].items() if k!='binding_hash'})
        intent=build_verified_fill_intent(**args)['intent']
        self.assertEqual(intent['source_plan']['tp_order_type'],'TAKE_PROFIT')
        self.assertEqual(args['signal_plan'],before)
        self.assertEqual(protection_plan(intent,dict(tp_order_type='TAKE_PROFIT_MARKET'))['take_profit_1']['type'],'TAKE_PROFIT')
        legacy=dict(intent,engine='another_engine')
        self.assertEqual(protection_plan(legacy,{})['take_profit_1']['type'],'TAKE_PROFIT_MARKET')

    def test_activated_nonfill_or_partial_child_does_not_recreate_tp(self):
        for side in ('long','short'):
            for partial in (False,True):
                args=verified_fixture(side);intent=build_verified_fill_intent(**args)['intent']
                intent['source_plan']['tp_order_type']='TAKE_PROFIT'
                plan=protection_plan(intent,{})
                qty=Decimal(intent['quantity']);executed=qty/2 if partial else Decimal(0)
                remaining=qty-executed
                position=dict(args['position'],positionAmt=str(remaining*(1 if side=='long' else -1)))
                def leg(key,identity):
                    r=dict(plan[key],quantity=intent['quantity'],workingType='MARK_PRICE')
                    if key=='take_profit_1':r.update(price=fmt(Decimal(r['stopPrice'])),timeInForce='GTC')
                    return dict(algo_request(r),algoId=identity,orderType=r['type'],algoStatus='NEW')
                stop=leg('stop_loss',1);target=leg('take_profit_1',2)
                target.update(algoStatus='FINISHED',actualOrderId=91)
                child=dict(orderId=91,symbol=intent['symbol'],side=target['side'],positionSide='BOTH',
                    type='LIMIT',reduceOnly=True,timeInForce='GTC',origQty=str(qty),executedQty=str(executed),
                    price=target['price'],avgPrice=target['price'],status='PARTIALLY_FILLED' if partial else 'NEW')
                gateway=DemoGateway.__new__(DemoGateway);gateway.settings={};gateway.symbol_ticks={intent['symbol']:'0.01'}
                gateway.client=Mock();gateway.client.open_algo_orders.return_value=dict(ok=True,data=[stop])
                gateway.client.demo_get.side_effect=lambda path,params:dict(ok=True,data=target if path.endswith('algoOrder') else child)
                result=gateway.ensure_protection(intent,position)
                self.assertTrue(result['verified'],result);gateway.client.submit_algo_order.assert_not_called()
                child['price']=str(Decimal(child['price'])+1)
                self.assertFalse(gateway.ensure_protection(intent,position)['verified'])
                gateway.client.submit_algo_order.assert_not_called()


if __name__=='__main__':unittest.main()

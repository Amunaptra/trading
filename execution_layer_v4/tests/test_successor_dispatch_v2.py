"""Fault-oriented tests of the actual dispatcher, no network or capital."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from execution_layer_v4.tests.test_successor_allocation_v2 import allocation_fixture,account_fixture,LIMITS
from execution_layer_v4.src.successor_allocation_v2 import prepare_allocated_binding
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher,register_intent_once,validate_activation
from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
from research_lab.cpc_successor_v1.signal_plan_v2 import digest


class FakeGateway:
    def __init__(self,binding,side='long'):
        r=binding['entry_request']; self.request=r; self.sends=0; self.exits=0; self.found=False
        self.protected=True; self.unknown=False; self.timeout=False; self.cancelled=False
        self.order=dict(symbol=r['symbol'],clientOrderId=r['newClientOrderId'],side=r['side'],
            type='LIMIT',timeInForce='IOC',positionSide='BOTH',orderId=42,status='FILLED',
            origQty=r['quantity'],executedQty=r['quantity'],avgPrice=r['price'])
        self.pos=dict(symbol=r['symbol'],positionSide='BOTH',entryPrice=r['price'],
            positionAmt=('-' if side=='short' else '')+r['quantity'])
    def lookup(self,r):
        return dict(status='UNKNOWN') if self.unknown else (dict(status='FOUND',order=self.order) if self.found else dict(status='NOT_FOUND'))
    def submit_entry(self,r):
        self.sends+=1; self.found=True
        if self.timeout: raise TimeoutError('lost ACK after exchange accepted')
        return dict(ok=True,data=self.order)
    def position(self,s): return self.pos
    def ensure_protection(self,intent,position):
        return dict(verified=self.protected,orders=[dict(algoId=1),dict(algoId=2)])
    def emergency_close(self,order,position,*,allow_submit=False,claim_submit=None):
        if claim_submit:allow_submit=claim_submit()
        if allow_submit: self.exits+=1
        return dict(verified=allow_submit)
    def cancel_entry(self,r): self.cancelled=True
    def find_exit(self,r): return self.exit_order


class DispatcherTests(unittest.TestCase):
    def test_rejection_receipt_rejects_wrong_request_and_preclaim_clock(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case()
        ledger.claim_submit(candidate_id=r['candidate_id'],signal_plan_hash=r['signal_plan']['plan_hash'],now_ms=clock[0])
        response=dict(ok=False,http_status=400,error=dict(code=-2019))
        wrong=dict(r['binding']['entry_request'],symbol='OTHERUSDT')
        for request,observed in ((wrong,clock[0]),(r['binding']['entry_request'],clock[0]-1)):
            with self.assertRaises(ValueError):
                ledger.record_definitive_entry_rejection(candidate_id=r['candidate_id'],
                    request=request,response=response,observed_at_ms=observed)
        self.assertNotIn('definitive_entry_rejection',ledger.active()[0])

    def test_missing_durable_rejection_or_foreign_position_cannot_release(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case()
        ledger.claim_submit(candidate_id=r['candidate_id'],signal_plan_hash=r['signal_plan']['plan_hash'],now_ms=clock[0])
        for position in (dict(symbol=r['symbol'],positionSide='BOTH',positionAmt='0'),
                         dict(symbol='OTHERUSDT',positionSide='BOTH',positionAmt='0')):
            with self.assertRaises(ValueError):
                ledger.reconcile_definitive_entry_rejection(candidate_id=r['candidate_id'],position=position)
        self.assertEqual(len(ledger.active()),1)

    def test_explicit_margin_rejection_is_durable_terminal_no_resubmit(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case()
        def reject(request):
            gateway.sends+=1
            return dict(ok=False,http_status=400,error=dict(code=-2019,msg='private text'))
        gateway.submit_entry=reject;gateway.pos['positionAmt']='0'
        result=dispatcher.dispatch_reserved(r)
        self.assertEqual(result['status'],'TERMINAL_REJECTED')
        self.assertEqual(ledger.active(),[])
        claim=ledger.claim_submit(candidate_id=r['candidate_id'],
            signal_plan_hash=r['signal_plan']['plan_hash'],now_ms=clock[0])
        self.assertFalse(claim['first_attempt']);self.assertEqual(gateway.sends,1)

    def test_ambiguous_write_responses_never_release_on_not_found(self):
        for response in (dict(ok=False,http_status=503,error=dict(code=-2019)),
                         dict(ok=False,http_status=None,error=dict(code='ReadTimeout')),
                         dict(ok=False,http_status=400,error=dict(code=-1007)),
                         dict(ok=False,http_status=400,error=dict(code='-2019'))):
            args,ledger,r,gateway,clock,dispatcher=self.setup_case()
            gateway.submit_entry=lambda request,response=response:response
            gateway.pos['positionAmt']='0'
            self.assertEqual(dispatcher.dispatch_reserved(r)['status'],'OUTCOME_UNKNOWN_NO_RESUBMIT')
            self.assertEqual(len(ledger.active()),1)

    def test_definitive_rejection_survives_restart_without_second_post(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case()
        ledger.claim_submit(candidate_id=r['candidate_id'],signal_plan_hash=r['signal_plan']['plan_hash'],now_ms=clock[0])
        ledger.record_definitive_entry_rejection(candidate_id=r['candidate_id'],
            request=r['binding']['entry_request'],response=dict(ok=False,http_status=400,error=dict(code=-2019)),observed_at_ms=clock[0])
        gateway.pos['positionAmt']='0'
        dispatcher.ledger=SuccessorReservations(ledger.path)
        self.assertEqual(dispatcher.recover(dispatcher.ledger.active()[0])['status'],'TERMINAL_REJECTED')
        self.assertEqual(gateway.sends,0)

    def test_rejected_response_with_nonzero_position_never_releases(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case()
        gateway.submit_entry=lambda request:dict(ok=False,http_status=400,error=dict(code=-2019))
        dispatcher.dispatch_reserved(r)
        self.assertEqual(len(ledger.active()),1)

    def setup_case(self,side='long'):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        args=allocation_fixture(side); prepared=prepare_allocated_binding(**args)
        ledger=SuccessorReservations(Path(tmp.name)/'reservations.sqlite3')
        r=ledger.reserve(signal_plan=args['signal_plan'],prepared=prepared,limits=LIMITS,
            account=account_fixture(args['now_ms']),now_ms=args['now_ms'])['reservation']
        gateway=FakeGateway(r['binding'],side); clock=[args['now_ms']]
        dispatcher=DemoDispatcher(ledger,gateway,Path(tmp.name)/'order_intents.jsonl',lambda:clock[0])
        return args,ledger,r,gateway,clock,dispatcher

    def test_long_short_actual_path_fixed_geometry_and_registration(self):
        for side in ('long','short'):
            args,ledger,r,gateway,clock,dispatcher=self.setup_case(side)
            out=dispatcher.dispatch_reserved(r)
            self.assertEqual(out['status'],'PROTECTED_OPEN',out)
            self.assertEqual(gateway.sends,1)
            saved=ledger.active()[0]
            self.assertEqual(saved['signal_plan'],args['signal_plan'])
            self.assertEqual(saved['submitted_at_ms'],clock[0])
            self.assertEqual(saved['intent']['source_plan']['stop'],args['signal_plan']['stop_price'])
            self.assertEqual(saved['intent']['source_plan']['tp1'],args['signal_plan']['target_price'])
            self.assertEqual(saved['state'],'FILLED')
            self.assertEqual(dispatcher.recover(saved)['status'],'PROTECTED_OPEN')
            self.assertEqual(len(Path(dispatcher.intent_path).read_text().splitlines()),1)

    def test_lost_ack_crash_recovers_fill_no_second_send_after_expiry(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case()
        gateway.timeout=True
        self.assertEqual(dispatcher.dispatch_reserved(r)['status'],'PROTECTED_OPEN')
        self.assertEqual(ledger.active()[0]['state'],'FILLED')
        clock[0]=args['signal_plan']['expires_at_ms']+50000
        self.assertEqual(dispatcher.recover(ledger.active()[0])['status'],'PROTECTED_OPEN')
        self.assertEqual(gateway.sends,1)

    def test_cancelled_partial_ioc_protected_in_same_call(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case()
        gateway.order.update(status='PARTIALLY_FILLED',executedQty='0.1')
        gateway.pos['positionAmt']='0.1'
        def cancel(request):
            gateway.cancelled=True;gateway.order['status']='CANCELED'
        gateway.cancel_entry=cancel
        self.assertEqual(dispatcher.dispatch_reserved(r)['status'],'PROTECTED_OPEN')
        self.assertTrue(gateway.cancelled);self.assertEqual(gateway.sends,1)

    def test_prior_protection_invalidated_on_fresh_failure_and_lookup_unknown(self):
        from execution_layer_v4.successor_demo_consumer_v2 import unsafe_reservation
        for failure in ('missing_leg','lookup_unknown','position_timeout','intent_disk_error'):
            args,ledger,r,gateway,clock,dispatcher=self.setup_case()
            dispatcher.dispatch_reserved(r)
            if failure=='missing_leg':gateway.protected=False
            elif failure=='lookup_unknown':gateway.unknown=True
            elif failure=='position_timeout':
                def timeout(symbol):raise TimeoutError('network')
                gateway.position=timeout
            else:
                from unittest.mock import patch
                with patch('execution_layer_v4.src.successor_dispatch_v2.register_intent_once',side_effect=OSError('disk')):
                    dispatcher.recover(ledger.active()[0])
                self.assertTrue(unsafe_reservation(ledger.active()[0]));continue
            dispatcher.recover(ledger.active()[0])
            saved=ledger.active()[0]
            self.assertTrue(saved['verified_protection'])  # Audit IDs retained.
            self.assertTrue(unsafe_reservation(saved),failure)
            self.assertIn('recovery_failure',saved)

    def test_fresh_read_failure_recovers_without_duplicate_entry(self):
        from unittest.mock import Mock
        args,ledger,r,gateway,clock,dispatcher=self.setup_case()
        original=gateway.position;gateway.position=Mock(side_effect=TimeoutError('network'))
        out=dispatcher.dispatch_reserved(r)
        self.assertFalse(out['emergency_close_verified'])
        self.assertEqual(out['failure_stage'],'READ_AUTHENTICATED_POSITION')
        self.assertEqual(ledger.active()[0]['state'],'OUTCOME_UNKNOWN')
        gateway.position=original
        self.assertEqual(dispatcher.recover(ledger.active()[0])['status'],'PROTECTED_OPEN')
        self.assertEqual(gateway.sends,1)

    def test_emergency_close_failure_does_not_hide_unprotected_fill(self):
        from execution_layer_v4.successor_demo_consumer_v2 import unsafe_reservation
        args,ledger,r,gateway,clock,dispatcher=self.setup_case();gateway.protected=False
        def timeout(*args,**kwargs):raise TimeoutError('close transport failed')
        gateway.emergency_close=timeout
        out=dispatcher.dispatch_reserved(r)
        self.assertFalse(out['emergency_close_verified'])
        self.assertTrue(unsafe_reservation(ledger.active()[0]))

    def test_verified_emergency_flat_persisted_immediately(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case();gateway.protected=False
        def close(order,position,**kwargs):
            self.assertTrue(kwargs['claim_submit']())
            return dict(verified=True,position=dict(gateway.pos,positionAmt='0'),
                order=dict(symbol=r['symbol'],positionSide='BOTH',status='FILLED',side='SELL',
                    executedQty=order['executedQty'],reduceOnly=True,updateTime=clock[0]+1))
        gateway.emergency_close=close
        self.assertTrue(dispatcher.dispatch_reserved(r)['emergency_close_verified'])
        self.assertEqual(ledger.active(),[])

    def test_unknown_before_lookup_never_sends_or_claims(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case(); gateway.unknown=True
        self.assertIn('NO_SUBMIT',dispatcher.dispatch_reserved(r)['status'])
        self.assertEqual(gateway.sends,0); self.assertEqual(ledger.active()[0]['state'],'RESERVED')

    def test_unknown_after_claim_stays_occupied_no_second_send(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case()
        ledger.claim_submit(candidate_id=r['candidate_id'],signal_plan_hash=args['signal_plan']['plan_hash'],now_ms=clock[0])
        gateway.unknown=True
        self.assertEqual(dispatcher.recover(ledger.active()[0])['status'],'OUTCOME_UNKNOWN_NO_RESUBMIT')
        self.assertEqual(ledger.active()[0]['state'],'OUTCOME_UNKNOWN')
        self.assertEqual(gateway.sends,0)

    def test_zero_fill_release_and_partial_fill_registration(self):
        for qty,status in (('0','EXPIRED'),('0.1','EXPIRED')):
            args,ledger,r,gateway,clock,dispatcher=self.setup_case()
            gateway.order.update(executedQty=qty,status=status)
            gateway.pos['positionAmt']=qty
            out=dispatcher.dispatch_reserved(r)
            self.assertEqual(out['status'],'TERMINAL_ZERO_FILL' if qty=='0' else 'PROTECTED_OPEN',out)
            self.assertEqual(len(ledger.active()),0 if qty=='0' else 1)

    def test_nonterminal_ioc_cancels_remainder_no_ack_as_fill(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case(); gateway.order['status']='NEW'
        self.assertEqual(dispatcher.dispatch_reserved(r)['status'],'IOC_NONTERMINAL_CANCEL_REQUESTED')
        self.assertTrue(gateway.cancelled); self.assertFalse(Path(dispatcher.intent_path).exists())

    def test_protection_failure_emergency_claim_once_and_no_false_protected(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case(); gateway.protected=False
        out=dispatcher.dispatch_reserved(r)
        self.assertEqual(out['status'],'FILL_RECONCILIATION_OR_PROTECTION_FAILED')
        self.assertEqual(out['failure_stage'],'VERIFY_EXCHANGE_PROTECTION')
        self.assertEqual(out['reason'],'protection_not_exchange_verified')
        self.assertTrue(out['emergency_close_verified']); self.assertEqual(gateway.exits,1)
        dispatcher.recover(ledger.active()[0]); self.assertEqual(gateway.exits,1)

    def test_emergency_exit_representation_noise_and_claim_after_ownership(self):
        from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
        from unittest.mock import Mock
        gateway=DemoGateway.__new__(DemoGateway);gateway.client=Mock()
        order=dict(symbol='VELVETUSDT',side='SELL',executedQty='1419',avgPrice='0.0697200',orderId=321336722)
        live=dict(symbol='VELVETUSDT',positionSide='BOTH',positionAmt='-1419',entryPrice='0.06971999999999999')
        gateway.position=Mock(side_effect=[live,dict(live,positionAmt='0')])
        gateway.lookup=Mock(side_effect=[dict(status='NOT_FOUND'),dict(status='FOUND',order=dict(status='FILLED'))])
        claim=Mock(return_value=True)
        self.assertTrue(gateway.emergency_close(order,live,claim_submit=claim)['verified'])
        claim.assert_called_once();gateway.client.submit_order.assert_called_once()
        request=gateway.client.submit_order.call_args.args[0]
        self.assertEqual(request['reduceOnly'],'true');self.assertEqual(request['side'],'BUY')
        self.assertEqual(request['newClientOrderId'],'sv2exit_321336722')
        for mismatch in (dict(live,entryPrice='0.06971'),dict(live,positionAmt='-1420')):
            gateway.position=Mock(return_value=mismatch);claim=Mock()
            self.assertFalse(gateway.emergency_close(order,mismatch,claim_submit=claim)['verified'])
            claim.assert_not_called()

    def test_rounded_short_recovery_never_resubmits_entry(self):
        from decimal import Decimal
        args,ledger,r,gateway,clock,dispatcher=self.setup_case('short')
        ledger.claim_submit(candidate_id=r['candidate_id'],signal_plan_hash=args['signal_plan']['plan_hash'],now_ms=clock[0])
        gateway.found=True
        gateway.pos['entryPrice']=str(Decimal(gateway.order['avgPrice'])*(1-Decimal('1e-15')))
        self.assertEqual(dispatcher.recover(ledger.active()[0])['status'],'PROTECTED_OPEN')
        self.assertEqual(dispatcher.recover(ledger.active()[0])['status'],'PROTECTED_OPEN')
        self.assertEqual(gateway.sends,0);self.assertEqual(gateway.exits,0)
        self.assertEqual(len(Path(dispatcher.intent_path).read_text().splitlines()),1)

    def test_flat_requires_exact_exit_no_timeout_release(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case(); dispatcher.dispatch_reserved(r)
        gateway.pos['positionAmt']='0'
        gateway.exit_order=None
        self.assertEqual(dispatcher.recover(ledger.active()[0])['status'],'FLAT_AWAITING_EXACT_EXIT')
        gateway.exit_order=dict(symbol=r['symbol'],positionSide='BOTH',status='FILLED',side='SELL',
            executedQty=r['binding']['entry_request']['quantity'],reduceOnly=True,updateTime=clock[0]+1)
        self.assertEqual(dispatcher.recover(ledger.active()[0])['status'],'CLOSED')
        self.assertEqual(ledger.active(),[])

    def test_expired_and_quote_stale_never_submit(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case()
        clock[0]+=2001
        self.assertEqual(dispatcher.dispatch_reserved(r)['status'],'QUOTE_EXPIRED_BEFORE_CLAIM_NO_SUBMIT')
        clock[0]=args['signal_plan']['expires_at_ms']
        self.assertEqual(dispatcher.dispatch_reserved(r)['status'],'EXPIRED_OR_INVALID')
        self.assertEqual(gateway.sends,0)

    def test_transport_rejects_mainnet_and_position_mode_mutation(self):
        with self.assertRaises(ValueError): DemoTransport(dict(environment='binance_futures_demo',base_url='https://fapi.binance.com'))
        client=DemoTransport.__new__(DemoTransport)
        for method,path,signed in (('POST','/fapi/v1/positionSide/dual',True),('POST','/fapi/v1/order',False)):
            with self.assertRaises(RuntimeError): client._request(method,'https://demo-fapi.binance.com',path,signed=signed)

    def test_margin_already_set_ack_has_no_data_and_is_valid(self):
        from execution_layer_v4.successor_demo_gateway_v2 import data
        self.assertIsNone(data(dict(ok=True,already_set=True,error=dict(code=-4046))))

    def test_v3_omits_flat_requires_authenticated_v2_zero(self):
        from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
        from unittest.mock import Mock
        gateway=DemoGateway.__new__(DemoGateway);gateway.client=Mock()
        gateway.client.position_risk.return_value=dict(ok=True,data=[])
        gateway.client.demo_get.return_value=dict(ok=True,data=[dict(symbol='BTCUSDT',positionSide='BOTH',positionAmt='0')])
        self.assertEqual(gateway.position('BTCUSDT')['positionAmt'],'0')
        gateway.client.demo_get.assert_called_once_with('/fapi/v2/positionRisk',{'symbol':'BTCUSDT'})
        gateway.client.demo_get.return_value=dict(ok=False,error=dict(code='TIMEOUT'))
        with self.assertRaises(ValueError):gateway.position('BTCUSDT')

    def test_closure_priority_and_compact_keep_separate_cohorts(self):
        from execution_layer_v4.sync_closed_trades_once import closed_sync_priority
        self.assertGreater(closed_sync_priority(dict(engine='cpc_successor_entry_v2',created_at='2026-10-05T00:00:00Z')),
            closed_sync_priority(dict(engine='cpc_alpha_program_v1',created_at='2026-10-05T00:01:00Z')))
        import importlib.util
        if not importlib.util.find_spec('duckdb'): self.skipTest('DuckDB absent on local Python; full test required in live image')
        from execution_layer_v4.materialize_closed_trades_duckdb import compact
        for cohort in ('successor_v2_demo_smoke','cpc_successor_v1'):
            self.assertEqual(compact(dict(reporting_cohort_id=cohort))['reporting_cohort_id'],cohort)

    def test_wrapper_requires_explicit_authority_and_seals(self):
        for authority in ('NONE','V7','MAINNET'):
            with self.assertRaises(ValueError): validate_activation(dict(execution_authority=authority),LIMITS,'a'*64,'b'*64)

    def test_partial_intent_tail_does_not_silently_duplicate(self):
        args,ledger,r,gateway,clock,dispatcher=self.setup_case(); dispatcher.dispatch_reserved(r)
        intent=ledger.active()[0]['intent']; self.assertFalse(register_intent_once(dispatcher.intent_path,intent))
        with open(dispatcher.intent_path,'ab') as f: f.write(b'{"incomplete":')
        with self.assertRaises(ValueError): register_intent_once(dispatcher.intent_path,intent)


if __name__=='__main__': unittest.main()

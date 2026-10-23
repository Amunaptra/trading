"""Durable resolution is not a claim reset, order retry or incident laundering."""
from copy import deepcopy
from decimal import Decimal
import time
import unittest

from execution_layer_v4.tests import test_successor_dispatch_v2 as fixtures
from execution_layer_v4.src.successor_emergency_recovery_v1 import transport_receipt, rejection_recovery_proof
from execution_layer_v4.successor_demo_consumer_v2 import unsafe_reservation


class RejectedEmergencyRecoveryTests(unittest.TestCase):
    def case(self, side='long'):
        fixture=fixtures.DispatcherTests();fixture.addCleanup=lambda fn:self.addCleanup(fn)
        args,ledger,row,gateway,clock,dispatcher=fixture.setup_case(side)
        self.assertEqual(dispatcher.dispatch_reserved(row)['status'],'PROTECTED_OPEN')
        cid=row['candidate_id'];owner=ledger.active()[0];entry=owner['entry_order']
        ledger.record_recovery_failure(candidate_id=cid,stage='VERIFY_EXCHANGE_PROTECTION',reason='test_missing_stop')
        self.assertTrue(ledger.claim_emergency_exit(cid))
        request=dict(symbol=entry['symbol'],side='SELL' if side=='long' else 'BUY',
            type='MARKET',positionSide='BOTH',reduceOnly='true',quantity=entry['executedQty'],
            newClientOrderId='sv2exit_'+str(entry['orderId']))
        result=dict(attempted=True,request=request,attempted_at_ms=clock[0],
            submit_response=dict(ok=False,http_status=400,error=dict(code=-2022)))
        ledger.save_emergency_result(candidate_id=cid,result=result)
        owner=ledger.active()[0]
        position=deepcopy(gateway.pos);position['markPrice']=entry['avgPrice']
        legs=[]
        for kind,key in [('STOP_MARKET','stop_price'),('TAKE_PROFIT_MARKET','target_price')]:
            legs.append(dict(algoId=1+len(legs),symbol=entry['symbol'],side=request['side'],
                positionSide='BOTH',orderType=kind,algoStatus='NEW',reduceOnly=True,
                workingType='MARK_PRICE',quantity=entry['executedQty'],
                triggerPrice=owner['signal_plan'][key]))
        evidence=dict(position=position,lookup=dict(status='NOT_FOUND'),
            protection=dict(verified=True,orders=legs),proof=dict(observed_at_ms=int(time.time()*1000)))
        self.fixture_gateway=gateway;self.fixture_dispatcher=dispatcher
        return ledger,cid,owner,evidence,result

    def test_actual_dispatcher_recovers_without_new_entry_or_exit_and_repauses_on_bad_read(self):
        ledger,cid,owner,evidence,_=self.case()
        gateway=self.fixture_gateway;dispatcher=self.fixture_dispatcher
        gateway.rejected_emergency_protection=lambda reservation:deepcopy(evidence)
        self.assertEqual(dispatcher.recover(ledger.active()[0])['status'],'PROTECTED_OPEN')
        self.assertEqual(gateway.sends,1);self.assertEqual(gateway.exits,0)
        self.assertFalse(unsafe_reservation(ledger.active()[0]))
        def bad_read(reservation): raise ValueError('fresh_protection_read_failed')
        gateway.rejected_emergency_protection=bad_read
        self.assertEqual(dispatcher.recover(ledger.active()[0])['status'],'FILL_RECONCILIATION_OR_PROTECTION_FAILED')
        self.assertTrue(unsafe_reservation(ledger.active()[0]))
        self.assertEqual(gateway.sends,1);self.assertEqual(gateway.exits,0)

    def test_both_sides_resume_with_bracket_claim_and_incident_retained(self):
        for side in ('long','short'):
            ledger,cid,owner,evidence,_=self.case(side)
            self.assertTrue(unsafe_reservation(owner))
            saved=ledger.reconcile_rejected_emergency(candidate_id=cid,evidence=evidence)
            self.assertEqual(saved['status'],'PROTECTED_OPEN')
            after=ledger.active()[0]
            self.assertTrue(after['emergency_exit_attempted'])
            self.assertFalse(ledger.claim_emergency_exit(cid))
            self.assertFalse(unsafe_reservation(after))
            self.assertEqual(after['execution_incident'],owner['execution_incident'])
            self.assertEqual(after['intent'],owner['intent'])
            self.assertEqual(after['state'],'FILLED')  # no capacity release

    def test_unknown_timeout_http5xx_or_accepted_reply_never_resolves(self):
        for response in ({},dict(ok=False,http_status=None,error=dict(code='TimeoutError')),
                         dict(ok=False,http_status=503,error=dict(code=-2022)),dict(ok=True,http_status=200)):
            ledger,cid,owner,evidence,result=self.case()
            changed=deepcopy(owner);result['submit_response']=response
            changed['emergency_exit_transport']=transport_receipt(owner['entry_order'],result)
            with self.assertRaises(ValueError):
                rejection_recovery_proof(owner=changed,observed_at_ms=evidence['proof']['observed_at_ms'],
                    now_ms=int(time.time()*1000),**{k:v for k,v in evidence.items() if k!='proof'})

    def test_forged_request_and_overfill_rejected(self):
        _,_,owner,_,result=self.case()
        for change in (dict(reduceOnly=False),dict(newClientOrderId='foreign'),
                       dict(quantity=str(Decimal(owner['entry_order']['executedQty'])*2))):
            item=deepcopy(result);item['request'].update(change)
            with self.assertRaises(ValueError):transport_receipt(owner['entry_order'],item)

    def test_missing_weakened_or_breached_stop_stale_position_or_pending_exit_rejected(self):
        for kind in ('stale','unknown','found','missing','weak','breached','partial','price'):
            ledger,cid,owner,evidence,_=self.case()
            if kind=='stale':evidence['proof']['observed_at_ms']-=11000
            if kind=='unknown':evidence['lookup']['status']='UNKNOWN'
            if kind=='found':evidence['lookup']['status']='FOUND'
            if kind=='missing':evidence['protection']['orders']=[]
            if kind=='weak':evidence['protection']['orders'][0]['triggerPrice']='0.0000001'
            if kind=='breached':evidence['position']['markPrice']=owner['original_stop_price']
            if kind=='partial':evidence['position']['positionAmt']=str(Decimal(evidence['position']['positionAmt'])/2)
            if kind=='price':evidence['position']['entryPrice']='999999'
            with self.assertRaises(ValueError,msg=kind):ledger.reconcile_rejected_emergency(candidate_id=cid,evidence=evidence)
            self.assertTrue(unsafe_reservation(ledger.active()[0]))

    def test_receipt_immutable_and_restart_retains_classification(self):
        ledger,cid,owner,evidence,result=self.case()
        ledger.save_emergency_result(candidate_id=cid,result=deepcopy(result))
        result['attempted_at_ms']+=1
        with self.assertRaisesRegex(ValueError,'immutable'):ledger.save_emergency_result(candidate_id=cid,result=result)
        from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
        restarted=SuccessorReservations(ledger.path)
        self.assertEqual(restarted.active()[0]['emergency_exit_transport'],owner['emergency_exit_transport'])
        restarted.reconcile_rejected_emergency(candidate_id=cid,evidence=evidence)
        self.assertFalse(unsafe_reservation(restarted.active()[0]))

    def test_old_triggering_parent_cannot_be_hidden_by_replacement_stop(self):
        _,_,owner,evidence,_=self.case()
        old=dict(evidence['protection']['orders'][0],algoId=999,clientAlgoId='original_stop')
        changed=deepcopy(owner);changed['protection_history'].append(old)
        evidence['protection']['historical_parent_observations']=[dict(old,algoStatus='TRIGGERING',actualOrderId='')]
        args=dict(owner=changed,position=evidence['position'],lookup=evidence['lookup'],
            protection=evidence['protection'],observed_at_ms=evidence['proof']['observed_at_ms'],now_ms=int(time.time()*1000))
        with self.assertRaisesRegex(ValueError,'historical_protection_outcome_unresolved'):rejection_recovery_proof(**args)
        evidence['protection']['historical_parent_observations'][0]['algoStatus']='CANCELED'
        self.assertTrue(rejection_recovery_proof(**args)['definitive_rejection_and_protection_verified'])


if __name__=='__main__':unittest.main()

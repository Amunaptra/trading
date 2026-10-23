"""Original quote lifetime survives binding, durable claim, and pre-POST checks."""
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import tempfile
from threading import Event
import unittest

from execution_layer_v4.tests import test_successor_allocation_v2 as allocation
from execution_layer_v4.tests import test_successor_dispatch_v2 as dispatch
from execution_layer_v4.src.successor_allocation_v2 import prepare_allocated_binding
from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from research_lab.cpc_successor_v1.signal_plan_v2 import digest


class QuoteLifetimeTests(unittest.TestCase):
    def case(self, *, side='long', initial_age=1900, age_at_dispatch=2100):
        args=allocation.allocation_fixture(side)
        observed=args['now_ms']
        args['now_ms']=observed+initial_age
        args['quote']['observed_at_ms']=observed
        args['compatibility']['observed_at_ms']=args['now_ms']
        args['bracket_facts']['observed_at_ms']=args['now_ms']
        prepared=prepare_allocated_binding(**args)
        self.assertEqual(prepared['status'],'ALLOCATION_BINDING_PREPARED',prepared)
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        ledger=SuccessorReservations(Path(temp.name)/'reservations.sqlite')
        request=dict(signal_plan=args['signal_plan'],prepared=prepared,limits=allocation.LIMITS,
            account=allocation.account_fixture(args['now_ms']),now_ms=args['now_ms'])
        reserved=ledger.reserve(**request)
        self.assertEqual(reserved['status'],'RESERVED',reserved)
        owner=reserved['reservation'];gateway=dispatch.FakeGateway(owner['binding'],side)
        clock=[observed+age_at_dispatch]
        consumer=DemoDispatcher(ledger,gateway,Path(temp.name)/'intents.jsonl',lambda:clock[0])
        return observed,args,request,ledger,owner,gateway,clock,consumer

    def stored(self,ledger):
        with closing(sqlite3.connect(ledger.path)) as db:
            state,payload=db.execute('SELECT state,payload FROM reservations').fetchone()
        return state,json.loads(payload)

    def test_binding_keeps_quote_clock_distinct_from_binding_preparation(self):
        observed,_,_,_,owner,_,_,_=self.case()
        self.assertEqual(owner['binding']['prepared_at_ms'],observed+1900)
        proof=owner['binding']['quote_clock']
        self.assertEqual(proof['observed_at_ms'],observed)
        self.assertEqual(proof['valid_until_ms'],observed+2000)

    def test_new_binding_does_not_refresh_old_quote_both_sides(self):
        for side in ('long','short'):
            with self.subTest(side=side):
                _,_,request,ledger,owner,gateway,_,consumer=self.case(side=side)
                result=consumer.dispatch_reserved(owner)
                self.assertEqual(result['status'],'QUOTE_EXPIRED_BEFORE_CLAIM_NO_SUBMIT')
                self.assertEqual(gateway.sends,0)
                self.assertEqual(ledger.active(),[])
                self.assertEqual(self.stored(ledger)[0],'EXPIRED_UNSENT')
                self.assertEqual(ledger.reserve(**request)['state'],'EXPIRED_UNSENT')

    def test_exact_quote_age_boundary_can_still_send(self):
        _,_,_,_,owner,gateway,_,consumer=self.case(age_at_dispatch=2000)
        self.assertEqual(consumer.dispatch_reserved(owner)['status'],'PROTECTED_OPEN')
        self.assertEqual(gateway.sends,1)

    def test_quote_expiring_during_durable_claim_never_sends_or_sticks_unknown(self):
        _,_,_,ledger,owner,gateway,clock,consumer=self.case(age_at_dispatch=1990)
        original=ledger.claim_submit
        def slow_claim(**kwargs):
            result=original(**kwargs);clock[0]+=20;return result
        ledger.claim_submit=slow_claim
        result=consumer.dispatch_reserved(owner)
        self.assertEqual(result['status'],'QUOTE_EXPIRED_AFTER_CLAIM_NO_SUBMIT')
        self.assertEqual(gateway.sends,0)
        state,payload=self.stored(ledger)
        self.assertEqual(state,'EXPIRED_UNSENT')
        self.assertFalse(payload['unsent_expiry_evidence']['entry_write_attempted'])
        self.assertEqual(ledger.active(),[])

    def test_signal_expiring_during_claim_is_known_unsent_not_unknown(self):
        _,args,_,ledger,owner,gateway,clock,consumer=self.case(age_at_dispatch=1990)
        original=ledger.claim_submit
        def slow_claim(**kwargs):
            result=original(**kwargs);clock[0]=args['signal_plan']['expires_at_ms'];return result
        ledger.claim_submit=slow_claim
        result=consumer.dispatch_reserved(owner)
        self.assertEqual(result['status'],'DEADLINE_PASSED_AFTER_CLAIM_NO_SUBMIT')
        self.assertEqual(gateway.sends,0)
        self.assertEqual(self.stored(ledger)[0],'EXPIRED_UNSENT')

    def test_missing_clock_cannot_create_new_post(self):
        _,_,_,_,owner,gateway,_,consumer=self.case(age_at_dispatch=1900)
        owner['binding'].pop('quote_clock',None)
        result=consumer.dispatch_reserved(owner)
        self.assertEqual(result['status'],'QUOTE_CLOCK_UNAVAILABLE_NO_SUBMIT')
        self.assertEqual(gateway.sends,0)

    def test_legacy_positive_fill_without_quote_clock_still_recovers(self):
        _,_,_,ledger,owner,gateway,clock,consumer=self.case(age_at_dispatch=1900)
        state,payload=self.stored(ledger)
        payload['binding'].pop('quote_clock')
        payload['binding']['binding_hash']=digest({k:v for k,v in payload['binding'].items() if k!='binding_hash'})
        with closing(sqlite3.connect(ledger.path)) as db:
            db.execute('UPDATE reservations SET payload=?',(json.dumps(payload),));db.commit()
        ledger.claim_submit(candidate_id=owner['candidate_id'],signal_plan_hash=owner['signal_plan']['plan_hash'],now_ms=clock[0])
        gateway.found=True
        self.assertEqual(consumer.recover(ledger.active()[0])['status'],'PROTECTED_OPEN')
        self.assertEqual(gateway.sends,0)

    def test_network_outcome_unknown_never_released_as_known_unsent(self):
        _,_,_,ledger,owner,gateway,clock,consumer=self.case(age_at_dispatch=1900)
        def uncertain_send(request):
            gateway.sends+=1;clock[0]+=5000;raise OSError('possible POST without ACK')
        gateway.submit_entry=uncertain_send
        self.assertIsNone(consumer._claim_and_send(owner))
        self.assertEqual(gateway.sends,1)
        state,payload=self.stored(ledger)
        self.assertEqual(state,'OUTCOME_UNKNOWN')
        with self.assertRaisesRegex(ValueError,'unknown_or_sent'):
            ledger.expire_not_sent(candidate_id=owner['candidate_id'],request=gateway.request,
                claimed_at_ms=payload['submitted_at_ms'],observed_at_ms=clock[0])
        self.assertEqual(self.stored(ledger)[0],'OUTCOME_UNKNOWN')

    def test_unsent_expiry_rejects_wrong_identity_unexpired_and_wrong_claim(self):
        observed,_,_,ledger,owner,gateway,clock,_=self.case(age_at_dispatch=1900)
        with self.assertRaisesRegex(ValueError,'unexpired_entry'):
            ledger.expire_not_sent(candidate_id=owner['candidate_id'],request=gateway.request,observed_at_ms=clock[0])
        with self.assertRaisesRegex(ValueError,'unsent_request_identity'):
            ledger.expire_not_sent(candidate_id=owner['candidate_id'],request=dict(gateway.request,symbol='OTHERUSDT'),
                observed_at_ms=observed+2100)
        claim=ledger.claim_submit(candidate_id=owner['candidate_id'],signal_plan_hash=owner['signal_plan']['plan_hash'],now_ms=clock[0])
        with self.assertRaisesRegex(ValueError,'exact_first_claim'):
            ledger.expire_not_sent(candidate_id=owner['candidate_id'],request=gateway.request,
                claimed_at_ms=claim['claimed_at_ms']+1,observed_at_ms=observed+2100)
        self.assertEqual(self.stored(ledger)[0],'SUBMITTING')

    def test_unsent_expiry_is_idempotent_without_renewing_original_identity(self):
        _,_,request,ledger,owner,gateway,clock,consumer=self.case()
        consumer.dispatch_reserved(owner);before=self.stored(ledger)
        out=ledger.expire_not_sent(candidate_id=owner['candidate_id'],request=gateway.request,observed_at_ms=clock[0]+500)
        self.assertTrue(out['released'])
        self.assertEqual(self.stored(ledger),before)
        self.assertEqual(ledger.reserve(**request)['state'],'EXPIRED_UNSENT')

    def test_reopened_ledger_cannot_infer_no_post_from_claim_timestamp(self):
        observed,_,_,ledger,owner,gateway,clock,_=self.case(age_at_dispatch=1900)
        claim=ledger.claim_submit(candidate_id=owner['candidate_id'],signal_plan_hash=owner['signal_plan']['plan_hash'],now_ms=clock[0])
        reopened=SuccessorReservations(ledger.path)
        with self.assertRaises(ValueError):
            reopened.expire_not_sent(candidate_id=owner['candidate_id'],request=gateway.request,
                claimed_at_ms=claim['claimed_at_ms'],observed_at_ms=observed+2100)
        self.assertEqual(self.stored(ledger)[0],'SUBMITTING')

    def test_even_original_claim_token_cannot_release_after_begin_post(self):
        observed,_,_,ledger,owner,gateway,clock,_=self.case(age_at_dispatch=1900)
        claim=ledger.claim_submit(candidate_id=owner['candidate_id'],signal_plan_hash=owner['signal_plan']['plan_hash'],now_ms=clock[0])
        ledger.begin_post(candidate_id=owner['candidate_id'],claim_token=claim['claim_token'],
            latest_send_ms=observed+2000,clock_fn=lambda:clock[0])
        with self.assertRaisesRegex(ValueError,'live_first_claim_witness'):
            ledger.expire_not_sent(candidate_id=owner['candidate_id'],request=gateway.request,
                claimed_at_ms=claim['claimed_at_ms'],claim_token=claim['claim_token'],observed_at_ms=observed+2100)
        self.assertEqual(self.stored(ledger)[0],'SUBMITTING')

    def test_claim_token_cannot_be_used_on_a_different_ledger_instance(self):
        observed,_,_,ledger,owner,gateway,clock,_=self.case(age_at_dispatch=1900)
        claim=ledger.claim_submit(candidate_id=owner['candidate_id'],signal_plan_hash=owner['signal_plan']['plan_hash'],now_ms=clock[0])
        reopened=SuccessorReservations(ledger.path)
        with self.assertRaisesRegex(ValueError,'live_first_claim_witness'):
            reopened.expire_not_sent(candidate_id=owner['candidate_id'],request=gateway.request,
                claimed_at_ms=claim['claimed_at_ms'],claim_token=claim['claim_token'],observed_at_ms=observed+2100)
        self.assertEqual(self.stored(ledger)[0],'SUBMITTING')

    def test_wait_for_post_boundary_cannot_age_quote_after_last_check(self):
        _,_,_,ledger,owner,gateway,clock,consumer=self.case(age_at_dispatch=1990)
        original=ledger.begin_post
        def delayed(**kwargs):
            clock[0]+=20
            return original(**kwargs)
        ledger.begin_post=delayed
        result=consumer.dispatch_reserved(owner)
        self.assertEqual(result['status'],'QUOTE_EXPIRED_AFTER_CLAIM_NO_SUBMIT')
        self.assertEqual(gateway.sends,0)
        self.assertEqual(self.stored(ledger)[0],'EXPIRED_UNSENT')

    def test_final_clock_read_occurs_after_actual_ledger_lock_wait(self):
        observed,_,_,ledger,owner,_,clock,_=self.case(age_at_dispatch=1990)
        claim=ledger.claim_submit(candidate_id=owner['candidate_id'],signal_plan_hash=owner['signal_plan']['plan_hash'],now_ms=clock[0])
        started=Event();read_clock=Event()
        def now():read_clock.set();return clock[0]
        def enter():
            started.set()
            return ledger.begin_post(candidate_id=owner['candidate_id'],claim_token=claim['claim_token'],
                latest_send_ms=observed+2000,clock_fn=now)
        with ThreadPoolExecutor(max_workers=1) as pool:
            with ledger._write_lock:
                future=pool.submit(enter)
                self.assertTrue(started.wait(2))
                self.assertFalse(read_clock.wait(.05))
                clock[0]=observed+2010
            result=future.result(timeout=2)
        self.assertFalse(result['ready'])
        self.assertEqual(result['observed_at_ms'],observed+2010)
        self.assertEqual(self.stored(ledger)[0],'SUBMITTING')


if __name__=='__main__':unittest.main()

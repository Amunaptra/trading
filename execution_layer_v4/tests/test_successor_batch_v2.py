"""Actual durable dispatcher under bounded cross-symbol admission; no network."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path
import tempfile
from threading import Barrier,Event,RLock
from unittest import TestCase

from execution_layer_v4.src.successor_batch_v2 import BatchAdmission,run_distinct_batch
from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from execution_layer_v4.tests.test_successor_dispatch_v2 import FakeGateway
from execution_layer_v4.tests.test_successor_reservations_v2 import candidate


class BatchTests(TestCase):
    def test_factory_executes_inside_admission_and_protection_outside(self):
        ledger,rows,gateways,clocks,make,intent=self.case(1);row=rows[0]
        admission=BatchAdmission();dispatcher=make(row['signal_plan'],admission)
        original=gateways[row['candidate_id']].ensure_protection
        def factory():
            self.assertTrue(admission._lock._is_owned())
            return dict(status='RESERVED',reservation=row)
        def protection(*args):
            self.assertFalse(admission._lock._is_owned())
            return original(*args)
        gateways[row['candidate_id']].ensure_protection=protection
        self.assertEqual(dispatcher.dispatch_after_prepare(factory)['status'],'PROTECTED_OPEN')

    def test_stopped_admission_never_calls_fresh_quote_or_reservation_factory(self):
        from unittest.mock import Mock
        ledger,rows,gateways,clocks,make,intent=self.case(1);row=rows[0]
        admission=BatchAdmission();admission.stop();factory=Mock()
        self.assertEqual(make(row['signal_plan'],admission).dispatch_after_prepare(factory)['status'],
                         'BATCH_ABORTED_BEFORE_CLAIM_NO_SUBMIT')
        factory.assert_not_called();self.assertEqual(ledger.active()[0]['state'],'RESERVED')

    def test_completion_callback_records_fast_sibling_before_slow_first(self):
        completed=Event();order=[]
        plans=[dict(candidate_id=str(i),symbol='S%dUSDT'%i) for i in range(2)]
        def worker(plan,admission):
            if plan['candidate_id']=='0':self.assertTrue(completed.wait(timeout=3))
            return dict(status='PROTECTED_OPEN')
        def callback(item):
            order.append(item['candidate_id'])
            if item['candidate_id']=='1':completed.set()
        results,stopped=run_distinct_batch(plans,worker,on_completed=callback)
        self.assertFalse(stopped);self.assertEqual(order,['1','0'])
        self.assertEqual([r['candidate_id'] for r in results],['0','1'])

    def case(self,count):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name)
        ledger=SuccessorReservations(root/'ledger.sqlite3');rows=[];gateways={};clocks={}
        for i in range(count):
            side='long' if i%2==0 else 'short';args=candidate(i,side)
            result=ledger.reserve(**args);self.assertEqual(result['status'],'RESERVED',result)
            row=result['reservation'];rows.append(row);key=row['candidate_id']
            gateway=FakeGateway(row['binding'],side);gateway.order['orderId']=100+i
            gateways[key]=gateway;clocks[key]=[args['now_ms']]
        lock=RLock();intent=root/'intents.jsonl'
        def dispatcher(plan,admission):
            key=plan['candidate_id']
            return DemoDispatcher(ledger,gateways[key],intent,lambda:clocks[key][0],
                batch_admission=admission,intent_lock=lock)
        return ledger,rows,gateways,clocks,dispatcher,intent

    def test_ten_real_dispatchers_protect_in_parallel_and_keep_exact_intents(self):
        ledger,rows,gateways,clocks,make,intent=self.case(10);barrier=Barrier(10)
        for gateway in gateways.values():
            original=gateway.ensure_protection
            def protect(*args,original=original):
                barrier.wait(timeout=4)
                return original(*args)
            gateway.ensure_protection=protect
        by_id={row['candidate_id']:row for row in rows}
        plans=[row['signal_plan'] for row in rows]
        results,stopped=run_distinct_batch(plans,
            lambda plan,admission:make(plan,admission).dispatch_reserved(by_id[plan['candidate_id']]))
        self.assertFalse(stopped)
        self.assertEqual([row['result']['status'] for row in results],['PROTECTED_OPEN']*10)
        self.assertEqual(sum(g.sends for g in gateways.values()),10)
        self.assertTrue(all(row['verified_protection'] for row in ledger.active()))
        intents=[json.loads(line) for line in intent.read_text().splitlines()]
        self.assertEqual(len(intents),10);self.assertEqual(len({r['client_order_id'] for r in intents}),10)
        for row in ledger.active():
            self.assertEqual(row['intent']['source_plan']['stop'],row['signal_plan']['stop_price'])
            self.assertEqual(row['intent']['source_plan']['tp1'],row['signal_plan']['target_price'])

    def test_lost_ack_blocks_unstarted_siblings_but_protects_accepted_entry(self):
        ledger,rows,gateways,clocks,make,intent=self.case(3)
        first=rows[0]['candidate_id'];gateways[first].timeout=True;submitted=Event()
        original=gateways[first].submit_entry
        def send(request):
            submitted.set();return original(request)
        gateways[first].submit_entry=send
        by_id={row['candidate_id']:row for row in rows}
        def worker(plan,admission):
            if plan['candidate_id']!=first:self.assertTrue(submitted.wait(timeout=3))
            return make(plan,admission).dispatch_reserved(by_id[plan['candidate_id']])
        results,stopped=run_distinct_batch([row['signal_plan'] for row in rows],worker)
        self.assertTrue(stopped);self.assertEqual(results[0]['result']['status'],'PROTECTED_OPEN')
        self.assertEqual([r['result']['status'] for r in results[1:]],['BATCH_ABORTED_BEFORE_CLAIM_NO_SUBMIT']*2)
        self.assertEqual(sum(g.sends for g in gateways.values()),1)
        self.assertEqual({r['state'] for r in ledger.active()},{'FILLED','RESERVED'})

    def test_worker_exception_drains_already_running_protection(self):
        protected=Event();entered=Event()
        plans=[dict(candidate_id=str(i),symbol='S%dUSDT'%i) for i in range(2)]
        def worker(plan,admission):
            if plan['candidate_id']=='0':
                entered.set();self.assertTrue(protected.wait(timeout=3));raise ValueError('controlled failure')
            self.assertTrue(entered.wait(timeout=3));protected.set();return {'status':'PROTECTED_OPEN'}
        results,stopped=run_distinct_batch(plans,worker)
        self.assertTrue(stopped);self.assertIsInstance(results[0]['exception'],ValueError)
        self.assertEqual(results[1]['result']['status'],'PROTECTED_OPEN')

    def test_unprotected_fill_aborts_new_entries_but_drains_admitted_sibling(self):
        ledger,rows,gateways,clocks,make,intent=self.case(2)
        barrier=Barrier(2);failed=Event();first=rows[0]['candidate_id']
        for key,gateway in gateways.items():
            original=gateway.ensure_protection
            def protect(*args,key=key,original=original):
                barrier.wait(timeout=3)
                if key==first:return dict(verified=False,orders=[])
                self.assertTrue(failed.wait(timeout=3));return original(*args)
            gateway.ensure_protection=protect
        original_exit=gateways[first].emergency_close
        def close(*args,**kwargs):
            failed.set();return original_exit(*args,**kwargs)
        gateways[first].emergency_close=close
        by_id={r['candidate_id']:r for r in rows}
        results,stopped=run_distinct_batch([r['signal_plan'] for r in rows],
            lambda plan,admission:make(plan,admission).dispatch_reserved(by_id[plan['candidate_id']]))
        self.assertTrue(stopped);self.assertEqual(sum(g.sends for g in gateways.values()),2)
        self.assertEqual(results[0]['result']['status'],'FILL_RECONCILIATION_OR_PROTECTION_FAILED')
        self.assertEqual(results[1]['result']['status'],'PROTECTED_OPEN')
        self.assertEqual(gateways[first].exits,1)

    def test_unexpected_post_exception_closes_admission_before_next_claim(self):
        ledger,rows,gateways,clocks,make,intent=self.case(2)
        first=rows[0]['candidate_id'];entered=Event()
        def send(request):
            entered.set();raise RuntimeError('unexpected transport failure')
        gateways[first].submit_entry=send
        by_id={r['candidate_id']:r for r in rows}
        def worker(plan,admission):
            if plan['candidate_id']!=first:self.assertTrue(entered.wait(timeout=3))
            return make(plan,admission).dispatch_reserved(by_id[plan['candidate_id']])
        results,stopped=run_distinct_batch([r['signal_plan'] for r in rows],worker)
        self.assertTrue(stopped);self.assertIsInstance(results[0]['exception'],RuntimeError)
        self.assertEqual(results[1]['result']['status'],'BATCH_ABORTED_BEFORE_CLAIM_NO_SUBMIT')
        self.assertEqual({r['state'] for r in ledger.active()},{'SUBMITTING','RESERVED'})

    def test_quote_expired_in_admission_queue_never_claims_or_posts(self):
        ledger,rows,gateways,clocks,make,intent=self.case(1);row=rows[0];plan=row['signal_plan']
        admission=BatchAdmission();dispatcher=make(plan,admission)
        # Simulate time spent waiting for admission after outer quote check.
        original=admission.submit_window
        from contextlib import contextmanager
        @contextmanager
        def delayed():
            clocks[plan['candidate_id']][0]+=2001
            with original() as allowed:yield allowed
        admission.submit_window=delayed
        self.assertEqual(dispatcher.dispatch_reserved(row)['status'],'QUOTE_EXPIRED_BEFORE_CLAIM_NO_SUBMIT')
        self.assertEqual(gateways[plan['candidate_id']].sends,0)
        self.assertEqual(ledger.active(),[])
        with closing(sqlite3.connect(ledger.path)) as db:
            state,payload=db.execute('SELECT state,payload FROM reservations').fetchone()
        self.assertEqual(state,'EXPIRED_UNSENT')
        self.assertFalse(json.loads(payload)['unsent_expiry_evidence']['entry_write_attempted'])

    def test_known_unsent_quote_expiry_does_not_stop_fresh_sibling(self):
        ledger,rows,gateways,clocks,make,intent=self.case(2)
        admission=BatchAdmission();first,second=rows
        clocks[first['candidate_id']][0]+=2001
        result=make(first['signal_plan'],admission).dispatch_reserved(first)
        self.assertEqual(result['status'],'QUOTE_EXPIRED_BEFORE_CLAIM_NO_SUBMIT')
        self.assertFalse(admission.stopped)
        self.assertEqual(make(second['signal_plan'],admission).dispatch_reserved(second)['status'],'PROTECTED_OPEN')
        self.assertEqual(gateways[first['candidate_id']].sends,0)
        self.assertEqual(gateways[second['candidate_id']].sends,1)

    def test_duplicate_symbol_or_identity_rejected_before_any_worker(self):
        from unittest.mock import Mock
        worker=Mock()
        for plans in ([dict(candidate_id='a',symbol='SUSDT'),dict(candidate_id='b',symbol='SUSDT')],
                      [dict(candidate_id='a',symbol='SUSDT'),dict(candidate_id='a',symbol='TUSDT')]):
            with self.assertRaises(ValueError):run_distinct_batch(plans,worker)
        worker.assert_not_called()

    def test_more_than_ten_or_invalid_worker_bound_cannot_launch(self):
        from unittest.mock import Mock
        worker=Mock()
        with self.assertRaises(ValueError):run_distinct_batch([{}]*11,worker)
        for limit in (0,11,True):
            with self.assertRaises(ValueError):run_distinct_batch([],worker,max_workers=limit)
        worker.assert_not_called()

    def test_stop_is_sticky_and_never_reopens_admission(self):
        admission=BatchAdmission()
        with admission.submit_window() as allowed:self.assertTrue(allowed)
        admission.stop();admission.stop('different')
        with admission.submit_window() as allowed:self.assertFalse(allowed)

"""Exact-ID preflight overlaps, while durable claims/entry POSTs stay serial."""
from copy import deepcopy
from threading import Barrier, Event, Lock
import time
from unittest import TestCase
from unittest.mock import Mock

from execution_layer_v4.tests import test_successor_batch_v2 as batch_fixture
from execution_layer_v4.src.successor_batch_v2 import BatchAdmission, run_distinct_batch


class EntryPreflightTests(TestCase):
    def case(self,count=1):
        helper=batch_fixture.BatchTests();self.addCleanup(helper.doCleanups)
        return helper.case(count)

    def dispatch(self,row,make,admission=None,factory=None,identity=None):
        admission=admission or BatchAdmission()
        dispatcher=make(row['signal_plan'],admission)
        return dispatcher.dispatch_after_prepare(factory or (lambda:dict(status='RESERVED',reservation=row)),
            entry_identity=identity or row['binding']['entry_request'])

    def test_ten_preflight_gets_overlap_but_posts_remain_serial_and_protection_drains(self):
        ledger,rows,gateways,clocks,make,intent=self.case(10)
        reads=Barrier(10);protections=Barrier(10);lock=Lock();active=[0];peak=[0]
        for gateway in gateways.values():
            lookup=gateway.lookup;send=gateway.submit_entry;protect=gateway.ensure_protection
            def read(request,lookup=lookup,gateway=gateway):
                if not gateway.found:reads.wait(timeout=4)
                return lookup(request)
            def post(request,send=send):
                with lock:
                    active[0]+=1;peak[0]=max(peak[0],active[0])
                try:
                    time.sleep(.005)
                    return send(request)
                finally:
                    with lock:active[0]-=1
            def protection(*args,protect=protect):
                protections.wait(timeout=4)
                return protect(*args)
            gateway.lookup=read;gateway.submit_entry=post;gateway.ensure_protection=protection
        by_id={r['candidate_id']:r for r in rows}
        results,stopped=run_distinct_batch([r['signal_plan'] for r in rows],
            lambda plan,admission:self.dispatch(by_id[plan['candidate_id']],make,admission))
        self.assertFalse(stopped)
        self.assertEqual([r['result']['status'] for r in results],['PROTECTED_OPEN']*10)
        self.assertEqual(peak[0],1)
        self.assertEqual(sum(g.sends for g in gateways.values()),10)
        self.assertTrue(all(r['verified_protection'] for r in ledger.active()))

    def test_lookup_outside_admission_fresh_factory_inside_and_exact_get_count_unchanged(self):
        ledger,rows,gateways,clocks,make,intent=self.case();row=rows[0];admission=BatchAdmission()
        gateway=gateways[row['candidate_id']];original=gateway.lookup;calls=[]
        def lookup(request):
            self.assertFalse(admission._lock._is_owned())
            calls.append(request)
            return original(request)
        gateway.lookup=lookup
        def factory():
            self.assertTrue(admission._lock._is_owned())
            return dict(status='RESERVED',reservation=row)
        self.assertEqual(self.dispatch(row,make,admission,factory)['status'],'PROTECTED_OPEN')
        self.assertEqual(len(calls),2)  # one preflight, mandatory post-submit exact lookup

    def test_found_or_unknown_identity_does_not_reserve_claim_or_post(self):
        for status in ('FOUND','UNKNOWN'):
            ledger,rows,gateways,clocks,make,intent=self.case();row=rows[0]
            gateways[row['candidate_id']].lookup=Mock(return_value=dict(status=status))
            factory=Mock()
            self.assertEqual(self.dispatch(row,make,factory=factory)['status'],
                'PREEXISTING_OR_UNKNOWN_CLIENT_ID_NO_SUBMIT')
            factory.assert_not_called()
            self.assertEqual(ledger.active()[0]['state'],'RESERVED')
            self.assertEqual(gateways[row['candidate_id']].sends,0)

    def test_transient_preflight_failure_is_candidate_local_no_new_write(self):
        ledger,rows,gateways,clocks,make,intent=self.case(2);first=rows[0]['candidate_id']
        gateways[first].lookup=Mock(side_effect=TimeoutError('test-only read failure'))
        by_id={r['candidate_id']:r for r in rows}
        results,stopped=run_distinct_batch([r['signal_plan'] for r in rows],
            lambda plan,admission:self.dispatch(by_id[plan['candidate_id']],make,admission))
        self.assertFalse(stopped)
        self.assertEqual(results[0]['result']['status'],'ENTRY_IDENTITY_READ_UNAVAILABLE_NO_SUBMIT')
        self.assertEqual(results[1]['result']['status'],'PROTECTED_OPEN')
        self.assertEqual(sum(g.sends for g in gateways.values()),1)

    def test_identity_change_in_fresh_factory_cannot_use_prior_lookup(self):
        for field in ('symbol','newClientOrderId'):
            ledger,rows,gateways,clocks,make,intent=self.case();row=rows[0]
            changed=deepcopy(row);changed['binding']['entry_request'][field]='foreign'
            factory=lambda:dict(status='RESERVED',reservation=changed)
            self.assertEqual(self.dispatch(row,make,factory=factory)['status'],
                'PREFLIGHT_IDENTITY_OR_CLOCK_CHANGED_NO_SUBMIT')
            self.assertEqual(gateways[row['candidate_id']].sends,0)
            self.assertEqual(ledger.active()[0]['state'],'RESERVED')

    def test_price_and_size_may_refresh_without_reusing_old_quote(self):
        ledger,rows,gateways,clocks,make,intent=self.case();row=rows[0]
        # Different initial quote geometry must not freeze the final approved
        # binding: only symbol/client-ID are queried by the exchange endpoint.
        initial=dict(row['binding']['entry_request'],price='1',quantity='99999')
        self.assertEqual(self.dispatch(row,make,identity=initial)['status'],'PROTECTED_OPEN')
        self.assertEqual(ledger.active()[0]['binding'],row['binding'])

    def test_expired_signal_after_preflight_never_claims(self):
        ledger,rows,gateways,clocks,make,intent=self.case();row=rows[0];key=row['candidate_id']
        original=gateways[key].lookup
        def lookup(request):
            result=original(request);clocks[key][0]=row['signal_plan']['expires_at_ms']
            return result
        gateways[key].lookup=lookup
        self.assertEqual(self.dispatch(row,make)['status'],'EXPIRED_OR_INVALID')
        self.assertEqual(gateways[key].sends,0)
        self.assertEqual(ledger.active()[0]['state'],'RESERVED')

    def test_old_quote_still_rejected_after_parallel_identity_read(self):
        ledger,rows,gateways,clocks,make,intent=self.case();row=rows[0];key=row['candidate_id']
        original=gateways[key].lookup
        def lookup(request):
            result=original(request);clocks[key][0]+=2001;return result
        gateways[key].lookup=lookup
        self.assertEqual(self.dispatch(row,make)['status'],'QUOTE_EXPIRED_BEFORE_CLAIM_NO_SUBMIT')
        self.assertEqual(gateways[key].sends,0)

    def test_stop_requested_during_preflight_never_calls_factory(self):
        ledger,rows,gateways,clocks,make,intent=self.case();row=rows[0];admission=BatchAdmission()
        def lookup(request):
            admission.stop();return dict(status='NOT_FOUND')
        gateways[row['candidate_id']].lookup=lookup;factory=Mock()
        self.assertEqual(self.dispatch(row,make,admission,factory)['status'],
            'BATCH_ABORTED_BEFORE_CLAIM_NO_SUBMIT')
        factory.assert_not_called()

    def test_existing_durable_claim_remains_no_resubmit_even_with_local_not_found(self):
        ledger,rows,gateways,clocks,make,intent=self.case();row=rows[0]
        ledger.claim_submit(candidate_id=row['candidate_id'],signal_plan_hash=row['signal_plan']['plan_hash'],
            now_ms=clocks[row['candidate_id']][0])
        result=self.dispatch(row,make)
        self.assertNotEqual(result['status'],'PROTECTED_OPEN')
        self.assertEqual(gateways[row['candidate_id']].sends,0)


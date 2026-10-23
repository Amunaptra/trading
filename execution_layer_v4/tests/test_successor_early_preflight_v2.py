"""Earlier exact-ID GET never grants entry authority or bypasses admission."""
from concurrent.futures import Future,ThreadPoolExecutor
from threading import Event
from unittest import TestCase
from execution_layer_v4.tests import test_successor_batch_v2 as fixture
from execution_layer_v4.src.successor_batch_v2 import BatchAdmission
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway


class EarlyPreflightTests(TestCase):
    def case(self,status='NOT_FOUND',error=None):
        helper=fixture.BatchTests();self.addCleanup(helper.doCleanups)
        ledger,rows,gateways,clocks,make,_=helper.case(1);row=rows[0];key=row['candidate_id']
        gateway=gateways[key];future=Future();request=row['binding']['entry_request']
        evidence=dict(symbol=request['symbol'],client_id=request['newClientOrderId'],
            started_at_ms=clocks[key][0],finished_at_ms=clocks[key][0],lookup=dict(status=status))
        if error:future.set_exception(error)
        else:future.set_result(evidence)
        gateway.start_entry_lookup=lambda r:future
        dispatcher=make(row['signal_plan'],BatchAdmission());dispatcher.begin_entry_preflight(request)
        return row,gateway,dispatcher,evidence

    def run_case(self,row,dispatcher,identity=None):
        return dispatcher.dispatch_after_prepare(lambda:dict(status='RESERVED',reservation=row),
            entry_identity=identity or row['binding']['entry_request'])

    def test_earlier_not_found_preserves_verified_fill_and_both_protections(self):
        row,gateway,dispatcher,_=self.case()
        self.assertEqual(self.run_case(row,dispatcher)['status'],'PROTECTED_OPEN')
        self.assertEqual(gateway.sends,1)

    def test_unknown_or_found_early_lookup_never_submits(self):
        for status in ('UNKNOWN','FOUND'):
            row,gateway,dispatcher,_=self.case(status)
            self.assertEqual(self.run_case(row,dispatcher)['status'],'PREEXISTING_OR_UNKNOWN_CLIENT_ID_NO_SUBMIT')
            self.assertEqual(gateway.sends,0)

    def test_pending_identity_cannot_be_rebound(self):
        row,gateway,dispatcher,_=self.case()
        changed=dict(row['binding']['entry_request'],symbol='FOREIGNUSDT')
        self.assertEqual(self.run_case(row,dispatcher,changed)['status'],'ENTRY_IDENTITY_INVALID_NO_SUBMIT')
        self.assertEqual(gateway.sends,0)

    def test_early_read_failure_never_submits(self):
        row,gateway,dispatcher,_=self.case(error=TimeoutError('test-only'))
        self.assertEqual(self.run_case(row,dispatcher)['status'],'ENTRY_IDENTITY_READ_UNAVAILABLE_NO_SUBMIT')
        self.assertEqual(gateway.sends,0)

    def test_early_read_cannot_be_replaced_or_postdated(self):
        row,gateway,dispatcher,evidence=self.case()
        with self.assertRaisesRegex(ValueError,'already_started'):
            dispatcher.begin_entry_preflight(row['binding']['entry_request'])
        evidence['finished_at_ms']+=1000
        self.assertEqual(self.run_case(row,dispatcher)['status'],'ENTRY_IDENTITY_INVALID_NO_SUBMIT')
        self.assertEqual(gateway.sends,0)

    def test_actual_pool_starts_get_without_blocking_caller(self):
        gateway=DemoGateway.__new__(DemoGateway);started=Event();release=Event()
        def lookup(request):
            started.set();release.wait(2);return dict(status='NOT_FOUND')
        gateway.lookup=lookup
        with ThreadPoolExecutor(max_workers=1) as pool:
            gateway.pool=pool
            future=gateway.start_entry_lookup(dict(symbol='TESTUSDT',newClientOrderId='id'))
            try:
                self.assertTrue(started.wait(1));self.assertFalse(future.done())
            finally:release.set()
            result=future.result(timeout=1)
        self.assertEqual(result['lookup']['status'],'NOT_FOUND')
        self.assertEqual((result['symbol'],result['client_id']),('TESTUSDT','id'))
        self.assertLessEqual(result['started_at_ms'],result['finished_at_ms'])

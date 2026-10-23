from concurrent.futures import Future
from unittest import TestCase
from unittest.mock import Mock,patch
from execution_layer_v4 import successor_demo_consumer_v2 as m


class TimingTests(TestCase):
    def real_case(self):
        from execution_layer_v4.tests.test_successor_consumer_parallel_v2 import ConsumerParallelTests
        return ConsumerParallelTests.case(self,2)

    def real_cycle(self,c,plans,now):
        from execution_layer_v4.tests.test_successor_consumer_batch_v2 import granted_lock
        with patch.object(m,'milliseconds',return_value=now),patch.object(m,'validate_activation'), \
            patch.object(m,'read_current',return_value=plans),patch.object(m,'write_lock',granted_lock):c.cycle()

    def test_same_return_and_arguments(self):
        result=object();call=Mock(return_value=result);timing=dict(queued_at_ms=100)
        with patch.object(m,'read_observation_ms',side_effect=[110,130]):
            self.assertIs(m.observed_read(call,timing,'ABC',deadline_ms=999),result)
        call.assert_called_once_with('ABC',deadline_ms=999)
        self.assertEqual(timing,dict(queued_at_ms=100,worker_started_at_ms=110,read_ready_at_ms=130,completion='RESULT'))

    def test_same_exception_without_exception_message(self):
        error=TimeoutError('sensitive signed query text');timing={}
        with patch.object(m,'read_observation_ms',side_effect=[110,130]):
            with self.assertRaises(TimeoutError) as got:
                m.observed_read(Mock(side_effect=error),timing)
        self.assertIs(got.exception,error)
        self.assertEqual(timing['completion'],'FAILED')
        self.assertNotIn('sensitive',str(timing))

    def test_explicit_queue_read_and_ready_wait(self):
        f=Future();f.successor_read_timing=dict(queued_at_ms=100,worker_started_at_ms=110,
            read_ready_at_ms=130,completion='RESULT',credential='never log this')
        snapshot=m.read_timing_snapshot(f,150)
        self.assertEqual((snapshot['queue_wait_ms'],snapshot['outer_read_duration_ms'],snapshot['ready_to_dispatch_ms']),(10,20,20))
        self.assertNotIn('credential',snapshot)
        self.assertIn('NOT_HTTP_ENDPOINT',snapshot['clock_basis'])

    def test_snapshot_does_not_change_after_future_metadata_changes(self):
        f=Future();shared=dict(queued_at_ms=100,worker_started_at_ms=None)
        f.successor_read_timing=dict(queued_at_ms=100,shared_account=shared)
        snapshot=m.read_timing_snapshot(f,150)
        shared['worker_started_at_ms']=200;f.successor_read_timing['queued_at_ms']=999
        self.assertEqual(snapshot['queued_at_ms'],100)
        self.assertIsNone(snapshot['shared_account']['worker_started_at_ms'])

    def test_missing_pending_or_backward_clock_not_invented(self):
        self.assertIsNone(m.read_timing_snapshot(Future(),150))
        f=Future();f.successor_read_timing=dict(queued_at_ms=100,worker_started_at_ms=90,read_ready_at_ms=None)
        snapshot=m.read_timing_snapshot(f,150)
        self.assertIsNone(snapshot['queue_wait_ms']);self.assertIsNone(snapshot['ready_to_dispatch_ms'])

    def test_real_prefetch_records_success_and_failure_with_same_get_count(self):
        c=m.Consumer.__new__(m.Consumer);c.full_universe=True;c.limits={'max_open_positions':10};c.gateway=Mock()
        c.gateway.account.return_value={'account':'private not serialized'}
        c.gateway.prerequisites.side_effect=lambda symbol,**kwargs: {} if symbol=='P0USDT' else (_ for _ in ()).throw(ValueError('secret error'))
        plans=[dict(symbol='P%dUSDT'%i,candidate_id=str(i),prepared_at_ms=900,expires_at_ms=20000) for i in range(2)]
        try:
            with patch.object(m,'validate_signal_plan',return_value=[]),patch.object(m,'milliseconds',return_value=1000),patch.object(m,'read_observation_ms',return_value=1000):
                jobs=c.start_initial_reads(plans)
                self.assertEqual(jobs['0'].result(timeout=2),({}, {'account':'private not serialized'}))
                with self.assertRaises(ValueError):jobs['1'].result(timeout=2)
            self.assertEqual(c.gateway.account.call_count,1)
            self.assertEqual(c.gateway.prerequisites.call_count,2)
            self.assertEqual(m.read_timing_snapshot(jobs['0'],1100)['completion'],'RESULT')
            failure=m.read_timing_snapshot(jobs['1'],1100)
            self.assertEqual(failure['completion'],'FAILED')
            self.assertEqual(failure['facts_finished_at_ms'],1000)
            self.assertIsNone(failure['account_wait_started_at_ms'])
            self.assertNotIn('secret',str(failure))
            c.gateway.configure.assert_not_called();c.gateway.submit_entry.assert_not_called()
        finally:c.initial_read_pool.shutdown(wait=True,cancel_futures=True)

    def test_actual_protected_entry_attempt_contains_ready_delay(self):
        from copy import deepcopy
        c,plans,now,jobs,gateways,policy=self.real_case();before=deepcopy(plans)
        for f in jobs.values():
            f.successor_read_timing=dict(queued_at_ms=now-100,worker_started_at_ms=now-90,read_ready_at_ms=now-10,completion='RESULT')
        self.real_cycle(c,plans,now)
        rows=c.attempts.recent(2)
        self.assertEqual([r['status'] for r in rows],['PROTECTED_OPEN']*2)
        self.assertEqual(sum(g.sends for g in gateways.values()),2)
        self.assertEqual(plans,before)
        for r in rows:self.assertEqual(r['preparation_trace']['initial_read_timing']['ready_to_dispatch_ms'],10)

    def test_failed_get_attempt_keeps_timing_without_blocking_healthy_sibling(self):
        c,plans,now,jobs,gateways,policy=self.real_case()
        bad=Future();bad.set_exception(TimeoutError('private request must not appear'))
        bad.successor_read_timing=dict(queued_at_ms=now-100,worker_started_at_ms=now-90,read_ready_at_ms=now-10,completion='FAILED')
        jobs[plans[0]['candidate_id']]=bad
        self.real_cycle(c,plans,now)
        row=next(r for r in c.attempts.recent(2) if r['status']=='INITIAL_READ_UNAVAILABLE')
        self.assertEqual(row['preparation_trace']['initial_read_timing']['completion'],'FAILED')
        self.assertNotIn('private request',str(row))
        self.assertEqual(sum(g.sends for g in gateways.values()),1)

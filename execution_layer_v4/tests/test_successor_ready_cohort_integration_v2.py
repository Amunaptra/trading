from concurrent.futures import Future
from copy import deepcopy
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from execution_layer_v4 import successor_demo_consumer_v2 as m
from execution_layer_v4.src import successor_batch_v2 as b


class ReadyIntegrationTests(TestCase):
    def case(self,count=2,occupied=0):
        from execution_layer_v4.tests.test_successor_consumer_parallel_v2 import ConsumerParallelTests
        return ConsumerParallelTests.case(self,count,occupied=occupied)

    def cycle(self,c,plans,now,source=None):
        from execution_layer_v4.tests.test_successor_consumer_batch_v2 import granted_lock
        with patch.object(m,'milliseconds',return_value=now),patch.object(m,'validate_activation'), \
            patch.object(m,'read_current',side_effect=source if source else lambda *a,**kw:plans), \
            patch.object(m,'write_lock',granted_lock):c.cycle()

    def delayed(self):
        c,plans,now,jobs,gateways,policy=self.case()
        original=jobs[plans[1]['candidate_id']].result();pending=Future();jobs[plans[1]['candidate_id']]=pending
        return c,plans,now,jobs,gateways,policy,pending,original

    def test_actual_second_entry_starts_while_first_fill_protection_runs(self):
        c,plans,now,jobs,gateways,policy,pending,result=self.delayed();before=deepcopy(plans)
        second_sent=Event();first_finished=Event();events=[]
        original_submit=c.gateway.submit_entry;original_protect=c.gateway.ensure_protection
        def submit(request):
            value=original_submit(request)
            if request['symbol']==plans[1]['symbol']:
                self.assertFalse(first_finished.is_set());events.append('SECOND_ENTRY_SENT');second_sent.set()
            return value
        def protect(intent,position):
            if intent['symbol']==plans[0]['symbol']:
                pending.set_result(result)
                if not second_sent.wait(3):raise AssertionError('ready sibling still blocked by protection')
                events.append('FIRST_PROTECTION_FINISHED');first_finished.set()
            return original_protect(intent,position)
        c.gateway.submit_entry=submit;c.gateway.ensure_protection=protect
        self.cycle(c,plans,now)
        self.assertEqual(events,['SECOND_ENTRY_SENT','FIRST_PROTECTION_FINISHED'])
        self.assertEqual(sum(g.sends for g in gateways.values()),2)
        self.assertEqual([r['status'] for r in c.attempts.recent(2)],['PROTECTED_OPEN']*2)
        self.assertTrue(c.last_batch['continuous_ready']);self.assertEqual(plans,before)

    def test_pause_after_first_entry_prevents_new_ready_sibling(self):
        c,plans,now,jobs,gateways,policy,pending,result=self.delayed()
        original=c.gateway.ensure_protection
        def protect(intent,position):
            policy[0]=dict(policy[0],orders_enabled=False);pending.set_result(result)
            return original(intent,position)
        c.gateway.ensure_protection=protect
        self.cycle(c,plans,now)
        self.assertEqual(sum(g.sends for g in gateways.values()),1)
        self.assertNotIn(plans[1]['candidate_id'],c.seen)
        self.assertEqual(c.attempts.recent(1)[0]['status'],'PROTECTED_OPEN')

    def test_protection_failure_stops_admission_of_later_ready(self):
        c,plans,now,jobs,gateways,policy,pending,result=self.delayed()
        stop=b.BatchAdmission.stop
        def stopped(admission,*a,**kw):
            value=stop(admission,*a,**kw)
            if not pending.done():pending.set_result(result)
            return value
        c.gateway.ensure_protection=lambda *a:(_ for _ in ()).throw(ValueError('fixture unprotected'))
        c.gateway.emergency_close=lambda order,position,**kw:gateways[order['symbol']].emergency_close(order,position,**kw)
        with patch.object(b.BatchAdmission,'stop',stopped):self.cycle(c,plans,now)
        self.assertEqual(sum(g.sends for g in gateways.values()),1)
        self.assertTrue(c.last_batch['admission_stopped'])
        self.assertNotIn(plans[1]['candidate_id'],c.seen)
        self.assertEqual(gateways[plans[0]['symbol']].exits,1)

    def test_status_reflects_operator_pause_during_cohort(self):
        c,plans,now,jobs,gateways,policy,pending,result=self.delayed()
        c.published_ms=0;c.last_result=None
        c.gateway.client=SimpleNamespace(read_metrics=lambda:{})
        original=c.gateway.ensure_protection
        def protect(intent,position):
            policy[0]=dict(policy[0],orders_enabled=False);pending.set_result(result)
            return original(intent,position)
        c.gateway.ensure_protection=protect
        with patch.object(m,'atomic') as publish:self.cycle(c,plans,now)
        status=publish.call_args.args[1]
        self.assertEqual(status['state'],'ENTRY_DISABLED_RECOVERY_ONLY')
        self.assertFalse(status['orders_enabled'])
        self.assertEqual(c.attempts.recent(1)[0]['status'],'PROTECTED_OPEN')

    def test_unknown_entry_outcome_never_sends_ready_sibling(self):
        c,plans,now,jobs,gateways,policy,pending,result=self.delayed();writes=[]
        stop=b.BatchAdmission.stop
        def stopped(admission,*a,**kw):
            value=stop(admission,*a,**kw)
            if not pending.done():pending.set_result(result)
            return value
        def submit(request):writes.append(request['symbol']);raise OSError('fixture unknown write')
        c.gateway.submit_entry=submit
        with patch.object(b.BatchAdmission,'stop',stopped):self.cycle(c,plans,now)
        self.assertEqual(writes,[plans[0]['symbol']]);self.assertTrue(c.last_batch['admission_stopped'])
        self.assertNotIn(plans[1]['candidate_id'],c.seen)

    def test_source_failure_after_fill_drains_protection_and_records_completion(self):
        c,plans,now,jobs,gateways,policy,pending,result=self.delayed()
        entered=Event();release=Event();original=c.gateway.ensure_protection;stop=b.BatchAdmission.stop;calls=[0]
        def protect(intent,position):
            entered.set()
            if not release.wait(3):raise AssertionError('source failure abandoned protection')
            return original(intent,position)
        def stopped(admission,*a,**kw):value=stop(admission,*a,**kw);release.set();return value
        def source(*a,**kw):
            calls[0]+=1
            if calls[0]==1:return plans
            if not entered.wait(3):raise AssertionError('first fill did not reach protection')
            raise ValueError('fixture outbox unavailable')
        c.gateway.ensure_protection=protect
        with patch.object(b.BatchAdmission,'stop',stopped):
            with self.assertRaises(ValueError):self.cycle(c,plans,now,source)
        self.assertEqual(sum(g.sends for g in gateways.values()),1)
        self.assertEqual(c.attempts.recent(1)[0]['status'],'PROTECTED_OPEN')
        self.assertNotIn(plans[1]['candidate_id'],c.seen)

    def test_original_expiry_not_renewed_for_later_ready(self):
        c,plans,now,jobs,gateways,policy,pending,result=self.delayed()
        clock=[now];original=c.gateway.ensure_protection
        def protect(intent,position):
            clock[0]=plans[1]['expires_at_ms']+1;pending.set_result(result)
            return original(intent,position)
        c.gateway.ensure_protection=protect
        from execution_layer_v4.tests.test_successor_consumer_batch_v2 import granted_lock
        with patch.object(m,'milliseconds',side_effect=lambda:clock[0]),patch.object(m,'validate_activation'), \
            patch.object(m,'read_current',side_effect=lambda *a,**kw:[p for p in plans if clock[0]<p['expires_at_ms']]), \
            patch.object(m,'write_lock',granted_lock):c.cycle()
        self.assertEqual(sum(g.sends for g in gateways.values()),1)
        self.assertNotIn(plans[1]['candidate_id'],c.seen)

    def test_prefetch_credit_does_not_increase_http_requests_or_create_sync_fallback(self):
        c=m.Consumer.__new__(m.Consumer);c.full_universe=True;c.limits={'max_open_positions':10};c.gateway=SimpleNamespace()
        plans=[dict(candidate_id='0',symbol='P0USDT',prepared_at_ms=900,expires_at_ms=20000)]
        with patch.object(m,'milliseconds',return_value=1000):
            self.assertEqual(c.start_initial_reads(plans,max_jobs=0),{})
            with self.assertRaises(ValueError):c.start_initial_reads(plans,max_jobs=11)
        self.assertFalse(hasattr(c,'initial_read_pool'))

"""Actual unchanged Consumer cycle, fake exchange, deterministic source clock."""
from concurrent.futures import Future
from unittest import TestCase
from unittest.mock import patch
from execution_layer_v4 import successor_demo_consumer_v2 as module
from execution_layer_v4.tests.test_successor_consumer_batch_v2 import granted_lock


class SchedulingTests(TestCase):
    def simulate(self,hold_ms):
        from execution_layer_v4.tests.test_successor_consumer_parallel_v2 import ConsumerParallelTests
        owner,plans,now,jobs,gateways,current_policy=ConsumerParallelTests.case(self,2)
        current=[now];timeline=[]
        a,b=plans;original_b=jobs[b['candidate_id']].result()
        pending=Future();jobs[b['candidate_id']]=pending
        original_protect=owner.gateway.ensure_protection
        original_market=owner.gateway.market
        owner.dispatcher.clock=lambda:current[0]
        def quote(symbol,**kwargs):
            return dict(original_market(symbol,**kwargs),observed_at_ms=current[0])
        owner.gateway.market=quote
        def protect(intent,position):
            if intent['symbol']==a['symbol']:
                pending.set_result(original_b)
                timeline.append(dict(event='SECOND_READ_READY_DURING_FIRST_PROTECTION',at=current[0],
                    second_seen=b['candidate_id'] in owner.seen))
                current[0]+=hold_ms
            result=original_protect(intent,position)
            timeline.append(dict(event='PROTECTION_FINISHED',symbol=intent['symbol'],at=current[0]))
            return result
        owner.gateway.ensure_protection=protect
        def outbox(*args,**kwargs):return [p for p in plans if current[0]<p['expires_at_ms']]
        with patch.object(module,'milliseconds',side_effect=lambda:current[0]),patch.object(module,'validate_activation'), \
            patch.object(module,'read_current',side_effect=outbox),patch.object(module,'write_lock',granted_lock):
            owner.cycle()
            timeline.append(dict(event='FIRST_CYCLE_RETURNED',at=current[0],
                second_seen=b['candidate_id'] in owner.seen,second_read_ready=pending.done()))
            first_sends=sum(g.sends for g in gateways.values())
            owner.cycle()
        return dict(hold_ms=hold_ms,timeline=timeline,source_expiry=b['expires_at_ms'],
            first_cycle_entry_sends=first_sends,total_entry_sends=sum(g.sends for g in gateways.values()),
            second_attempted=b['candidate_id'] in owner.seen,
            completed_attempt_statuses=[r['status'] for r in owner.attempts.recent()],
            first_fill_protection_drained=True,exchange_requests=0,real_exchange_writes=0,
            synthetic_clock=True,observed_live_cause_proved=False)

    def test_ready_job_waits_for_first_protection(self):
        r=self.simulate(3000)
        self.assertFalse(r['timeline'][0]['second_seen'])
        self.assertFalse(r['timeline'][-2]['second_seen'])
        self.assertEqual(r['first_cycle_entry_sends'],1)
        self.assertEqual(r['total_entry_sends'],2)
        self.assertEqual(r['completed_attempt_statuses'],['PROTECTED_OPEN','PROTECTED_OPEN'])

    def test_ready_job_can_expire_while_prior_fill_is_safely_protected(self):
        r=self.simulate(16000)
        self.assertTrue(r['timeline'][0]['at']<r['source_expiry'])
        self.assertTrue(r['timeline'][-1]['at']>=r['source_expiry'])
        self.assertEqual(r['total_entry_sends'],1)
        self.assertFalse(r['second_attempted'])
        self.assertEqual(r['completed_attempt_statuses'],['PROTECTED_OPEN'])

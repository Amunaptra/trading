"""Only an initial GET failure is local; uncertain settings writes still abort."""
from contextlib import contextmanager
from unittest import TestCase
from unittest.mock import patch
from execution_layer_v4 import successor_demo_consumer_v2 as consumer
from execution_layer_v4.successor_demo_gateway_v2 import InitialConfigurationReadUnavailable
from execution_layer_v4.tests import test_successor_configure_exact_v2 as exact
from execution_layer_v4.tests import test_successor_consumer_parallel_v2 as parallel


class ConfigReadIsolationTests(TestCase):
    def gateway(self,values):
        fixture=exact.ExactConfigureTests();self.addCleanup(fixture.doCleanups)
        return fixture.gateway(values)

    def test_initial_read_timeout_is_typed_and_no_write_was_attempted(self):
        g=self.gateway([dict(ok=False,error=dict(code='ReadTimeout'))])
        with self.assertRaises(InitialConfigurationReadUnavailable):g.configure('ETHUSDT',20)
        g.client.set_margin_type.assert_not_called();g.client.set_leverage.assert_not_called()

    def test_failed_readback_after_settings_write_is_never_local(self):
        g=self.gateway([exact.config(leverage=10),dict(ok=False,error=dict(code='ReadTimeout'))])
        try:g.configure('ETHUSDT',20)
        except ValueError as exc:self.assertNotIsInstance(exc,InitialConfigurationReadUnavailable)
        else:self.fail('unverified readback accepted')
        g.client.set_leverage.assert_called_once()

    def test_failed_settings_post_is_never_local_or_retried(self):
        g=self.gateway([exact.config(leverage=10)])
        g.client.set_leverage.return_value=dict(ok=False,error=dict(code='ReadTimeout'))
        try:g.configure('ETHUSDT',20)
        except ValueError as exc:self.assertNotIsInstance(exc,InitialConfigurationReadUnavailable)
        else:self.fail('unverified settings write accepted')
        g.client.set_leverage.assert_called_once()

    def test_deadline_scope_is_only_initial_get_never_settings_write(self):
        g=self.gateway([exact.config(leverage=10),exact.config()]);scoped=[False];deadlines=[]
        @contextmanager
        def window(deadline):
            deadlines.append(deadline);scoped[0]=True
            try:yield
            finally:scoped[0]=False
        g.client.read_deadline=window
        original=g.client.demo_get.side_effect;values=iter(original)
        states=[]
        def read(*args,**kwargs):states.append(scoped[0]);return next(values)
        g.client.demo_get.side_effect=read
        def write(*args):self.assertFalse(scoped[0]);return dict(ok=True,data={})
        g.client.set_leverage.side_effect=write
        result=g.configure('ETHUSDT',20,deadline_ms=14999)
        self.assertEqual(deadlines,[14999]);self.assertEqual(states,[True,False])
        self.assertEqual(result['configuration_writes'],1)

    def test_actual_two_candidate_batch_keeps_healthy_sibling(self):
        fixture=parallel.ConsumerParallelTests();self.addCleanup(fixture.doCleanups)
        owner,plans,now,jobs,gateways,_=fixture.case(2);bad=plans[0]['symbol']
        def configure(symbol,leverage,*,deadline_ms):
            self.assertEqual(deadline_ms,plans[0]['expires_at_ms']-1000)
            if symbol==bad:raise InitialConfigurationReadUnavailable('demo_read_or_write_failed:ReadTimeout')
        owner.gateway.configure.side_effect=configure
        fixture.cycle(owner,plans,now)
        results={r['symbol']:r for r in owner.attempts.recent()}
        rejected=results[bad]
        self.assertEqual(rejected['status'],'INITIAL_CONFIGURATION_READ_UNAVAILABLE')
        self.assertEqual(rejected['read_error_code'],'ReadTimeout')
        self.assertFalse(rejected['configuration_write_attempted']);self.assertFalse(rejected['entry_write_attempted'])
        self.assertEqual(results[plans[1]['symbol']]['status'],'PROTECTED_OPEN')
        self.assertFalse(owner.last_batch['admission_stopped'])
        self.assertEqual(len(owner.ledger.active()),1)
        self.assertEqual(sum(g.sends for g in gateways.values()),1)

    def test_unknown_write_still_aborts_batch_and_drains_protection(self):
        fixture=parallel.ConsumerParallelTests();self.addCleanup(fixture.doCleanups)
        owner,plans,now,jobs,gateways,_=fixture.case(2)
        owner.gateway.configure.side_effect=ValueError('demo_read_or_write_failed:ReadTimeout')
        with self.assertRaises(ValueError):fixture.cycle(owner,plans,now)
        self.assertTrue(owner.last_batch['admission_stopped'])
        self.assertEqual(sum(g.sends for g in gateways.values()),0)

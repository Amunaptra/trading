"""Full-scope initial GET overlap, bounded jobs, original-expiry containment."""
from concurrent.futures import Future
from threading import Barrier
from unittest import TestCase
from unittest.mock import Mock, patch

from execution_layer_v4.successor_demo_consumer_v2 import Consumer
from execution_layer_v4 import successor_demo_consumer_v2 as module


class FullPrefetchTests(TestCase):
    def read_case(self):
        consumer,plan=self.timeout_owner()
        plan.update(entry_reference='100',stop_price='90',target_price='120',plan_hash='hash',side='long')
        consumer.source_policy={'max_cost_r':'1','min_net_target_r':'1'}
        policy=dict(mode='ACTIVE_DEMO',orders_enabled=True,selected_notional_usdt='100',
            per_trade_risk_ceiling_usdt='2.0',
            round_trip_slippage_allowance_bp='1',max_quote_age_ms=2000,
            max_entry_adverse_band_bp='20',max_demo_spread_bp='30',
            max_public_demo_basis_r='0.1',liquidation_buffer_r='1')
        future=Future();future.set_result((dict(taker_rate='0.001',commission_at_ms=1000,brackets=[],rules={}),{}))
        consumer.gateway.market.return_value=dict(observed_at_ms=1000,best_bid='100',best_ask='100')
        consumer.entry_authority_current=Mock(return_value=True)
        binding=dict(status='ALLOCATION_BINDING_PREPARED',allocation={'leverage':10},
                     binding={'entry_request':{'quantity':'1','price':'100'}})
        return consumer,plan,policy,future,binding

    @patch.object(module,'validate_activation')
    @patch.object(module,'validate_signal_plan',return_value=[])
    @patch.object(module,'milliseconds',return_value=1000)
    def test_wrapped_initial_api_errors_and_invalid_account_are_local_no_write(self,*_):
        from decimal import Decimal
        for failure in (ValueError('demo_read_or_write_failed:ReadTimeout'),OSError('offline'),
                        KeyError('missing'),TypeError('shape')):
            for prefetched in (True,False):
                consumer,plan=self.timeout_owner();future=Future();future.set_exception(failure)
                consumer.gateway.preparation.side_effect=failure
                result=consumer.prepare_and_dispatch(plan,policy={'mode':'ACTIVE_DEMO'},
                    initial_reads=future if prefetched else None)
                self.assertEqual(result['status'],'INITIAL_READ_UNAVAILABLE')
                self.assertFalse(result['exchange_write_attempted'])
                consumer.gateway.configure.assert_not_called();consumer.ledger.reserve.assert_not_called()
        consumer,plan,policy,future,binding=self.read_case()
        with patch.object(module,'account_facts',side_effect=ValueError('incomplete account')):
            self.assertEqual(consumer.prepare_and_dispatch(plan,policy=policy,initial_reads=future)['status'],
                             'INITIAL_READ_UNAVAILABLE')
        consumer.gateway.configure.assert_not_called()

    @patch.object(module,'validate_activation')
    @patch.object(module,'validate_signal_plan',return_value=[])
    @patch.object(module,'milliseconds',return_value=1000)
    def test_final_account_get_or_validation_failure_never_reserves_entry(self,*_):
        from decimal import Decimal
        for invalid_shape in (False,True):
            consumer,plan,policy,future,binding=self.read_case()
            if not invalid_shape:consumer.gateway.account.side_effect=ValueError('demo_read_or_write_failed:ReadTimeout')
            facts=[(set(),Decimal('1000')),ValueError('invalid final account')] if invalid_shape else [(set(),Decimal('1000'))]
            with patch.object(module,'account_facts',side_effect=facts), \
                    patch.object(module,'prepare_allocated_binding',return_value=binding):
                result=consumer.prepare_and_dispatch(plan,policy=policy,initial_reads=future)
            self.assertEqual(result['status'],'FINAL_ACCOUNT_READ_UNAVAILABLE')
            self.assertTrue(result['configuration_verified']);self.assertFalse(result['entry_write_attempted'])
            consumer.gateway.configure.assert_called_once();consumer.ledger.reserve.assert_not_called()
            consumer.dispatcher.dispatch_reserved.assert_not_called()

    @patch.object(module,'validate_activation')
    @patch.object(module,'validate_signal_plan',return_value=[])
    @patch.object(module,'milliseconds',return_value=1000)
    def test_initial_and_final_quote_failures_are_isolated_without_entry(self,*_):
        from decimal import Decimal
        for after_configure in (False,True):
            consumer,plan,policy,future,binding=self.read_case()
            error=ValueError('demo_stream_fresh_post_plan_quote_unavailable')
            consumer.gateway.market.side_effect=[consumer.gateway.market.return_value,error] if after_configure else error
            with patch.object(module,'account_facts',return_value=(set(),Decimal('1000'))), \
                    patch.object(module,'prepare_allocated_binding',return_value=binding):
                result=consumer.prepare_and_dispatch(plan,policy=policy,initial_reads=future)
            self.assertEqual(result['status'],'DEMO_QUOTE_READ_UNAVAILABLE')
            self.assertFalse(result['entry_write_attempted']);consumer.ledger.reserve.assert_not_called()
            self.assertEqual(consumer.gateway.configure.call_count,int(after_configure))

    @patch.object(module,'validate_activation')
    @patch.object(module,'validate_signal_plan',return_value=[])
    @patch.object(module,'milliseconds',return_value=1000)
    def test_real_cycle_wrapped_read_failure_does_not_abort_ready_sibling(self,*_):
        import tempfile
        from decimal import Decimal
        from pathlib import Path
        from execution_layer_v4.tests.test_successor_consumer_batch_v2 import granted_lock
        with tempfile.TemporaryDirectory() as folder:
            consumer,plan,policy,future,binding=self.read_case()
            failed=Future();failed.set_exception(ValueError('demo_read_or_write_failed:ReadTimeout'))
            first=dict(plan,candidate_id='first');second=dict(plan,candidate_id='second',symbol='P1USDT')
            consumer.root=Path(folder);consumer.runtime=Path(folder)
            consumer.activation=Mock(return_value=policy);consumer.seen=set();consumer.ledger.active.return_value=[]
            consumer.last_recovery=10**20;consumer.published_ms=10**20
            consumer.attempts=module.Attempts(Path(folder)/'attempts.sqlite3')
            consumer.start_initial_reads=Mock(return_value={'first':failed,'second':future})
            with patch.object(module,'read_current',return_value=[first,second]), \
                    patch.object(module,'write_lock',granted_lock), \
                    patch.object(module,'account_facts',return_value=(set(),Decimal('1000'))), \
                    patch.object(module,'prepare_allocated_binding',return_value=dict(status='REJECTED',reason='fixture_geometry')):
                consumer.cycle()
            results=consumer.attempts.recent()
            self.assertEqual({r['candidate_id']:r['status'] for r in results},
                             {'first':'INITIAL_READ_UNAVAILABLE','second':'REJECTED'})
            self.assertEqual(consumer.seen,{'first','second'})
            self.assertEqual(consumer.gateway.market.call_count,1)
            consumer.ledger.reserve.assert_not_called()

    @patch.object(module,'validate_activation')
    @patch.object(module,'validate_signal_plan',return_value=[])
    @patch.object(module,'milliseconds',return_value=1000)
    def test_configure_reservation_and_dispatch_errors_still_escape_read_boundary(self,*_):
        from decimal import Decimal
        for stage in ('configure','reserve','dispatch'):
            consumer,plan,policy,future,binding=self.read_case()
            if stage=='configure':consumer.gateway.configure.side_effect=ValueError('unknown settings ACK')
            elif stage=='reserve':consumer.ledger.reserve.side_effect=ValueError('reservation conflict')
            else:
                consumer.ledger.reserve.return_value=dict(status='RESERVED',reservation={})
                consumer.dispatcher.dispatch_reserved.side_effect=ValueError('unknown entry/protection')
            with patch.object(module,'account_facts',return_value=(set(),Decimal('1000'))), \
                    patch.object(module,'prepare_allocated_binding',return_value=binding):
                with self.assertRaises(ValueError):consumer.prepare_and_dispatch(plan,policy=policy,initial_reads=future)
            if stage!='dispatch':consumer.dispatcher.dispatch_reserved.assert_not_called()

    def test_error_code_projection_never_exposes_arbitrary_error_text(self):
        self.assertEqual(module.read_failure_code(ValueError('demo_read_or_write_failed:ReadTimeout')),'ReadTimeout')
        self.assertEqual(module.read_failure_code(ValueError('demo_read_or_write_failed:-4141')),'-4141')
        for error in (ValueError('signed request URL'),ValueError('demo_read_or_write_failed:secret?sig=abc'),
                      ValueError('demo_read_or_write_failed:'+('x'*65)),OSError('secret')):
            self.assertIsNone(module.read_failure_code(error))

    def timeout_owner(self):
        consumer=self.owner()
        consumer.symbols={'P0USDT','P1USDT'}
        consumer.membership='member';consumer.entry_policy='policy'
        consumer.settings={};consumer.dispatcher=Mock();consumer.ledger=Mock()
        plan=dict(self.plans(1)[0],membership_sha256='member',entry_policy_sha256='policy')
        return consumer,plan

    @patch.object(module,'validate_activation')
    @patch.object(module,'validate_signal_plan',return_value=[])
    @patch.object(module,'milliseconds',return_value=1000)
    def test_initial_timeout_is_rejection_without_any_write(self,clock,validate,activation):
        for prefetched in (True,False):
            consumer,plan=self.timeout_owner()
            future=Future();future.set_exception(TimeoutError('read exhausted'))
            consumer.gateway.preparation.side_effect=TimeoutError('read exhausted')
            result=consumer.prepare_and_dispatch(plan,policy={'mode':'ACTIVE_DEMO'},
                initial_reads=future if prefetched else None)
            self.assertEqual(result['status'],'INITIAL_READ_UNAVAILABLE')
            self.assertFalse(result['exchange_write_attempted'])
            consumer.gateway.configure.assert_not_called()
            consumer.ledger.reserve.assert_not_called()
            consumer.dispatcher.dispatch_reserved.assert_not_called()

    @patch.object(module,'validate_activation')
    @patch.object(module,'validate_signal_plan',return_value=[])
    @patch.object(module,'milliseconds',return_value=1000)
    def test_write_phase_timeout_is_not_swallowed_as_read_failure(self,clock,validate,activation):
        from decimal import Decimal
        consumer,plan=self.timeout_owner()
        plan.update(entry_reference='100',stop_price='90',target_price='120')
        policy=dict(mode='ACTIVE_DEMO',selected_notional_usdt='100',
            per_trade_risk_ceiling_usdt='2.0',
            round_trip_slippage_allowance_bp='1',max_quote_age_ms=2000,
            max_entry_adverse_band_bp='20',max_demo_spread_bp='30',
            max_public_demo_basis_r='0.1',liquidation_buffer_r='1')
        future=Future();future.set_result((dict(taker_rate='0.001',commission_at_ms=1000,brackets=[],rules={}),{}))
        consumer.gateway.market.return_value=dict(observed_at_ms=1000,best_bid='100',best_ask='100')
        consumer.entry_authority_current=Mock(return_value=True)
        consumer.gateway.configure.side_effect=TimeoutError('write ACK unknown')
        with patch.object(module,'account_facts',return_value=({},Decimal('1000'))), \
                patch.object(module,'prepare_allocated_binding',return_value=dict(
                    status='ALLOCATION_BINDING_PREPARED',allocation={'leverage':10})):
            with self.assertRaises(TimeoutError):
                consumer.prepare_and_dispatch(plan,policy=policy,initial_reads=future)
        consumer.gateway.configure.assert_called_once()
        consumer.ledger.reserve.assert_not_called()

    def test_initial_read_rejection_does_not_discard_ready_sibling(self):
        import tempfile
        from execution_layer_v4.tests.test_successor_consumer_batch_v2 import BatchSafetyTests,granted_lock
        with tempfile.TemporaryDirectory() as folder:
            consumer=BatchSafetyTests().make_consumer(folder,[])
            consumer.full_universe=True
            plans=[dict(candidate_id='first',symbol='BRUSDT'),dict(candidate_id='second',symbol='BTCUSDT')]
            ready={p['candidate_id']:Future() for p in plans}
            for future in ready.values():future.set_result(None)
            consumer.start_initial_reads=Mock(return_value=ready)
            consumer.prepare_and_dispatch.side_effect=[dict(status='INITIAL_READ_UNAVAILABLE',
                reason='initial_read_deadline_exhausted',exchange_write_attempted=False),
                dict(status='ACCOUNT_SYMBOL_OR_CAPACITY_BLOCKED')]
            with patch.object(module,'validate_activation'), \
                    patch.object(module,'read_current',return_value=plans), \
                    patch.object(module,'write_lock',granted_lock):
                consumer.cycle()
            self.assertEqual(consumer.prepare_and_dispatch.call_count,2)
            self.assertEqual(consumer.seen,{'first','second'})
            self.assertEqual(consumer.last_result['candidate_id'],'second')

    def owner(self, full=True):
        consumer=Consumer.__new__(Consumer)
        consumer.full_universe=full
        consumer.limits={'max_open_positions':10}
        consumer.gateway=Mock()
        self.addCleanup(lambda:getattr(consumer,'initial_read_pool',None)
            and consumer.initial_read_pool.shutdown(wait=True,cancel_futures=True))
        return consumer

    def plans(self, count=2, expires=20000):
        return [dict(symbol='P%dUSDT'%i,candidate_id=str(i),expires_at_ms=expires,prepared_at_ms=900)
                for i in range(count)]

    @patch('execution_layer_v4.successor_demo_consumer_v2.validate_signal_plan',return_value=[])
    @patch('execution_layer_v4.successor_demo_consumer_v2.milliseconds',return_value=1000)
    def test_two_initial_reads_overlap_without_exchange_writes(self,clock,validate):
        consumer=self.owner();barrier=Barrier(2)
        def read(symbol,deadline_ms,shared_rules=None):
            barrier.wait(timeout=2)
            return symbol,deadline_ms
        consumer.gateway.prerequisites.side_effect=read
        consumer.gateway.account.return_value={'initial_shared':True}
        jobs=consumer.start_initial_reads(self.plans())
        self.assertEqual([job.result(timeout=3) for job in jobs.values()],
            [(('P0USDT',19000),{'initial_shared':True}),(('P1USDT',19000),{'initial_shared':True})])
        consumer.gateway.configure.assert_not_called()
        consumer.gateway.account.assert_called_once_with(deadline_ms=19000)
        consumer.gateway.emergency_close.assert_not_called()

    @patch('execution_layer_v4.successor_demo_consumer_v2.validate_signal_plan',return_value=[])
    @patch('execution_layer_v4.successor_demo_consumer_v2.milliseconds',return_value=1000)
    def test_job_count_bounded_and_same_candidate_not_prepared_twice(self,clock,validate):
        consumer=self.owner();consumer.gateway.prerequisites.return_value={};consumer.gateway.account.return_value={}
        jobs=consumer.start_initial_reads(self.plans(20))
        self.assertEqual(len(jobs),10)
        for job in jobs.values():job.result(timeout=2)
        self.assertEqual(consumer.start_initial_reads(self.plans(20)),jobs)
        self.assertEqual(consumer.gateway.prerequisites.call_count,10)
        self.assertEqual(consumer.gateway.account.call_count,1)

    @patch('execution_layer_v4.successor_demo_consumer_v2.milliseconds',return_value=1000)
    def test_expired_jobs_do_not_read_or_extend_deadline(self,clock):
        consumer=self.owner()
        self.assertEqual(consumer.start_initial_reads(self.plans(expires=999)),{})
        consumer.gateway.preparation.assert_not_called()
        consumer.gateway.account.assert_not_called()

    def test_legacy_scope_unchanged(self):
        consumer=self.owner(full=False)
        self.assertEqual(consumer.start_initial_reads(self.plans()),{})
        consumer.gateway.preparation.assert_not_called()
        consumer.gateway.account.assert_not_called()

    @patch('execution_layer_v4.successor_demo_consumer_v2.validate_signal_plan',return_value=[])
    def test_later_prepared_plan_never_reuses_preplan_account(self,validate):
        consumer=self.owner();consumer.gateway.prerequisites.return_value={};consumer.gateway.account.return_value={}
        with patch('execution_layer_v4.successor_demo_consumer_v2.milliseconds',return_value=1000):
            jobs=consumer.start_initial_reads(self.plans(1))
            for job in jobs.values():job.result(timeout=2)
        later=dict(self.plans(1)[0],candidate_id='later',prepared_at_ms=1100)
        with patch('execution_layer_v4.successor_demo_consumer_v2.milliseconds',return_value=1200):
            jobs=consumer.start_initial_reads([later])
            for job in jobs.values():job.result(timeout=2)
        self.assertEqual(consumer.gateway.account.call_count,2)

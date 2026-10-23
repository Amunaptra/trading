"""Independent pause, prefetch-lock and bounded-dedupe regressions."""
from concurrent.futures import Future
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch

from execution_layer_v4 import successor_demo_consumer_v2 as module
from execution_layer_v4.tests import test_successor_consumer_batch_v2 as batch


class IndependentSafetyTests(unittest.TestCase):
    def preparation_owner(self):
        owner=module.Consumer.__new__(module.Consumer)
        owner.limits={'max_open_positions':10};owner.symbols={'BTCUSDT'}
        owner.membership='membership';owner.entry_policy='entry'
        owner.source_policy={'max_cost_r':1,'min_net_target_r':1}
        owner.gateway=Mock();owner.ledger=Mock();owner.dispatcher=Mock()
        owner.gateway.market.return_value=dict(observed_at_ms=1000,best_bid='99',best_ask='100')
        facts=dict(taker_rate='0.0004',commission_at_ms=1000,brackets={},rules={})
        future=Future();future.set_result((facts,{}))
        plan=dict(symbol='BTCUSDT',membership_sha256='membership',entry_policy_sha256='entry',
            synthetic_test=False,expires_at_ms=16000,prepared_at_ms=1000,
            entry_reference='100',stop_price='99',target_price='102',side='long')
        policy=dict(mode='ACTIVE_DEMO',orders_enabled=True,selected_notional_usdt='100',
            per_trade_risk_ceiling_usdt='2.0',
            round_trip_slippage_allowance_bp='6',max_quote_age_ms=2000,
            max_entry_adverse_band_bp=3,max_demo_spread_bp=20,max_public_demo_basis_r='.25',
            liquidation_buffer_r='1')
        prepared=dict(status='ALLOCATION_BINDING_PREPARED',allocation={'leverage':20},
            binding={'entry_request':dict(quantity='1',price='100')})
        return owner,plan,policy,prepared,future

    def test_entry_authority_natural_requires_exact_current_policy_and_enabled(self):
        owner,_,policy,_,_=self.preparation_owner()
        owner.activation=Mock(return_value=dict(policy))
        self.assertTrue(owner.entry_authority_current(policy,False))
        for current in (dict(policy,orders_enabled=False),dict(policy,mode='ENTRY_DISABLED'),
                        dict(policy,selected_notional_usdt='90')):
            owner.activation.return_value=current
            self.assertFalse(owner.entry_authority_current(policy,False))

    def test_pause_during_initial_get_prevents_configure_and_submit(self):
        owner,plan,policy,prepared,future=self.preparation_owner()
        owner.activation=Mock(return_value=dict(policy,orders_enabled=False))
        with patch.object(module,'milliseconds',return_value=1000),patch.object(module,'validate_activation'),\
                patch.object(module,'validate_signal_plan',return_value=[]),\
                patch.object(module,'account_facts',return_value=(set(),Decimal('1000'))),\
                patch.object(module,'prepare_allocated_binding',return_value=prepared):
            result=owner.prepare_and_dispatch(plan,policy=policy,initial_reads=future)
        self.assertEqual(result['status'],'OPERATOR_POLICY_CHANGED_NO_SUBMIT')
        owner.gateway.configure.assert_not_called()
        owner.ledger.reserve.assert_not_called()
        owner.dispatcher.dispatch_reserved.assert_not_called()

    def test_pause_after_configure_prevents_reservation_and_entry(self):
        owner,plan,policy,prepared,future=self.preparation_owner()
        owner.activation=Mock(side_effect=[dict(policy),dict(policy,orders_enabled=False)])
        with patch.object(module,'milliseconds',return_value=1000),patch.object(module,'validate_activation'),\
                patch.object(module,'validate_signal_plan',return_value=[]),\
                patch.object(module,'account_facts',return_value=(set(),Decimal('1000'))),\
                patch.object(module,'prepare_allocated_binding',return_value=prepared):
            result=owner.prepare_and_dispatch(plan,policy=policy,initial_reads=future)
        self.assertEqual(result['status'],'OPERATOR_POLICY_CHANGED_NO_SUBMIT')
        owner.gateway.configure.assert_called_once()
        owner.ledger.reserve.assert_not_called()
        owner.dispatcher.dispatch_reserved.assert_not_called()

    def test_unfinished_future_never_enters_write_lock_or_marks_seen(self):
        with tempfile.TemporaryDirectory() as folder:
            owner=batch.BatchSafetyTests().make_consumer(folder,[])
            owner.full_universe=True
            owner.published_ms=10**20;owner.last_recovery=10**20
            future=Future();owner.start_initial_reads=Mock(return_value={'first':future})
            plans=[dict(candidate_id='first',symbol='BRUSDT')]
            with patch.object(module,'validate_activation'),patch.object(module,'read_current',return_value=plans),\
                    patch.object(module,'write_lock',side_effect=AssertionError('GET must not hold account write lock')):
                owner.cycle()
            owner.prepare_and_dispatch.assert_not_called()
            self.assertEqual(owner.seen,set())

    def test_ready_future_may_dispatch_while_other_future_remains_pending(self):
        with tempfile.TemporaryDirectory() as folder:
            owner=batch.BatchSafetyTests().make_consumer(folder,[])
            owner.full_universe=True
            owner.published_ms=10**20;owner.last_recovery=10**20
            owner.prepare_and_dispatch.return_value={'status':'REJECTED'}
            completed=Future();completed.set_result(({},{}));unfinished=Future()
            owner.start_initial_reads=Mock(return_value={'first':unfinished,'second':completed})
            plans=[dict(candidate_id='first',symbol='BRUSDT'),dict(candidate_id='second',symbol='BTCUSDT')]
            with patch.object(module,'validate_activation'),patch.object(module,'read_current',return_value=plans),\
                    patch.object(module,'write_lock',batch.granted_lock):owner.cycle()
            owner.prepare_and_dispatch.assert_called_once_with(plans[1],policy=owner.activation.return_value,initial_reads=completed)
            self.assertEqual(owner.seen,{'second'})

    def test_dedupe_overflow_does_not_mark_unattempted_batch_tail(self):
        with tempfile.TemporaryDirectory() as folder:
            rows=[];owner=batch.BatchSafetyTests().make_consumer(folder,rows)
            owner.published_ms=10**20;owner.last_recovery=10**20
            owner.seen={str(i) for i in range(129)}
            def dispatch(plan,**kwargs):
                rows.append(dict(state='OUTCOME_UNKNOWN',symbol=plan['symbol']))
                return dict(status='OUTCOME_UNKNOWN_NO_RESUBMIT')
            owner.prepare_and_dispatch.side_effect=dispatch
            plans=[dict(candidate_id='first',symbol='BRUSDT'),dict(candidate_id='second',symbol='BTCUSDT')]
            with patch.object(module,'validate_activation'),patch.object(module,'read_current',return_value=plans),\
                    patch.object(module,'write_lock',batch.granted_lock):owner.cycle()
            self.assertEqual(owner.seen,{'first'})
            self.assertNotIn('second',owner.seen)

    def test_full_prefetch_bound_overflow_does_not_start_synchronous_get_under_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            owner=batch.BatchSafetyTests().make_consumer(folder,[])
            owner.full_universe=True;owner.limits={'max_open_positions':10}
            owner.published_ms=10**20;owner.last_recovery=10**20
            plans=[dict(candidate_id=str(i),symbol='P%dUSDT'%i) for i in range(11)]
            owner.start_initial_reads=Mock(return_value={str(i):Future() for i in range(10)})
            with patch.object(module,'validate_activation'),patch.object(module,'read_current',return_value=plans),\
                    patch.object(module,'write_lock',side_effect=AssertionError('unprefetched GET must not hold write lock')):
                owner.cycle()
            owner.prepare_and_dispatch.assert_not_called()
            self.assertEqual(owner.seen,set())


class RiskCeilingWiringTests(IndependentSafetyTests):
    def test_wide_stop_plan_is_prepared_with_capped_notional_not_selected_notional(self):
        owner,plan,policy,prepared,future=self.preparation_owner()
        plan=dict(plan,entry_reference='100',stop_price='93.39')
        owner.activation=Mock(return_value=dict(policy))
        captured={}
        def fake_prepare_allocated_binding(**kwargs):
            captured['requested_notional_usdt']=kwargs['requested_notional_usdt']
            return prepared
        with patch.object(module,'milliseconds',return_value=1000),patch.object(module,'validate_activation'),\
                patch.object(module,'validate_signal_plan',return_value=[]),\
                patch.object(module,'account_facts',return_value=(set(),Decimal('1000'))),\
                patch.object(module,'prepare_allocated_binding',side_effect=fake_prepare_allocated_binding):
            owner.prepare_and_dispatch(plan,policy=policy,initial_reads=future)
        self.assertLess(Decimal(captured['requested_notional_usdt']),Decimal('100'))


class StrategyHealthGateTests(IndependentSafetyTests):
    def test_quarantined_strategy_health_blocks_natural_entry_authority(self):
        owner,_,policy,_,_=self.preparation_owner()
        owner.activation=Mock(return_value=dict(policy))
        owner.strategy_health={'state':'QUARANTINED','reasons':['expectancy_below_floor']}
        self.assertFalse(owner.entry_authority_current(policy,False))

    def test_normal_strategy_health_does_not_block_natural_entry_authority(self):
        owner,_,policy,_,_=self.preparation_owner()
        owner.activation=Mock(return_value=dict(policy))
        owner.strategy_health={'state':'NORMAL','reasons':[]}
        self.assertTrue(owner.entry_authority_current(policy,False))

    def test_quarantine_never_blocks_the_synthetic_controlled_test_path(self):
        owner,_,policy,_,_=self.preparation_owner()
        owner.strategy_health={'state':'QUARANTINED','reasons':['expectancy_below_floor']}
        synthetic_policy=dict(policy,mode='CONTROLLED_DEMO_TEST')
        self.assertTrue(owner.entry_authority_current(synthetic_policy,True))

    def test_missing_strategy_health_attribute_does_not_block_entry(self):
        # Defensive default: a bare Consumer that never ran a cycle() yet
        # must not be falsely treated as quarantined.
        owner,_,policy,_,_=self.preparation_owner()
        owner.activation=Mock(return_value=dict(policy))
        self.assertFalse(hasattr(owner,'strategy_health'))
        self.assertTrue(owner.entry_authority_current(policy,False))


if __name__=='__main__':unittest.main()

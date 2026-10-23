"""Offline tests for all-Public preparation and scope-only deploy invariants."""
from copy import deepcopy
from pathlib import Path
import sqlite3
import unittest

from tools.prepare_successor_full_universe import eligibility_evidence
from tools.deploy_successor_full_universe import (compose, validate_file_list, DEFAULT_FILES,
    ROOT, CROOT, OLD, OLDRES, OLDMARKET, NEW, NEWRES, NEWMARKET)
from tools.verify_successor_full_universe import snapshot_checks
from tools.test_successor_full_universe_demo import long_plan, cleanup_owned_test
from unittest.mock import Mock


class FullUniverseOpsTests(unittest.TestCase):
    def old_compose(self):
        paths = (OLD, OLDRES, OLDMARKET)
        return dict(services=dict(feed=dict(command=['python3', '-m',
            'research_lab.cpc_successor_v1.run_coverage_feed_v2', '--membership', CROOT+'/'+OLD,
            '--resources', CROOT+'/'+OLDRES, '--market-policy', CROOT+'/'+OLDMARKET],
            restart='unless-stopped', mem_limit='1g', cpus=2, read_only=True, pids_limit=64,
            volumes=[str(ROOT/p)+':'+CROOT+'/'+p+':ro' for p in paths])))

    def test_compose_scope_only(self):
        old = self.old_compose()
        saved = deepcopy(old)
        result = compose(old)
        self.assertEqual(old, saved)
        feed = result['services']['feed']
        self.assertEqual((feed['mem_limit'], feed['cpus'], feed['read_only'], feed['pids_limit']), ('2g', 4, True, 64))
        self.assertIn(CROOT+'/'+NEW, feed['command'])
        self.assertIn(CROOT+'/'+NEWRES, feed['command'])
        self.assertIn(CROOT+'/'+NEWMARKET, feed['command'])

    def test_compose_refuses_unknown_safety_or_owner(self):
        for key, value in (('read_only', False), ('cpus', 8), ('restart', 'always')):
            old = self.old_compose()
            old['services']['feed'][key] = value
            with self.assertRaises(ValueError):
                compose(old)
        old = self.old_compose()
        old['services']['collector'] = {}
        with self.assertRaises(ValueError):
            compose(old)

    def test_no_state_or_risk_targets(self):
        self.assertEqual(validate_file_list(DEFAULT_FILES), DEFAULT_FILES)
        for name in ('../settings.json', 'execution_layer_v4/runtime/reservations.json',
                     'execution_layer_v4/config/settings.json', '/tmp/out.py'):
            with self.assertRaises(ValueError):
                validate_file_list(DEFAULT_FILES+[name])

    def test_missing_eligibility_never_filters_watch(self):
        class Store:
            pass
        store = Store()
        store.db = sqlite3.connect(':memory:')
        store.db.execute('CREATE TABLE observations(kind TEXT,symbol TEXT,event INTEGER,payload TEXT)')
        result = eligibility_evidence(store, ['BTCUSDT', 'NEWUSDT'], {'BTCUSDT'}, 1700000000000)
        self.assertEqual(result['monitored_count'], 2)
        self.assertEqual(result['excluded_from_watch_count'], 0)
        self.assertEqual(result['preparation_eligible_count'], 0)
        self.assertEqual(result['reason_counts']['DEMO_TRADING_PERPETUAL_UNSUPPORTED'], 1)
        self.assertEqual(result['reason_counts']['CANONICAL_CLOSED_1H_HISTORY_INSUFFICIENT_OR_GAPPED'], 2)
        store.db.close()

    def snapshots(self):
        member = dict(symbols=['BTCUSDT', 'NEWUSDT'], membership_sha256='a'*64)
        resource = dict(queue_rows=8192, queue_bytes=33554432, max_close_delay_ms=15000)
        source = dict(generated_at_ms=100000, symbols=member['symbols'], membership_sha256='a'*64,
            connected=True, subscription_acknowledged=True, missing_current_closed_symbols=[],
            missing_context_symbols=['NEWUSDT'], context_errors={'NEWUSDT':'insufficient_history'},
            resource_profile=resource, audit=dict(uncommitted_rows=10, uncommitted_bytes=5000),
            orders_enabled=False, exchange_writes=0, health_state='DEGRADED')
        consumer = dict(generated_at_ms=100000, membership_sha256='a'*64, symbol_count=2,
            original_deadline_ms=15000, source_handoff_state='CURRENT_OUTBOX_VALIDATED', active_reservations=[])
        return member, resource, source, consumer

    def test_documented_missing_context_does_not_block_whole_evren(self):
        result = snapshot_checks(*self.snapshots(), 101000)
        self.assertTrue(result['accepted'])
        self.assertEqual(result['context_ready_count'], 1)
        self.assertEqual(result['context_unavailable_reason_counts'], {'insufficient_history':1})

    def test_stale_mismatched_or_unbounded_source_refused(self):
        for modify in (lambda s,c:s.update(generated_at_ms=1), lambda s,c:s.update(symbols=['BTCUSDT']),
                       lambda s,c:c.update(original_deadline_ms=30000),
                       lambda s,c:s['audit'].update(uncommitted_rows=8193),
                       lambda s,c:c.update(active_reservations=[{'recovery_required':True}])):
            member, resource, source, consumer = self.snapshots()
            modify(source, consumer)
            self.assertFalse(snapshot_checks(member, resource, source, consumer, 101000)['accepted'])

    def test_synthetic_long_preserves_exact_deadline_and_provenance(self):
        from research_lab.cpc_successor_v1.signal_plan_v2 import digest
        plan = dict(synthetic_test=True, economic_validation=False, symbol='ETHUSDT', side='short',
                    close_time=100000, prepared_at_ms=100500, expires_at_ms=115000, plan_hash='old')
        result = long_plan(plan, {'best_ask':'100', 'best_bid':'99.99'}, '.01')
        self.assertEqual(plan['side'], 'short')
        self.assertEqual(result['side'], 'long')
        self.assertEqual(result['expires_at_ms'], plan['expires_at_ms'])
        self.assertEqual(result['prepared_at_ms'], plan['prepared_at_ms'])
        self.assertEqual(result['stop_price'], '99.00')
        self.assertEqual(result['plan_hash'], digest({k:v for k,v in result.items() if k != 'plan_hash'}))
        with self.assertRaises(ValueError):
            long_plan(dict(plan, synthetic_test=False), {'best_ask':'100'}, '.01')

    def cleanup_fixture(self, active=True):
        instance = Mock()
        instance.full_test_plan = {'candidate_id':'controlled'}
        row = dict(candidate_id='controlled', symbol='ETHUSDT', state='FILLED',
                   entry_order={'side':'BUY'}, verified_protection=[{'algoId':7}, {'algoId':8}])
        instance.ledger.active.return_value = [row] if active else []
        instance.full_test_owned_row = row
        instance.full_test_cancel_attempts = set()
        instance.gateway.position.return_value = {'positionAmt':'0'}
        instance.gateway.find_exit.return_value = {'status':'FILLED'}
        instance.gateway.client.open_algo_orders.return_value = {'ok':True, 'data':[]}
        return instance

    def test_post_error_flat_closed_cleanup_never_repeats_exit(self):
        instance = self.cleanup_fixture(active=False)
        result = cleanup_owned_test(instance)
        self.assertEqual(result['status'], 'OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED')
        instance.gateway.emergency_close.assert_not_called()
        instance.ledger.save_closure.assert_not_called()

    def test_unknown_reservation_never_blindly_closes(self):
        instance = self.cleanup_fixture()
        instance.ledger.active.return_value[0]['state'] = 'OUTCOME_UNKNOWN'
        result = cleanup_owned_test(instance)
        self.assertEqual(result['status'], 'UNKNOWN_OR_UNPROTECTED_REQUIRES_DURABLE_RECOVERY')
        instance.gateway.position.assert_not_called()
        instance.gateway.emergency_close.assert_not_called()

    def test_uncertain_cancel_is_never_repeated(self):
        instance = self.cleanup_fixture()
        instance.full_test_cancel_attempts = {7}
        instance.gateway.client.open_algo_orders.return_value = {'ok':True, 'data':[{'algoId':7}, {'algoId':99}]}
        result = cleanup_owned_test(instance)
        self.assertEqual(result['status'], 'FLAT_OWN_LEG_CANCEL_UNCERTAIN_NO_RETRY')
        self.assertEqual(result['remaining_owned_algo_ids'], [7])
        instance.gateway.client.cancel_algo_order.assert_not_called()

    def test_closed_test_nonflat_cannot_close_later_position(self):
        instance = self.cleanup_fixture(active=False)
        instance.gateway.position.return_value = {'positionAmt':'1'}
        result = cleanup_owned_test(instance)
        self.assertEqual(result['status'], 'CLOSED_TEST_LEDGER_NONFLAT_NO_SECOND_EXIT')
        instance.gateway.emergency_close.assert_not_called()


if __name__ == '__main__':
    unittest.main()

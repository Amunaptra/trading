"""Bounded stop steps, actual journal/manager and Linux shared-lock handoff."""
from contextlib import nullcontext, redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
import signal
import threading
import time
import unittest
from unittest.mock import Mock, patch

from execution_layer_v4 import profit_lock_mirror_once as manager
from execution_layer_v4.src import successor_management_steps_v2 as steps
from execution_layer_v4.src.lifecycle_publication_guard import ReadEpoch, fingerprint
from execution_layer_v4.tests import test_successor_stop_moves_v2 as journal_fixtures


class ManagementStepTests(unittest.TestCase):
    case = journal_fixtures.StopMoveTests.case

    def settings(self, ledger):
        return dict(runtime_dir=str(ledger.path.parent), apply_stop_update_enabled=True,
            profit_lock_mirror={'apply_stop_update': True})

    def step(self, ledger, pos, row, client):
        client.position_risk.return_value = dict(ok=True, data=[pos])
        with patch.object(manager, 'BinanceClient', return_value=client), \
                patch.object(steps, 'bounded_deadline', return_value=nullcontext()):
            return steps.execute_stop_step(manager, self.settings(ledger), row, {})

    def test_real_stop_step_commits_exact_owner_and_keeps_initial_protection_both_sides(self):
        for side in ('long', 'short'):
            ledger, identity, meta, pos, req, row, client, order = self.case(side)
            original = copy.deepcopy(ledger.active()[0]['verified_protection'])
            result = self.step(ledger, pos, row, client)
            self.assertTrue(result['applied'], result)
            self.assertEqual(result['budget_seconds'], 15)
            self.assertEqual(ledger.active()[0]['verified_protection'], original)
            client.submit_algo_order.assert_called_once(); client.cancel_algo_order.assert_not_called()

    def test_unknown_outcome_reopens_exact_identity_without_second_post(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        client.submit_algo_order.side_effect = TimeoutError('unknown')
        self.assertFalse(self.step(ledger, pos, row, client)['applied'])
        pending = ledger.active()[0]['pending_stop_move']
        row['profit_lock'] = {}
        order.update(pending['request'], algoId=98, algoStatus='NEW')
        result = self.step(ledger, pos, row, client)
        self.assertTrue(result['applied']); self.assertEqual(result['reason'], 'exact_pending_stop_recovery')
        client.submit_algo_order.assert_called_once()

    def test_deadline_is_not_swallowed_as_exception_and_leaves_claim_recoverable(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        client.submit_algo_order.side_effect = steps.StopStepDeadline()
        result = self.step(ledger, pos, row, client)
        self.assertEqual(result['reason'], 'bounded_stop_step_deadline')
        self.assertFalse(result['applied']); self.assertIn('pending_stop_move', ledger.active()[0])
        client.cancel_algo_order.assert_not_called()

    def test_fresh_closed_or_changed_side_position_never_claims_or_posts(self):
        for amount in ('0', '-1'):
            ledger, identity, meta, pos, req, row, client, order = self.case()
            result = self.step(ledger, dict(pos, positionAmt=amount), row, client)
            self.assertFalse(result['applied']); self.assertNotIn('pending_stop_move', ledger.active()[0])
            client.submit_algo_order.assert_not_called()

    def test_fresh_stop_breach_requests_original_safety_path_not_short_deadline_close(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        result = self.step(ledger, dict(pos, markPrice=str(float(req['triggerPrice'])-.001)), row, client)
        self.assertTrue(result['requires_legacy']); client.submit_algo_order.assert_not_called()
        client.submit_order.assert_not_called()

    def test_normal_stop_eligible_but_all_legacy_safety_cases_preserve_original_path(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        settings = self.settings(ledger)
        self.assertTrue(steps.eligible(manager, settings, [row], []))
        for changed in (dict(row, management_legacy_required=True), dict(row, llm_invalidation_guard={'active': True}),
                dict(row, markPrice=row['current_stop']), dict(row, plan_meta=dict(meta, engine='legacy')),
                dict(row, profit_lock={'recommended_stop_update': {'emergency_close': True}})):
            self.assertFalse(steps.eligible(manager, settings, [changed], []))
        self.assertFalse(steps.eligible(manager, settings, [row], [{}]))
        self.assertFalse(steps.eligible(manager, settings, [row]*11, []))
        self.assertFalse(steps.eligible(manager, dict(settings, profit_lock_mirror=dict(settings['profit_lock_mirror'],
            cancel_old_stop_after_verified_update=True)), [row], []))

    def test_admission_55_seconds_vs_original_100_preserves_same_entry_corridor(self):
        fast = [s for s in range(300) if manager.management_write_admitted(s, steps.BUDGET_SECONDS)]
        legacy = [s for s in range(300) if manager.management_write_admitted(s)]
        self.assertEqual((fast[0], fast[-1], 300-len(fast)), (20, 264, 55))
        self.assertEqual((legacy[0], legacy[-1], 300-len(legacy)), (20, 219, 100))
        self.assertTrue(set(legacy) < set(fast))

    def test_post_action_projection_uses_exact_owned_new_stop_not_stale_or_foreign(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        self.assertTrue(self.step(ledger, pos, row, client)['applied'])
        owner = ledger.active()[0]
        original = dict(source_plan=dict(meta, symbol=row['symbol']), position=pos,
            protection=dict(current_stop=row['current_stop']))
        foreign = dict(order, algoId=999, clientAlgoId='foreign', triggerPrice='100000')
        history = dict(ok=True, data=[foreign, *owner['protection_history']])
        refreshed = steps.refresh_owned_stop(manager, original, history, owner, pos)
        self.assertEqual(refreshed['protection']['current_stop'], order['triggerPrice'])
        self.assertEqual(original['protection']['current_stop'], row['current_stop'])
        self.assertEqual(refreshed['protection']['stop_orders'][0]['algoId'], 98)

    def test_post_action_projection_rejects_wrong_owner_or_terminal_only_history(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        self.assertTrue(self.step(ledger, pos, row, client)['applied'])
        owner = ledger.active()[0]; original = dict(source_plan=dict(meta, symbol=row['symbol']))
        with self.assertRaises(ValueError):
            steps.refresh_owned_stop(manager, original, dict(ok=True, data=[dict(order, algoStatus='FINISHED')]), owner, pos)
        original['source_plan']['entry_order_id'] = 999
        with self.assertRaises(ValueError):
            steps.refresh_owned_stop(manager, original, dict(ok=True, data=[order]), owner, pos)


@unittest.skipUnless(os.name == 'posix', 'real Linux flock/alarm required in actual manager image')
class LinuxManagementStepTests(unittest.TestCase):
    case = ManagementStepTests.case
    settings = ManagementStepTests.settings
    step = ManagementStepTests.step
    def epoch_factory(self, ledger):
        return lambda *a, **kw: ReadEpoch(*a, **kw, lock_path=ledger.path.parent/'write.lock')

    def test_real_alarm_escapes_transport_exception_handler_and_restores_signal_state(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        client.position_risk.return_value = dict(ok=True, data=[pos])
        before = signal.getsignal(signal.SIGALRM)
        original_deadline = steps.bounded_deadline
        def blocking_post(sent):
            # Exercise the actual transport boundary, not host-dependent SQLite
            # setup latency before POST. Keep the production alarm handler.
            signal.setitimer(signal.ITIMER_REAL, .05)
            try: time.sleep(.5)
            except Exception: return dict(ok=False)
        client.submit_algo_order.side_effect = blocking_post
        with patch.object(manager, 'BinanceClient', return_value=client), \
                patch.object(steps, 'bounded_deadline', side_effect=lambda: original_deadline(15)):
            result = steps.execute_stop_step(manager, self.settings(ledger), row, {})
        self.assertEqual(result['reason'], 'bounded_stop_step_deadline')
        self.assertEqual(signal.getsignal(signal.SIGALRM), before)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0., 0.))
        pending = ledger.active()[0]['pending_stop_move']
        order.update(pending['request'], algoId=98, algoStatus='NEW')
        self.assertTrue(self.step(ledger, pos, row, client)['applied'])
        client.submit_algo_order.assert_called_once()

    def run_rows(self, ledger, rows, execute, *, phase=250, before=None):
        source = ledger.path.parent/'source.json'; source.write_text('{}')
        expected = {source: fingerprint(source)}
        if before: before(source)
        with patch.object(steps, 'ReadEpoch', side_effect=self.epoch_factory(ledger)), \
                patch.object(steps, 'execute_stop_step', side_effect=execute) as call, \
                patch.object(steps.time, 'time', return_value=phase):
            results = steps.run_steps(manager, self.settings(ledger), rows, {}, expected,
                ledger.path, ledger.path.parent/'events.jsonl')
        return results, call

    def test_normal_steps_execute_in_old_blackout_and_recheck_corridor_per_symbol(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        results, call = self.run_rows(ledger, [row, row], lambda *a: dict(ok=True, applied=True))
        self.assertEqual(call.call_count, 2); self.assertTrue(all(r['applied'] for r in results))
        results, call = self.run_rows(ledger, [row], lambda *a: dict(ok=True), phase=270)
        self.assertEqual(results[0]['reason'], 'DEFERRED_CLOSE_CORRIDOR'); call.assert_not_called()

    def test_changed_source_cannot_authorize_any_stop_step(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        results, call = self.run_rows(ledger, [row], lambda *a: dict(ok=True), before=lambda p:p.write_text('changed'))
        self.assertEqual(results[0]['reason'], 'stop_step_source_changed'); call.assert_not_called()

    def test_other_v4_writer_acquires_shared_lock_between_symbols(self):
        import fcntl
        ledger, identity, meta, pos, req, row, client, order = self.case()
        source = ledger.path.parent/'source.json'; source.write_text('{}')
        expected = {source: fingerprint(source)}; ready = threading.Event(); acquired = threading.Event()
        lock_path = ledger.path.parent/'write.lock'
        def contender():
            if not ready.wait(2): return
            with lock_path.open('a') as stream:
                fcntl.flock(stream, fcntl.LOCK_EX)
                acquired.set()
        thread = threading.Thread(target=contender); thread.start()
        count = [0]
        def factory(*a, **kw):
            count[0] += 1
            if count[0] == 2: self.assertTrue(acquired.wait(2), 'group lock was not released')
            return ReadEpoch(*a, **kw, lock_path=lock_path)
        def execute(*a): ready.set(); return dict(ok=True, applied=True)
        with patch.object(steps, 'ReadEpoch', side_effect=factory), \
                patch.object(steps, 'execute_stop_step', side_effect=execute), \
                patch.object(steps.time, 'time', return_value=250):
            results = steps.run_steps(manager, self.settings(ledger), [row, row], {}, expected,
                ledger.path, ledger.path.parent/'events.jsonl')
        thread.join(2); self.assertFalse(thread.is_alive()); self.assertEqual(len(results), 2)

    def test_real_main_uses_short_steps_then_fresh_read_only_publication_not_second_apply(self):
        ledger, identity, meta, pos, req, row, client, order = self.case()
        root = ledger.path.parent; config = root/'config'; config.mkdir()
        settings = self.settings(ledger)
        settings['profit_lock_mirror'].update(position_state_paths=[str(root/'positions.json')], report_path=str(root/'report.json'))
        (config/'settings.json').write_text(json.dumps(settings))
        (config/'successor_demo_activation_v2.json').write_text(json.dumps({'execution_authority':'V4_DEMO_SUCCESSOR_V2'}))
        (root/'positions.json').write_text(json.dumps({'positions':[dict(symbol=row['symbol'], position=pos)]}))
        (root/'lifecycle_reconcile.json').write_text(json.dumps({'exchange_status':{
            'position_risk':{'ok':True},'open_orders':{'ok':True},'open_algo_orders':{'ok':True}}}))
        client.position_risk.return_value = dict(ok=True, data=[pos])
        fresh_row = dict(row, profit_lock={}, current_stop=req['triggerPrice'])
        def prepare(*_, **__):
            return ([fresh_row], [], []) if ledger.active()[0].get('last_stop_move') else ([row], [row], [])
        with patch.object(manager, 'ROOT', root), patch.object(manager, 'BinanceClient', return_value=client), \
                patch.object(manager, 'prepare_management_rows', side_effect=prepare) as reads, \
                patch.object(manager, 'apply_prepared_management', side_effect=AssertionError('legacy writer not allowed')), \
                patch.object(manager.time, 'time', return_value=250), \
                patch.object(steps, 'ReadEpoch', side_effect=self.epoch_factory(ledger)), \
                patch('execution_layer_v4.src.lifecycle_publication_guard.ReadEpoch', side_effect=self.epoch_factory(ledger)), \
                patch('sys.argv', ['manager', '--read-outside-write-lock']), redirect_stdout(io.StringIO()):
            status = manager.main()
        self.assertEqual(status, 0); self.assertEqual(reads.call_count, 2)
        self.assertTrue(reads.call_args.kwargs['refresh_owned_protection'])
        report = json.loads((root/'profit_lock_mirror.json').read_text())
        self.assertEqual(report['write_status'], 'BOUNDED_STOP_STEPS'); self.assertTrue(report['stop_updates'][0]['applied'])
        self.assertEqual(report['positions'][0]['current_stop'], req['triggerPrice'])
        self.assertEqual(len((root/'profit_lock_events.jsonl').read_text().splitlines()), 1)
        client.submit_algo_order.assert_called_once()


if __name__ == '__main__': unittest.main()

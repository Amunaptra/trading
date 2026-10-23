"""No-network preparation/corridor tests; actual epoch/flock races tested separately."""
import copy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
from decimal import Decimal
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock
from execution_layer_v4 import profit_lock_mirror_once as m


class ProfitLockPreparationTests(unittest.TestCase):
    def setUp(self):
        self.settings = {'apply_stop_update_enabled': True, 'profit_lock_mirror': {'apply_stop_update': True}}
        self.row = {'symbol': 'TESTUSDT', 'position': {'positionAmt': '2', 'markPrice': '100'},
                    'plan_snapshot': {'symbol': 'TESTUSDT', 'stop': '90', 'tp1': '120'}}
        self.mirror = {'status': 'mirrored', 'symbol': 'TESTUSDT', 'markPrice': '100',
                       'effective_stop_breach': '90', 'profit_lock': {}, 'lifecycle': {}}

    def prepare(self, mirror=None, history=None, live=None):
        client = Mock()
        client.position_risk.return_value = {'ok': True, 'data': []}
        client.all_algo_orders.return_value = history if history is not None else {'ok': True, 'data': []}
        if live is None:
            live = {'ok': True, 'row': {'symbol': 'TESTUSDT', 'positionAmt': '2', 'markPrice': '101'}}
        with patch.object(m, 'BinanceClient', return_value=client), \
                patch.object(m, 'live_position_context', return_value=live), \
                patch.object(m, 'mirror_row', return_value=mirror or self.mirror) as mirror_fn:
            result = m.prepare_management_rows(self.settings, [self.row], {})
        client.submit_order.assert_not_called()
        client.submit_algo_order.assert_not_called()
        client.position_risk.assert_called_once_with()
        return result, client, mirror_fn

    def test_idle_position_reads_but_never_enters_write_chain(self):
        original = copy.deepcopy(self.row)
        (prepared, actionable, errors), client, mirror = self.prepare()
        self.assertEqual(len(prepared), 1)
        self.assertEqual((actionable, errors), ([], []))
        client.all_algo_orders.assert_called_once_with('TESTUSDT', 100)
        self.assertEqual(mirror.call_args.args[0]['position']['markPrice'], '101')
        self.assertEqual(self.row, original)

    def test_recommendation_keeps_legacy_apply_verification(self):
        mirror = dict(self.mirror, profit_lock={'recommended_stop_update': {'new_stop': '95'}})
        (prepared, actionable, errors), _, _ = self.prepare(mirror)
        self.assertEqual(actionable, prepared)
        self.assertEqual(errors, [])

    def test_rejected_history_is_not_a_close_authority(self):
        (prepared, actionable, errors), _, _ = self.prepare(history={'ok': True, 'data': [{'algoStatus': 'REJECTED'}]})
        self.assertEqual(actionable, prepared)

    def test_failed_history_blocks_apply_not_silently_idle(self):
        (prepared, actionable, errors), _, _ = self.prepare(history={'ok': False})
        self.assertEqual((prepared, actionable), ([], []))
        self.assertEqual(errors[0]['reason'], 'rejected_history_read_incomplete')

    def test_closed_or_side_changed_position_never_prepares_write(self):
        (prepared, actionable, errors), client, _ = self.prepare(live={'ok': False, 'reason': 'position_closed_before_stop_update'})
        self.assertEqual((prepared, actionable), ([], []))
        self.assertEqual(len(errors), 1)
        client.all_algo_orders.assert_not_called()

    def test_breached_stop_and_tp2_guard_are_preserved(self):
        mirror = dict(self.mirror, markPrice='89')
        (prepared, actionable, _), _, _ = self.prepare(mirror)
        self.assertEqual(actionable, prepared)
        self.settings['profit_lock_mirror']['tp2_capture'] = {'enabled': True}
        (prepared, actionable, _), _, _ = self.prepare(dict(self.mirror, lifecycle={'tp2_hit': True}))
        self.assertEqual(actionable, prepared)

    def test_short_breach_and_invalidation_are_preserved(self):
        self.row['position']['positionAmt'] = '-2'
        live = {'ok': True, 'row': {'positionAmt': '-2', 'markPrice': '111'}}
        mirror = dict(self.mirror, markPrice='111', effective_stop_breach='110')
        (prepared, actionable, _), _, _ = self.prepare(mirror, live=live)
        self.assertEqual(actionable, prepared)
        (prepared, actionable, _), _, _ = self.prepare(dict(self.mirror, llm_invalidation_guard={'active': True}))
        self.assertEqual(actionable, prepared)

    def test_original_write_corridor_budget_unchanged(self):
        for phase in (0, 19, 220, 279, 299):
            self.assertFalse(m.management_write_admitted(phase))
        for phase in (20, 100, 219):
            self.assertTrue(m.management_write_admitted(phase))

    def test_idle_report_does_not_inherit_write_blackout(self):
        with patch.object(m.time, 'time', return_value=270), patch.object(m, 'apply_recommended_stop_updates') as apply:
            self.assertEqual(m.apply_prepared_management(self.settings, [], {}, []), ([], 'NO_ACTION_REQUIRED'))
        apply.assert_not_called()

    def test_actual_action_deferral_explicit_not_fake_applied(self):
        with patch.object(m.time, 'time', return_value=270), patch.object(m, 'apply_recommended_stop_updates') as apply:
            self.assertEqual(m.apply_prepared_management(self.settings, [self.mirror], {}, []), ([], 'DEFERRED_CLOSE_CORRIDOR'))
        apply.assert_not_called()

    def test_failed_read_prevents_all_actions(self):
        with patch.object(m, 'apply_recommended_stop_updates') as apply:
            self.assertEqual(m.apply_prepared_management(self.settings, [self.mirror], {}, [{}]), ([], 'PRIVATE_READ_INCOMPLETE'))
        apply.assert_not_called()

    def test_apply_uses_original_chain_and_bounded_alarm(self):
        with patch.object(m.time, 'time', return_value=100), \
                patch.object(m, 'signal', SimpleNamespace(ITIMER_REAL=0, setitimer=Mock(return_value=(0, 0)))) as signals, \
                patch.object(m, 'apply_recommended_stop_updates', return_value=[{'verified': True}]) as apply:
            result = m.apply_prepared_management(self.settings, [self.mirror], {}, [])
        self.assertEqual(result, ([{'verified': True}], 'APPLY_CHAIN_EXECUTED'))
        apply.assert_called_once_with(self.settings, [self.mirror], {})
        self.assertEqual(signals.setitimer.call_count, 2)
        self.assertEqual(signals.setitimer.call_args_list[0].args[1], 60)
        self.assertEqual(signals.setitimer.call_args_list[1].args[1:], (0, 0))

    def test_ten_positions_get_preparation_is_bounded_parallel(self):
        rows = [dict(self.row, symbol=f'TEST{i}USDT', plan_snapshot={'symbol': f'TEST{i}USDT'}) for i in range(10)]
        barrier = threading.Barrier(4)
        lock = threading.Lock()
        counters = {'active': 0, 'max': 0, 'calls': 0}
        def live(client, symbol, side, **kwargs):
            with lock:
                index = counters['calls']; counters['calls'] += 1
                counters['active'] += 1
                counters['max'] = max(counters['max'], counters['active'])
            if index < 4:
                barrier.wait(timeout=2)
            time.sleep(.01)
            with lock:
                counters['active'] -= 1
            return {'ok': True, 'row': {'symbol': symbol, 'positionAmt': '2', 'markPrice': '100'}}
        client = Mock(); client.all_algo_orders.return_value = {'ok': True, 'data': []}
        client.position_risk.return_value = {'ok': True, 'data': []}
        with patch.object(m, 'BinanceClient', return_value=client), \
                patch.object(m, 'live_position_context', side_effect=live), \
                patch.object(m, 'mirror_row', return_value=self.mirror):
            prepared, actions, errors = m.prepare_management_rows(self.settings, rows, {})
        self.assertEqual(len(prepared), 10)
        self.assertEqual((actions, errors), ([], []))
        self.assertEqual(counters['calls'], 10)
        self.assertEqual(counters['max'], 4)
        self.assertEqual(client.all_algo_orders.call_count, 10)
        client.submit_order.assert_not_called()
        client.position_risk.assert_called_once_with()


class ProfitLockMainEpochTests(unittest.TestCase):
    setUp = ProfitLockPreparationTests.setUp
    # Main orchestration uses the actual Linux flock/SQLite epoch, not a mock.
    # Do not inherit the unit test names a second time.
    def main_case(self, recommendation=False, race=False):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / 'runtime'; runtime.mkdir()
            config = root / 'config'; config.mkdir()
            settings = dict(self.settings, runtime_dir=str(runtime))
            settings['profit_lock_mirror'] = dict(settings['profit_lock_mirror'],
                position_state_paths=[str(runtime / 'positions_state.json')],
                report_path=str(root / 'report.json'))
            (config / 'settings.json').write_text(json.dumps(settings))
            (config / 'successor_demo_activation_v2.json').write_text(json.dumps({'execution_authority': 'V4_DEMO_SUCCESSOR_V2'}))
            (runtime / 'positions_state.json').write_text(json.dumps({'positions': [self.row]}))
            (runtime / 'lifecycle_reconcile.json').write_text(json.dumps({'exchange_status': {
                'position_risk': {'ok': True}, 'open_orders': {'ok': True}, 'open_algo_orders': {'ok': True}}}))
            ledger = runtime / 'successor_reservations_v2.sqlite3'
            with sqlite3.connect(ledger) as db:
                db.execute('CREATE TABLE epoch_fixture(value INTEGER)')
            output = runtime / 'profit_lock_mirror.json'
            if race:
                output.write_text('{"newer_state":true}')
            mirror = copy.deepcopy(self.mirror)
            if recommendation:
                mirror['profit_lock']['recommended_stop_update'] = {'new_stop': '95'}
            def prepare(*_):
                if race:
                    with sqlite3.connect(ledger) as db:
                        db.execute('INSERT INTO epoch_fixture VALUES(1)')
                return [mirror], [mirror] if recommendation else [], []
            from execution_layer_v4.src.lifecycle_publication_guard import ReadEpoch
            def epoch(*args, **kwargs):
                return ReadEpoch(*args, **kwargs, lock_path=str(root / 'write.lock'))
            with patch.object(m, 'ROOT', root), \
                    patch('sys.argv', ['profit_lock', '--read-outside-write-lock']), \
                    patch.object(m, 'prepare_management_rows', side_effect=prepare), \
                    patch.object(m, 'apply_recommended_stop_updates') as apply, \
                    patch.object(m.time, 'time', return_value=270), \
                    patch('execution_layer_v4.src.lifecycle_publication_guard.ReadEpoch', side_effect=epoch), \
                    redirect_stdout(io.StringIO()):
                status = m.main()
            apply.assert_not_called()
            return status, json.loads(output.read_text())

    @unittest.skipUnless(__import__('os').name == 'posix', 'main tests use Linux flock')
    def test_main_idle_fresh_publication_outside_write_corridor(self):
        status, report = self.main_case()
        self.assertEqual(status, 0)
        self.assertEqual(report['write_status'], 'NO_ACTION_REQUIRED')
        self.assertEqual(report['publication_mode'], 'VERSION_CHECKED_READ_PREPARATION')

    @unittest.skipUnless(__import__('os').name == 'posix', 'main tests use Linux flock')
    def test_main_pending_action_is_visible_but_not_executed_in_corridor(self):
        status, report = self.main_case(recommendation=True)
        self.assertEqual(status, 0)
        self.assertEqual(report['write_status'], 'DEFERRED_CLOSE_CORRIDOR')
        self.assertEqual(report['actionable_count'], 1)
        self.assertEqual(report['stop_update_count'], 0)

    @unittest.skipUnless(__import__('os').name == 'posix', 'main tests use Linux flock')
    def test_main_reservation_race_retains_newer_report_without_write(self):
        status, report = self.main_case(recommendation=True, race=True)
        self.assertEqual(status, 75)
        self.assertEqual(report, {'newer_state': True})


if __name__ == '__main__':
    unittest.main()

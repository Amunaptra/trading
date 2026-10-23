"""No network: scoped writes and parent timeout/cleanup behavior."""
from contextlib import contextmanager
import itertools
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tools import test_successor_process_crash_demo as probe
from execution_layer_v4.src.successor_demo_transport_v2 import DEMO


class ProcessCrashDemoSafetyTests(unittest.TestCase):
    def test_stage_requires_exact_tested_helper_and_networknone(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'helper.py'
            path.write_text('example')
            receipt = dict(passed=True, test_count=22, network='none', canonical_code_changed=False,
                           helper_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            proof = path.with_name('staging-proof.json')
            proof.write_text(json.dumps(receipt))
            probe.validate_stage(path)
            for change in (dict(passed=False), dict(test_count=21), dict(network='host'),
                           dict(canonical_code_changed=True), dict(helper_sha256='wrong')):
                proof.write_text(json.dumps(dict(receipt, **change)))
                with self.assertRaises(ValueError):
                    probe.validate_stage(path)

    def test_stage_rejects_helper_edit_after_tests(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'helper.py'
            path.write_text('before')
            path.with_name('staging-proof.json').write_text(json.dumps(dict(passed=True,
                test_count=22, network='none', canonical_code_changed=False,
                helper_sha256=hashlib.sha256(path.read_bytes()).hexdigest())))
            path.write_text('after')
            with self.assertRaises(ValueError):
                probe.validate_stage(path)

    def test_writer_match_requires_exact_canonical_singleton_command(self):
        command = ['python3', '-m', 'execution_layer_v4.successor_demo_consumer_v2', '--root', str(probe.ROOT)]
        rows = [(10, command), (11, command + ['--extra']), (12, ['python', 'test-helper.py'])]
        self.assertEqual(probe.writer_pids(rows), [10])

    def namespace_case(self, matches, links=None):
        with patch('pathlib.Path.iterdir', return_value=iter([])), patch.object(probe, 'writer_pids', return_value=matches), \
                patch('pathlib.Path.stat', return_value=SimpleNamespace(st_dev=1, st_ino=10)), \
                patch('pathlib.Path.read_text', return_value=''), \
                patch('os.major', return_value=0, create=True), patch('os.minor', return_value=1, create=True), \
                patch.object(probe, 'singleton_owner', return_value=10), \
                patch('os.readlink', side_effect=links or ['mnt:[1]', 'mnt:[1]']):
            return probe.require_manager_namespace()

    def test_sync_namespace_without_writer_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'actual_v4_manager_namespace'):
            self.namespace_case([])

    def test_duplicate_or_foreign_namespace_writer_is_rejected(self):
        self.assertEqual(self.namespace_case([10, 11]), 10)  # Transient contender is not the owner.
        with self.assertRaisesRegex(ValueError, 'mount_namespace'):
            self.namespace_case([10], ['mnt:[1]', 'mnt:[2]'])

    def test_exact_manager_namespace_is_accepted(self):
        self.assertEqual(self.namespace_case([10]), 10)

    def test_flock_owner_matches_device_and_inode_not_other_namespace_lock(self):
        text = '65: FLOCK ADVISORY WRITE 100 00:6a:985518 0 EOF\n66: FLOCK ADVISORY WRITE 200 00:6b:985518 0 EOF'
        self.assertEqual(probe.singleton_owner(text, (0, 106, 985518)), 100)

    def test_missing_duplicate_or_malformed_singleton_owner_is_not_accepted(self):
        for text in ('', 'broken', '65: FLOCK ADVISORY WRITE invalid 00:6a:985518 0 EOF',
                     '65: FLOCK ADVISORY WRITE 100 00:6a:985518 0 EOF\n66: FLOCK ADVISORY WRITE 101 00:6a:985518 0 EOF'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                probe.singleton_owner(text, (0, 106, 985518))

    def test_posix_read_or_waiting_lock_is_not_singleton_write_owner(self):
        for text in ('65: POSIX ADVISORY WRITE 100 00:6a:985518 0 EOF',
                     '65: FLOCK ADVISORY READ 100 00:6a:985518 0 EOF',
                     '65: -> FLOCK ADVISORY WRITE 100 00:6a:985518 0 EOF'):
            with self.assertRaises(ValueError):
                probe.singleton_owner(text, (0, 106, 985518))

    def test_no_role_can_write_mainnet(self):
        for role in ('entry', 'recover', 'verify'):
            with self.assertRaisesRegex(RuntimeError, 'demo_only'):
                probe.guard_write(role, 'POST', 'https://fapi.binance.com', '/fapi/v1/order', {}, 'test')

    def test_only_exact_limit_entry_can_pass_entry_role(self):
        args = dict(symbol='ETHUSDT', newClientOrderId='csv2_exact', type='LIMIT')
        probe.guard_write('entry', 'POST', DEMO, '/fapi/v1/order', args, 'csv2_exact')
        for changes in (dict(symbol='XRPUSDT'), dict(newClientOrderId='other'),
                        dict(type='MARKET'), dict(reduceOnly=True)):
            with self.subTest(changes=changes), self.assertRaises(RuntimeError):
                probe.guard_write('entry', 'POST', DEMO, '/fapi/v1/order', dict(args, **changes), 'csv2_exact')

    def test_entry_role_cannot_install_protection_before_crash(self):
        with self.assertRaises(RuntimeError):
            probe.guard_write('entry', 'POST', DEMO, '/fapi/v1/algoOrder',
                              dict(symbol='ETHUSDT', reduceOnly=True), 'entry')

    def test_recovery_cannot_send_entry_or_change_account_settings(self):
        for path in ('/fapi/v1/order', '/fapi/v1/leverage', '/fapi/v1/marginType'):
            with self.assertRaises(RuntimeError):
                probe.guard_write('recover', 'POST', DEMO, path,
                                  dict(symbol='ETHUSDT', type='LIMIT', newClientOrderId='entry'), 'entry')

    def test_recovery_reduce_only_protection_and_owned_emergency_route(self):
        probe.guard_write('recover', 'POST', DEMO, '/fapi/v1/algoOrder',
                          dict(symbol='ETHUSDT', reduceOnly=True), 'entry')
        probe.guard_write('recover', 'POST', DEMO, '/fapi/v1/order',
                          dict(symbol='ETHUSDT', reduceOnly=True, type='MARKET'), 'entry')
        with self.assertRaises(RuntimeError):
            probe.guard_write('recover', 'POST', DEMO, '/fapi/v1/algoOrder',
                              dict(symbol='ETHUSDT', reduceOnly=False), 'entry')

    def test_second_recovery_cannot_write_even_valid_protection(self):
        for method in ('POST', 'DELETE'):
            with self.assertRaisesRegex(RuntimeError, 'read_only'):
                probe.guard_write('verify', method, DEMO, '/fapi/v1/algoOrder',
                                  dict(symbol='ETHUSDT', reduceOnly=True), 'entry')

    def test_sl_tp_write_identities_remain_distinct_and_missing_identity_fails(self):
        stop = probe.financial_key('POST', '/fapi/v1/algoOrder', dict(clientAlgoId='stop'))
        target = probe.financial_key('POST', '/fapi/v1/algoOrder', dict(clientAlgoId='target'))
        self.assertNotEqual(stop, target)
        with self.assertRaises(RuntimeError):
            probe.financial_key('POST', '/fapi/v1/algoOrder', {})

    def test_timeout_reobserves_same_process_never_kills_or_relaunches(self):
        child = Mock(pid=100)
        child.communicate.side_effect = [subprocess.TimeoutExpired('one-child', 20), ('done', '')]
        with patch('builtins.print'):
            self.assertEqual(probe.wait_same_child(child), ('done', ''))
        self.assertEqual(child.communicate.call_count, 2)
        child.kill.assert_not_called()
        child.terminate.assert_not_called()

    def test_control_requires_exact_live_parent_demo_scope(self):
        with TemporaryDirectory() as folder, patch.object(probe, 'ROOT', Path(folder).resolve()):
            value = dict(test_kind=probe.KIND, economic_validation=False, parent_pid=100,
                         symbol='ETHUSDT', source_backup=str(probe.BACKUP))
            path = probe.ROOT / 'research_lab/reports/test.json'
            probe.validate_control(path, value, 100)
            for change in (dict(parent_pid=99), dict(symbol='XRPUSDT'),
                           dict(economic_validation=True), dict(source_backup='foreign')):
                with self.assertRaises(ValueError):
                    probe.validate_control(path, dict(value, **change), 100)
            with self.assertRaises(ValueError):
                probe.validate_control(probe.ROOT / 'outside.json', value, 100)

    def parent_case(self, *, crash_gap=True, recovery_ok=True, cleanup_ok=True):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        (root / 'backups').mkdir()
        (root / 'research_lab/reports').mkdir(parents=True)
        policy = dict(mode='ACTIVE_DEMO', orders_enabled=True)
        owner = SimpleNamespace(membership='membership', entry_policy='entry',
            gateway=SimpleNamespace(pool=Mock(), client=Mock(), market=Mock(return_value={
                'best_bid': '100', 'best_ask': '100.01', 'observed_at_ms': 300000})),
            ledger=Mock())
        state = dict(policy=policy, active=[], locked=False)
        owner.activation = lambda: state['policy']
        owner.ledger.active.side_effect = lambda: state['active']
        @contextmanager
        def locked():
            self.assertFalse(state['locked'])
            state['locked'] = True
            try:
                yield
            finally:
                state['locked'] = False
        def atomic(path, payload):
            if Path(path).name == 'successor_demo_activation_v2.json':
                self.assertTrue(state['locked'])
                state['policy'] = payload
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(json.dumps(payload))
        def child(role, control):
            self.assertTrue(state['locked'])
            proof = probe.load(control)
            candidate = proof['plan']['candidate_id']
            if role == 'entry':
                row = dict(candidate_id=candidate, state='SUBMITTING', verified_protection=False)
                state['active'] = [row if crash_gap else dict(row, state='FILLED')]
                atomic(Path(control).with_name(Path(control).stem + '_entry.json'),
                       dict(candidate_id=candidate, writes=[dict(path='/fapi/v1/order')]))
                return dict(pid=101, returncode=91)
            if role == 'recover':
                state['active'] = [dict(candidate_id=candidate, state='FILLED', verified_protection=True)]
                return dict(pid=102, returncode=0 if recovery_ok else 2)
            return dict(pid=103, returncode=0)
        def cleanup(instance):
            self.assertTrue(state['locked'])
            if cleanup_ok:
                state['active'] = []
                return dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED')
            return dict(status='CLEANUP_UNCERTAIN_NO_RETRY')
        modules = [patch.object(probe, 'ROOT', root),
            patch.object(probe, 'validate_stage'),
            patch.object(probe, 'require_manager_namespace', return_value=100),
            patch.object(probe, 'milliseconds', create=True),
            patch('execution_layer_v4.successor_demo_consumer_v2.Consumer', return_value=owner),
            patch('execution_layer_v4.successor_demo_consumer_v2.atomic', side_effect=atomic),
            patch('execution_layer_v4.successor_demo_gateway_v2.milliseconds', side_effect=itertools.count(299999)),
            patch('tools.repair_successor_velvet_incident.maintenance_lock', side_effect=locked),
            patch('tools.test_successor_parallel_demo.validate_installed'),
            patch('tools.test_successor_parallel_demo.flat_capacity_boundary', return_value=[]),
            patch('tools.test_successor_parallel_demo.warm_ticks', return_value={'ETHUSDT': '.01'}),
            patch('tools.successor_demo_probe_warmup.warm_quote'),
            patch('tools.test_successor_full_universe_demo.cleanup_owned_test', side_effect=cleanup),
            patch.object(probe, 'run_child', side_effect=child), patch('builtins.print')]
        from contextlib import ExitStack
        with ExitStack() as stack:
            for item in modules:
                stack.enter_context(item)
            try:
                probe.main()
            except SystemExit as exc:
                self.assertEqual(exc.code, 1)
        reports = [p for p in (root / 'research_lab/reports').glob('successor_process_crash_demo_*.json')
                   if not p.stem.endswith('_entry')]
        self.assertEqual(len(reports), 1)
        report = reports[0]
        return probe.load(report), state

    def test_parent_keeps_lock_and_restores_policy_only_after_cleanup(self):
        proof, state = self.parent_case()
        self.assertTrue(proof['passed'])
        self.assertTrue(proof['original_policy_restored_exact'])
        self.assertTrue(state['policy']['orders_enabled'])

    def test_wrong_crash_gap_does_not_claim_recovery_acceptance(self):
        proof, state = self.parent_case(crash_gap=False)
        self.assertFalse(proof['passed'])
        self.assertEqual(proof['error_code'], 'durable_unknown_submit_gap_not_proven')

    def test_recovery_failure_is_not_success_even_if_owned_cleanup_finishes(self):
        proof, state = self.parent_case(recovery_ok=False)
        self.assertFalse(proof['passed'])
        self.assertTrue(proof['original_policy_restored_exact'])

    def test_uncertain_cleanup_keeps_entries_paused(self):
        proof, state = self.parent_case(cleanup_ok=False)
        self.assertFalse(proof['passed'])
        self.assertFalse(proof['original_policy_restored_exact'])
        self.assertFalse(state['policy']['orders_enabled'])


if __name__ == '__main__':
    unittest.main()

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from tools import successor_external_recovery_seal as seal
from tools import test_external_recovery_deployment as fixtures


class ExternalRecoverySealTests(unittest.TestCase):
    def case(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        stage, replay, log = fixtures.ExternalRecoveryDeploymentTests().case()
        hashes = {}
        for name in stage['local_sources']:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(('exact:' + name).encode())
            hashes[name] = hashlib.sha256(target.read_bytes()).hexdigest()
        stage['local_sources'] = hashes
        replay['source_hashes'] = {Path(name).name: hashes[name] for name in list(hashes)[:4]}
        boundaries = {}
        for name in seal.SEALED:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(('sealed:' + name).encode())
            boundaries[name] = hashlib.sha256(target.read_bytes()).hexdigest()
        scoped = patch.dict(seal.SEALED, boundaries, clear=True)
        scoped.start()
        self.addCleanup(scoped.stop)
        proof = dict(passed=True, tests=106, skips=0, original_hashes=dict(seal.BASELINE),
            installed_hashes=hashes, sealed_unchanged=boundaries, external_recovery_atomic=True,
            exchange_writes_by_tool=0, ledger_restored=False, app_restarts=0, orders_enabled=False, child_pid=123)
        enabled = dict(original_policy_restored_exact=True, exchange_writes_by_tool=0)
        return root, proof, stage, replay, enabled, log

    def test_exact_generation_accepted(self):
        self.assertTrue(seal.external_recovery_valid(*self.case()))

    def test_missing_proof_or_wrong_original_rejected(self):
        args = list(self.case())
        for change in (dict(original_hashes={}), dict(tests=105), dict(external_recovery_atomic=False),
                       dict(ledger_restored=True), dict(exchange_writes_by_tool=1)):
            bad = args.copy(); bad[1] = dict(args[1], **change)
            with self.subTest(change=change):
                self.assertFalse(seal.external_recovery_valid(*bad))

    def test_changed_financial_source_or_settings_rejected(self):
        root, *args = self.case()
        target = root / 'execution_layer_v4/successor_demo_gateway_v2.py'
        target.write_bytes(b'drift')
        self.assertFalse(seal.external_recovery_valid(root, *args))

    def test_enable_and_actual_replay_are_mandatory(self):
        args = list(self.case()); args[4] = dict(original_policy_restored_exact=False)
        self.assertFalse(seal.external_recovery_valid(*args))
        args = list(self.case()); args[3] = dict(args[3], evidence_type='MOCKED')
        self.assertFalse(seal.external_recovery_valid(*args))

    def test_exact_parent_chain_is_preserved_and_wrong_parent_rejected(self):
        root, proof, stage, replay, enabled, log = self.case()
        backup = root / 'backups/external_recovery_integration_install_20261008T230537Z'
        parent = root / 'backups/successor_dns_20261008T140000Z'
        backup.mkdir(parents=True); parent.mkdir()
        report = root / 'research_lab/reports/replay.json'
        report.parent.mkdir(parents=True); report.write_text(json.dumps(replay))
        proof['actual_replay'] = str(report)
        for name, value in [('staging-proof.json', stage), ('enabled.json', enabled),
                            ('source-ancestry.json', dict(predecessor_backup=str(parent)))]:
            (backup / name).write_text(json.dumps(value))
        (backup / 'installed-tests.txt').write_text(log)
        prior = Mock(return_value=dict(hashes={'unchanged-parent': 'exact'}))
        out = seal.validate_external_recovery_installed(root, backup, proof, prior)
        prior.assert_called_once_with(root, parent, (proof,))
        self.assertEqual(out['hashes'], {'unchanged-parent': 'exact', **proof['installed_hashes']})
        (backup / 'source-ancestry.json').write_text(json.dumps(dict(predecessor_backup='/unrelated')))
        prior.reset_mock()
        with self.assertRaises(ValueError):
            seal.validate_external_recovery_installed(root, backup, proof, prior)
        prior.assert_not_called()


if __name__ == '__main__':
    unittest.main()

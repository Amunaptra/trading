"""Deployment proof cannot accept mocked success, hash drift or wrong namespace."""
from copy import deepcopy
import unittest
from unittest.mock import patch
from tools import deploy_external_recovery_integration as deployment


class ExternalRecoveryDeploymentTests(unittest.TestCase):
    def case(self):
        hashes = {name: str(i) * 64 for i, name in enumerate(deployment.FILES)}
        stage = dict(passed=True, network='none', canonical_code_changed=False,
            exchange_writes=0, ledger_writes=0, result_lines=['EXACT_RESULT 106 0 True'], local_sources=hashes)
        replay = dict(evidence_type='ACTUAL_ENA_FRESH_SIGNED_READ_REAL_DISPATCHER_DISPOSABLE_LEDGER',
            result=dict(status='CLOSED', released=True, classification='EXTERNAL_INTERVENTION'),
            repeat=dict(released=False), canonical_row_unchanged=True, canonical_code_changed=False,
            exchange_writes=0, canonical_ledger_writes=0,
            external_closure=dict(strategy_evaluation_eligible=False),
            source_hashes={deployment.Path(name).name: hashes[name] for name in deployment.FILES[:4]})
        return stage, replay, 'Ran 106 tests in 1s\n\nOK\n'

    def test_exact_proofs_accepted(self):
        stage, replay, log = self.case()
        self.assertEqual(deployment.validated_sources(stage, replay, log), stage['local_sources'])

    def test_stage_incomplete_or_skipped_rejected(self):
        for key, value in [('passed', False), ('network', 'default'), ('ledger_writes', 1),
                           ('result_lines', ['EXACT_RESULT 106 1 True'])]:
            stage, replay, log = self.case()
            stage[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                deployment.validated_sources(stage, replay, log)
        stage, replay, log = self.case()
        with self.assertRaises(ValueError):
            deployment.validated_sources(stage, replay, log + 'skipped=1')

    def test_replay_not_fresh_real_dispatcher_or_changed_ledger_rejected(self):
        for key, value in [('evidence_type', 'MOCKED'), ('canonical_row_unchanged', False),
                           ('exchange_writes', 1), ('canonical_ledger_writes', 1)]:
            stage, replay, log = self.case()
            replay[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                deployment.validated_sources(stage, replay, log)

    def test_replay_source_drift_exclusion_or_idempotence_rejected(self):
        for key, value in [('source_hashes', {}), ('external_closure', dict(strategy_evaluation_eligible=True)),
                           ('repeat', dict(released=True))]:
            stage, replay, log = self.case()
            replay[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                deployment.validated_sources(stage, replay, log)

    def test_wrong_namespace_rejects_before_parser_lock_or_constructor(self):
        with patch('tools.successor_writer_namespace.require_manager_namespace', side_effect=ValueError('wrong_namespace')):
            with self.assertRaisesRegex(ValueError, 'wrong_namespace'):
                deployment.main()


if __name__ == '__main__':
    unittest.main()

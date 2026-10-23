import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from tools import test_successor_parallel_demo as probe


class UnicodeProbeSafetyTests(TestCase):
    def test_capacity_failure_is_terminal_without_restore_claim(self):
        r=probe.pre_pause_failure({},ValueError('controlled_batch_capacity_unavailable'),True)
        self.assertEqual(r['status'],'PREPAUSE_REJECTED_NO_ORDERS')
        self.assertTrue(r['original_policy_unchanged']);self.assertFalse(r['policy_changed_by_test'])
        self.assertNotIn('original_policy_restored_exact',r)
        self.assertEqual((r['plans'],r['attempts'],r['cleanup']),([],[],[]))

    def test_pre_pause_unknown_exception_never_logs_signed_data(self):
        r=probe.pre_pause_failure({},ValueError('https://secret?signature=credential'),False)
        self.assertEqual(r['error_code'],'PREPAUSE_VALIDATION_FAILED')
        self.assertNotIn('credential',json.dumps(r));self.assertFalse(r['original_policy_unchanged'])

    def test_pre_pause_does_not_grant_abort_restoration(self):
        r=probe.pre_pause_failure({},ValueError('authenticated_demo_account_unavailable'),True)
        self.assertFalse(probe.preplan_abort_safe_to_recheck(r,[],[],[]))

    def fixture(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name);backup=root/'backups/unicode_protection_identity_install_test'
        backup.mkdir(parents=True)
        paths=('execution_layer_v4/protect_position_once.py',
            'execution_layer_v4/profit_lock_mirror_once.py','execution_layer_v4/sync_closed_trades_once.py',
            'execution_layer_v4/src/protection_client_ids.py',
            'execution_layer_v4/tests/test_unicode_protection_client_ids.py')
        for name in paths:
            p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(name)
        hashes={name:probe.sha(root/name) for name in paths}
        (backup/'proof.json').write_text(json.dumps(dict(passed=True,tests=161,skips=0,installed_hashes=hashes)))
        (backup/'staging-proof.json').write_text(json.dumps(dict(result=dict(tests=161,skips=0,passed=True),hashes=hashes)))
        (backup/'enabled.json').write_text(json.dumps(dict(original_policy_restored_exact=True)))
        return root,backup,hashes

    def test_exact_enabled_receipt(self):
        root,backup,hashes=self.fixture()
        self.assertEqual(probe.validate_unicode_identity(root,backup),hashes)

    def test_source_drift_rejected(self):
        root,backup,hashes=self.fixture();(root/next(iter(hashes))).write_text('changed')
        with self.assertRaises(ValueError):probe.validate_unicode_identity(root,backup)

    def test_unenabled_receipt_rejected(self):
        root,backup,_=self.fixture();(backup/'enabled.json').write_text('{}')
        with self.assertRaises(ValueError):probe.validate_unicode_identity(root,backup)

    def test_skips_or_partial_suite_rejected(self):
        root,backup,_=self.fixture();proof=json.loads((backup/'proof.json').read_text())
        for change in (dict(skips=1),dict(tests=160),dict(passed=False)):
            (backup/'proof.json').write_text(json.dumps(dict(proof,**change)))
            with self.assertRaises(ValueError):probe.validate_unicode_identity(root,backup)

    def test_foreign_backup_rejected(self):
        root,backup,_=self.fixture()
        with self.assertRaises(ValueError):probe.validate_unicode_identity(root,root/'elsewhere')

    def test_unicode_plan_opt_in_exact_symbol(self):
        consumer=SimpleNamespace(membership='member',entry_policy='policy')
        args=(consumer,probe.UNICODE_IDENTITY_SYMBOL,'short',300000,
              dict(best_ask='1.01',best_bid='1'),'0.001',300001)
        with self.assertRaises(ValueError):probe.make_plan(*args)
        plan=probe.make_plan(*args,unicode_identity=True)
        self.assertEqual(plan['symbol'],probe.UNICODE_IDENTITY_SYMBOL)
        self.assertTrue(plan['synthetic_test']);self.assertFalse(plan['economic_validation'])
        with self.assertRaises(ValueError):
            probe.make_plan(consumer,'ETHUSDT','short',300000,args[4],'0.001',300001,unicode_identity=True)

    def test_one_unicode_is_not_two_or_ten_capacity_acceptance(self):
        plan=dict(candidate_id='one');attempt=dict(candidate_id='one',status='PROTECTED_OPEN',finished_at_ms=310000)
        close=dict(candidate_id='one',result=dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED'))
        args=([plan],[attempt],[close],[],300000,False)
        self.assertFalse(probe.batch_passed(*args))
        self.assertTrue(probe.batch_passed(*args,unicode_identity=True))
        attempt['finished_at_ms']=315000
        self.assertFalse(probe.batch_passed(*args,unicode_identity=True))

    def test_one_limit_is_separate_acceptance_with_original_deadline(self):
        args=([dict(candidate_id='one')],[dict(candidate_id='one',status='PROTECTED_OPEN',finished_at_ms=310000)],
              [dict(candidate_id='one',result=dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED'))],[],300000,False)
        self.assertTrue(probe.batch_passed(*args,single_limit=True))
        self.assertFalse(probe.batch_passed(*args,single_limit=True,unicode_identity=True))
        args[1][0]['finished_at_ms']=315000
        self.assertFalse(probe.batch_passed(*args,single_limit=True))

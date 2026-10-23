import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import deploy_successor_history_checkpoint as deploy


class CheckpointOpsTests(unittest.TestCase):
    def setup_case(self, root):
        backup=root/'backups'/'successor_history_checkpoint_test'
        backup.mkdir(parents=True)
        installed={}
        for rel in deploy.FILES:
            path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'new')
            installed[rel]=deploy.sha(path)
        boundary={}
        for rel in deploy.BOUNDARY:
            path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'boundary')
            boundary[rel]=deploy.sha(path)
        for rel in deploy.ORIGINALS:
            path=backup/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'old')
        # Originals remain exact production preimages; rollback tests inject
        # corruption explicitly rather than pretending fixture bytes match.
        proof=dict(passed=True,tests=54,skips=0,installed_hashes=installed,
                   original_hashes=deploy.ORIGINALS,boundary_hashes=boundary)
        deploy.atomic(backup/'proof.json',proof)
        deploy.atomic(backup/'activation.json',dict(orders_enabled=True))
        policy=root/deploy.POLICY;policy.parent.mkdir(parents=True,exist_ok=True)
        deploy.atomic(policy,dict(orders_enabled=False))
        source=root/'research_lab/runtime/entry_v2_coverage/status.json'
        source.parent.mkdir(parents=True,exist_ok=True)
        source.write_text(json.dumps(dict(started_at_ms=100000,generated_at_ms=100000,
            connected=True,subscription_acknowledged=True,
            public_socket_shards=dict(acknowledged_count=18,connection_count=18),
            history_checkpoint=dict(state='CACHE_MISS'))))
        return backup,source

    def test_only_feed_restart_then_original_activation_restored(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);backup,source=self.setup_case(root)
            def activation(mode, *_):
                if mode=='restore':deploy.atomic(root/deploy.POLICY,dict(orders_enabled=True))
                return mode
            with patch.object(deploy,'ROOT',root), patch.object(deploy,'activation',side_effect=activation), \
                    patch.object(deploy,'command') as command, patch.object(deploy.time,'time',return_value=100):
                deploy.refresh(backup)
            command.assert_called_once_with('sudo','docker','restart','--time','30',deploy.FEED)
            self.assertTrue(deploy.load(backup/'refresh.json')['original_policy_restored'])
            self.assertTrue((backup/'restart-intent.json').exists())

    def test_stale_source_timeout_never_restarts_twice_and_retains_pause(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);backup,source=self.setup_case(root)
            stale=deploy.load(source);stale['started_at_ms']=99999;source.write_text(json.dumps(stale))
            with patch.object(deploy,'ROOT',root),patch.object(deploy,'activation') as activation, \
                    patch.object(deploy,'command') as command,patch.object(deploy.time,'time',return_value=100), \
                    patch.object(deploy.time,'monotonic',side_effect=[0,0,66]),patch.object(deploy.time,'sleep'):
                with self.assertRaisesRegex(ValueError,'keep_entries_paused'):
                    deploy.refresh(backup)
            command.assert_called_once()
            activation.assert_called_once_with('pause',backup)
            self.assertFalse(deploy.load(root/deploy.POLICY)['orders_enabled'])

    def test_existing_restart_intent_requires_observe_without_pause_or_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);backup,source=self.setup_case(root)
            deploy.atomic(backup/'restart-intent.json',dict(started_at_ms=100000,container=deploy.FEED))
            with patch.object(deploy,'ROOT',root),patch.object(deploy,'activation') as activation, \
                    patch.object(deploy,'command') as command:
                with self.assertRaisesRegex(ValueError,'use_observe'):deploy.refresh(backup)
            command.assert_not_called();activation.assert_not_called()

    def test_observe_completes_existing_refresh_without_another_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);backup,source=self.setup_case(root)
            deploy.atomic(backup/'restart-intent.json',dict(started_at_ms=100000,container=deploy.FEED))
            def activation(mode, *_):
                deploy.atomic(root/deploy.POLICY,dict(orders_enabled=True));return mode
            with patch.object(deploy,'ROOT',root),patch.object(deploy,'activation',side_effect=activation), \
                    patch.object(deploy,'command') as command,patch.object(deploy.time,'time',return_value=100):
                deploy.refresh(backup,observe_only=True)
            command.assert_not_called()
            self.assertTrue(deploy.load(backup/'refresh.json')['original_policy_restored'])

    def test_boundary_drift_rejected_before_any_action(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);backup,source=self.setup_case(root)
            (root/deploy.BOUNDARY[0]).write_bytes(b'drift')
            with patch.object(deploy,'ROOT',root),patch.object(deploy,'activation') as activation, \
                    patch.object(deploy,'command') as command:
                with self.assertRaisesRegex(ValueError,'boundary_drift'):deploy.refresh(backup)
            command.assert_not_called();activation.assert_not_called()

    def test_corrupt_rollback_preimage_rejected_before_pause(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);backup,source=self.setup_case(root)
            with patch.object(deploy,'ROOT',root),patch.object(deploy,'activation') as activation, \
                    patch.object(deploy,'command') as command:
                with self.assertRaisesRegex(ValueError,'preimage_corrupt'):deploy.refresh(backup,rollback=True)
            command.assert_not_called();activation.assert_not_called()
            self.assertTrue((backup/'proof.json').exists())

    def test_stage_contract_requires_exact_files_and_preserved_history_truth(self):
        proof=dict(passed=True,tests=381,skips=0,baseline=deploy.ORIGINALS,
            hashes={name:'a'*64 for name in deploy.FILES},
            parent_backup='successor_public_shards_staging_20261008T164458Z',
            network='none',canonical_code_changed=False,exchange_writes=0,
            original_ttl_and_receipt_clocks_unchanged=True,no_cached_close_admission=True,
            no_extra_binance_requests=True)
        deploy.validate_stage(proof)
        for key,value in [('tests',363),('hashes',{}),('network','host'),
            ('no_cached_close_admission',False),('no_extra_binance_requests',False),
            ('original_ttl_and_receipt_clocks_unchanged',False)]:
            wrong=copy.deepcopy(proof);wrong[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):deploy.validate_stage(wrong)

    def test_valid_code_rollback_retains_new_artifacts_and_never_restores_history(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);backup,source=self.setup_case(root)
            originals={name:deploy.sha(backup/name) for name in deploy.ORIGINALS}
            proof=deploy.load(backup/'proof.json');proof['original_hashes']=originals
            deploy.atomic(backup/'proof.json',proof)
            ledger=root/'execution_layer_v4/runtime/positions_state.json'
            ledger.parent.mkdir(parents=True,exist_ok=True);ledger.write_bytes(b'current-financial-state')
            def activation(mode, *_):
                if mode=='restore':deploy.atomic(root/deploy.POLICY,dict(orders_enabled=True))
                return mode
            with patch.object(deploy,'ROOT',root),patch.object(deploy,'ORIGINALS',originals), \
                    patch.object(deploy,'activation',side_effect=activation), \
                    patch.object(deploy,'command') as command,patch.object(deploy.time,'time',return_value=100):
                deploy.refresh(backup,rollback=True)
            for name in originals:self.assertEqual((root/name).read_bytes(),b'old')
            for name in deploy.FILES[2:]:
                self.assertFalse((root/name).exists())
                self.assertEqual((backup/'inactive-new'/name).read_bytes(),b'new')
            self.assertEqual(ledger.read_bytes(),b'current-financial-state')
            self.assertFalse((backup/'proof.json').exists())
            self.assertTrue((backup/'rolled-back-proof.json').exists())
            command.assert_called_once_with('sudo','docker','restart','--time','30',deploy.FEED)


if __name__=='__main__':unittest.main()

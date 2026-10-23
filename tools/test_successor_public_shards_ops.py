"""Cutover command/identity boundaries; no real Docker, network or orders."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import types
from contextlib import nullcontext
from unittest.mock import patch

from tools import deploy_successor_public_shards as d


class OpsTests(unittest.TestCase):
    def test_policy_restore_uses_existing_canonical_writer_not_report_format(self):
        with tempfile.TemporaryDirectory() as folder:
            root,backup,*_=self.fixture(folder)
            fake=types.ModuleType('tools.repair_successor_velvet_incident')
            fake.maintenance_lock=nullcontext
            consumer=types.ModuleType('execution_layer_v4.successor_demo_consumer_v2')
            def policy_atomic(path,value):
                path.write_text(json.dumps(value,sort_keys=True,allow_nan=False))
            consumer.atomic=policy_atomic
            with patch.object(d,'ROOT',root),patch.object(d.time,'time',return_value=100),\
                    patch.dict('sys.modules',{'tools.repair_successor_velvet_incident':fake,
                        'execution_layer_v4.successor_demo_consumer_v2':consumer}):
                d.container_action('restore',backup)
            self.assertEqual((root/d.POLICY).read_bytes(),b'{"orders_enabled": true}')

    def fixture(self, folder):
        root=Path(folder).resolve();backup=root/'backups/source';backup.mkdir(parents=True)
        for relative in d.FILES+d.BOUNDARY:
            target=root/relative;target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(b'current')
        hashes={relative:d.sha(root/relative) for relative in d.FILES}
        originals={relative:hashlib.sha256(b'original').hexdigest() for relative in (d.FILES[0],d.FILES[2])}
        proof=dict(passed=True,tests=21,skips=0,installed_hashes=hashes,original_hashes=originals,
                   boundary_hashes={relative:d.sha(root/relative) for relative in d.BOUNDARY})
        (backup/'proof.json').write_text(json.dumps(proof))
        (backup/'activation.json').write_text(json.dumps(dict(orders_enabled=True)))
        policy=root/d.POLICY;policy.write_text(json.dumps(dict(orders_enabled=True)))
        path=root/'research_lab/runtime/entry_v2_coverage/status.json';path.parent.mkdir(parents=True)
        source=dict(connected=True,subscription_acknowledged=True,generated_at_ms=100000,
                    started_at_ms=100000,public_socket_shards=dict(connection_count=18,acknowledged_count=18))
        path.write_text(json.dumps(source))
        return root,backup,proof,source,path

    def test_only_exact_source_container_restarted_then_original_activation_restored(self):
        with tempfile.TemporaryDirectory() as folder:
            root,backup,proof,source,path=self.fixture(folder)
            def child(mode,b):
                (root/d.POLICY).write_text(json.dumps(dict(orders_enabled=mode=='restore')))
                return '{}'
            with patch.object(d,'ROOT',root),patch.object(d,'child',side_effect=child),\
                    patch.object(d,'command',return_value='feed') as command,\
                    patch.object(d.time,'time',return_value=100),\
                    patch('sys.argv',['deploy','refresh','--backup',str(backup)]):
                d.main()
                command.assert_called_once_with('sudo','docker','restart','--time','30',d.FEED)
            self.assertTrue(json.loads((backup/'refresh.json').read_text())['original_policy_restored'])

    def test_old_connected_snapshot_does_not_restore_or_trigger_second_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            root,backup,proof,source,path=self.fixture(folder)
            source['started_at_ms']=99999;path.write_text(json.dumps(source))
            with patch.object(d,'ROOT',root),patch.object(d,'child',return_value='{}') as child,\
                    patch.object(d,'command',return_value='feed') as command,\
                    patch.object(d.time,'time',return_value=100),\
                    patch.object(d.time,'monotonic',side_effect=[0,0,100]),\
                    patch.object(d.time,'sleep'),\
                    patch('sys.argv',['deploy','refresh','--backup',str(backup)]):
                with self.assertRaisesRegex(ValueError,'source_not_ready'):
                    d.main()
                child.assert_called_once_with('pause',backup)
                self.assertEqual(command.call_count,1)

    def test_financial_boundary_drift_blocks_every_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            root,backup,*_=self.fixture(folder)
            (root/d.BOUNDARY[0]).write_bytes(b'changed')
            with patch.object(d,'ROOT',root),patch.object(d,'child') as child,\
                    patch.object(d,'command') as command,\
                    patch('sys.argv',['deploy','refresh','--backup',str(backup)]):
                with self.assertRaisesRegex(ValueError,'boundary_drift'):d.main()
                child.assert_not_called();command.assert_not_called()

    def test_unsealed_or_extra_files_cannot_grant_source_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            root,backup,proof,*_=self.fixture(folder)
            proof['installed_hashes']['../outside']='fake'
            (backup/'proof.json').write_text(json.dumps(proof))
            with patch.object(d,'ROOT',root),patch.object(d,'command') as command,\
                    patch('sys.argv',['deploy','refresh','--backup',str(backup)]):
                with self.assertRaisesRegex(ValueError,'exact_installed_source_proof'):d.main()
                command.assert_not_called()

    def test_restore_available_after_failed_install_without_proof(self):
        with tempfile.TemporaryDirectory() as folder:
            root,backup,*_=self.fixture(folder)
            (backup/'proof.json').unlink()
            with patch.object(d,'ROOT',root),patch.object(d,'child',return_value='{}') as child,\
                    patch('sys.argv',['deploy','restore','--backup',str(backup)]):
                d.main()
                child.assert_called_once_with('restore',backup)


if __name__=='__main__':unittest.main()

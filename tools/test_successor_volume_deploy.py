"""Deployment rollback fixtures; no Docker/service/exchange calls."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools import deploy_successor_volume_retention as deploy


def digest(value):return hashlib.sha256(value).hexdigest()


class VolumeDeployTests(unittest.TestCase):
    def fixture(self,root):
        backup=root/'backups'/'volume';backup.mkdir(parents=True)
        (backup/'old.py').write_bytes(b'old');(root/'old.py').write_bytes(b'new')
        (root/'added.py').write_bytes(b'added')
        intent=dict(original_hashes={'old.py':digest(b'old')},
            installed_hashes={'old.py':digest(b'new'),'added.py':digest(b'added')},
            new_files=['added.py'])
        (backup/'install-intent.json').write_text(json.dumps(intent))
        (backup/'proof.json').write_text('{}')
        return backup

    def test_rollback_restores_only_code_archives_new_file_and_retains_history(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);backup=self.fixture(root)
            (root/'positions.json').write_bytes(b'never_restore')
            with patch.object(deploy,'ROOT',root):deploy.rollback_files(backup)
            self.assertEqual((root/'old.py').read_bytes(),b'old')
            self.assertEqual((root/'positions.json').read_bytes(),b'never_restore')
            self.assertFalse((root/'added.py').exists())
            self.assertEqual((backup/'inactive-new/added.py').read_bytes(),b'added')
            self.assertTrue((backup/'rolled-back-proof.json').exists())

    def test_new_file_drift_rejected_before_any_old_file_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);backup=self.fixture(root);(root/'added.py').write_bytes(b'user_edit')
            with patch.object(deploy,'ROOT',root),self.assertRaisesRegex(ValueError,'new_file_drift'):
                deploy.rollback_files(backup)
            self.assertEqual((root/'old.py').read_bytes(),b'new')

    def test_old_file_drift_rejected_before_any_write(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);backup=self.fixture(root);(root/'old.py').write_bytes(b'user_edit')
            with patch.object(deploy,'ROOT',root),self.assertRaisesRegex(ValueError,'concurrent_edit'):
                deploy.rollback_files(backup)
            self.assertEqual((root/'added.py').read_bytes(),b'added')


if __name__=='__main__':unittest.main()

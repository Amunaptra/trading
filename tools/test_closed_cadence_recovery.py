"""Rollback touches only derived cadence and preserves its bytes."""
from pathlib import Path
import tempfile
import unittest
from tools.deploy_closed_cadence_recovery import retain_cache_for_rollback


class CadenceRollbackTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.backup=self.root/'backup';self.backup.mkdir()
        self.runtime=self.root/'execution_layer_v4/runtime';self.runtime.mkdir(parents=True)
        self.cache=self.runtime/'closed_legacy_scan_cadence.json'

    def test_new_schema_cache_is_retained_not_financial_history_restored(self):
        self.cache.write_bytes(b'{"schema_version":"ClosedLegacyScanCadenceV2"}')
        financial=self.runtime/'closed_trades.jsonl';financial.write_bytes(b'financial')
        retain_cache_for_rollback(self.root,self.backup)
        self.assertFalse(self.cache.exists())
        self.assertEqual((self.backup/'cadence-before-rollback.json').read_bytes(),
                         b'{"schema_version":"ClosedLegacyScanCadenceV2"}')
        self.assertEqual(financial.read_bytes(),b'financial')

    def test_missing_cache_does_not_block_code_rollback(self):
        retain_cache_for_rollback(self.root,self.backup)
        self.assertEqual(list(self.backup.iterdir()),[])

    def test_nonregular_cache_or_existing_backup_cannot_be_overwritten(self):
        self.cache.mkdir()
        with self.assertRaises(ValueError):retain_cache_for_rollback(self.root,self.backup)
        self.cache.rmdir();self.cache.write_bytes(b'current')
        (self.backup/'cadence-before-rollback.json').write_bytes(b'previous')
        with self.assertRaises(ValueError):retain_cache_for_rollback(self.root,self.backup)
        self.assertEqual(self.cache.read_bytes(),b'current')


if __name__=='__main__':unittest.main()

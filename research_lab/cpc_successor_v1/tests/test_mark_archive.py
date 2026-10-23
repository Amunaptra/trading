import gzip
import tempfile
import unittest
from pathlib import Path

from research_lab.cpc_successor_v1.capture_store import CaptureStore
from research_lab.cpc_successor_v1.forward_ledger import ForwardLedger
from research_lab.cpc_successor_v1.mark_archive import archive_batch, read_archive


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = CaptureStore(self.root / 'marks.sqlite')
        self.ledger = ForwardLedger(self.root / 'ledger.sqlite')
        self.archive = self.root / 'archive'
        for index, symbol in enumerate(('BTCUSDT', 'ETHUSDT', 'SOLUSDT')):
            self.store.append_mark({'e': 'markPriceUpdate', 's': symbol, 'E': 1000+index, 'p': '100'},
                                   received_ms=1010, allowed_symbols={symbol})

    def tearDown(self):
        self.temp.cleanup()

    def run_archive(self, **kwargs):
        return archive_batch(self.store, self.ledger, self.archive, now_ms=200_000_000,
                             retention_ms=172_800_000, **kwargs)

    def test_verified_archive_before_removal_and_replay_is_noop(self):
        original = self.store.events('BTCUSDT', 0, 2000, limit=5)
        result = self.run_archive()
        self.assertEqual(result['archived_records'], 3)
        rows = read_archive(Path(result['archive_file']))
        self.assertEqual(rows[0][0], original[0]['sequence_id'])
        self.assertEqual(self.store.events('BTCUSDT', 0, 2000, limit=5), [])
        self.assertEqual(self.run_archive()['archived_records'], 0)
        self.assertEqual(len(list(self.archive.glob('*.gz'))), 1)

    def test_pending_symbol_never_removed(self):
        self.ledger.append_snapshot({'schema_version': 'CPCSuccessorSetupSnapshotV1',
            'snapshot_id': 'pending', 'symbol': 'BTCUSDT', 'side': 'long',
            'decision_time': 900, 'evidence_frozen_at_ms': 901,
            'runtime_authority': 'NONE', 'execution_authority': 'NONE'}, inserted_at_ms=902)
        self.assertEqual(self.run_archive()['archived_records'], 2)
        self.assertEqual(len(self.store.events('BTCUSDT', 0, 2000, limit=5)), 1)

    def test_recent_events_stay_hot(self):
        result = archive_batch(self.store, self.ledger, self.archive,
            now_ms=2000, retention_ms=172_800_000)
        self.assertEqual(result['archived_records'], 0)
        self.assertFalse(self.archive.exists())

    def test_crash_after_publication_leaves_hot_data_and_retry_reuses_file(self):
        def crash(_):
            raise RuntimeError('simulated_crash')
        with self.assertRaisesRegex(RuntimeError, 'simulated_crash'):
            self.run_archive(after_publish=crash)
        self.assertEqual(len(self.store.events('BTCUSDT', 0, 2000, limit=5)), 1)
        self.store = CaptureStore(self.root / 'marks.sqlite')
        self.assertEqual(self.run_archive()['archived_records'], 3)
        self.assertEqual(len(list(self.archive.glob('*.gz'))), 1)

    def test_corrupt_published_archive_cannot_remove_hot_evidence(self):
        def corrupt(path):
            # Explicit fixture corruption, never applied to project files.
            with gzip.open(path, 'wb') as handle:
                handle.write(b'{"schema_version":"wrong"}\n')
            raise RuntimeError('fixture_corrupted')
        with self.assertRaisesRegex(RuntimeError, 'fixture_corrupted'):
            self.run_archive(after_publish=corrupt)
        with self.assertRaisesRegex(ValueError, 'mark_archive_schema_invalid'):
            self.run_archive()
        self.assertEqual(len(self.store.events('BTCUSDT', 0, 2000, limit=5)), 1)

    def test_batch_bound_and_invalid_retention(self):
        self.assertEqual(self.run_archive(batch_size=2)['archived_records'], 2)
        self.assertEqual(self.run_archive(batch_size=2)['archived_records'], 1)
        with self.assertRaisesRegex(ValueError, 'mark_archive_policy_invalid'):
            self.run_archive(batch_size=5001)

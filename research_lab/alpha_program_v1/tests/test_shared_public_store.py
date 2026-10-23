import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research_lab.alpha_program_v1.shared_public_protocol import normalize_kline, normalize_funding
from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore

HOUR = 3_600_000


def bar(index=0, value='10', receipt=100*HOUR):
    return normalize_kline([index*HOUR, value, '20', '1', '11', '100',
                            (index+1)*HOUR-1, '1000', 20, '40', '400', '0'],
                           symbol='BTCUSDT', requested_at_ms=receipt-1, received_at_ms=receipt)


class PublicStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def paths(self):
        return list(self.root.glob('data_lake/market_state/**/*.jsonl'))

    def test_append_reopen_receipt_dedup_conflicts_and_state(self):
        with SharedPublicStore(self.root) as store:
            self.assertEqual(store.append('klines', 'BTCUSDT', [bar(), bar()]), 1)
            self.assertEqual(store.append('klines', 'BTCUSDT', [bar(receipt=101*HOUR)]), 0)
            self.assertEqual(store.append('klines', 'BTCUSDT', [bar(value='12')]), 1)
            self.assertEqual(store.count('klines', 'BTCUSDT'), 1)
            self.assertEqual(len(store.recent('klines', 'BTCUSDT', 1)), 2)
            self.assertNotIn('raw_payload', store.recent('klines', 'BTCUSDT', 1)[0])
            store.state_set('cursor', {'end': HOUR})
        with SharedPublicStore(self.root) as store:
            self.assertEqual(store.latest_event('klines', 'BTCUSDT'), HOUR-1)
            self.assertEqual(store.state_get('cursor'), {'end': HOUR})
            self.assertEqual(store.append('klines', 'BTCUSDT', [bar()]), 0)
        entries = [json.loads(line) for line in self.paths()[0].read_text().splitlines()]
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[1]['previous_hash'], entries[0]['record_hash'])
        self.assertIn('raw_payload', entries[0]['record'])

    def test_retention_unique_events_keeps_all_conflicts_and_old_dedup(self):
        with SharedPublicStore(self.root, kline_retention=2) as store:
            store.append('klines', 'BTCUSDT', [bar(0), bar(1), bar(2), bar(2, '12')])
            self.assertEqual(store.count('klines', 'BTCUSDT'), 2)
            rows = store.recent('klines', 'BTCUSDT', 99)
            self.assertEqual([row['close_time'] for row in rows], [2*HOUR-1, 3*HOUR-1, 3*HOUR-1])
            self.assertEqual(store.append('klines', 'BTCUSDT', [bar(0)]), 0)

    def test_crash_after_fsync_before_index_recovers(self):
        with SharedPublicStore(self.root) as store:
            store.append('klines', 'BTCUSDT', [bar()])
            with patch.object(store, '_index', side_effect=RuntimeError('simulated index failure')):
                with self.assertRaises(RuntimeError):
                    store.append('klines', 'BTCUSDT', [bar(1)])
            with self.assertRaises(RuntimeError):
                store.count('klines', 'BTCUSDT')
        with SharedPublicStore(self.root) as store:
            self.assertEqual(store.count('klines', 'BTCUSDT'), 2)
            self.assertEqual(store.append('klines', 'BTCUSDT', [bar(1)]), 0)

    def test_new_partition_crash_recovery_and_cold_rebuild(self):
        with SharedPublicStore(self.root) as store:
            with patch.object(store, '_index', side_effect=RuntimeError('crash')):
                with self.assertRaises(RuntimeError):
                    store.append('klines', 'BTCUSDT', [bar(receipt=48*HOUR), bar(1, receipt=72*HOUR)])
        with SharedPublicStore(self.root) as store:
            self.assertEqual(store.count('klines', 'BTCUSDT'), 2)
        # Only this isolated temporary fixture's rebuildable index is removed.
        (self.root/'data_lake/cache/shared_public_market.sqlite').unlink()
        with SharedPublicStore(self.root) as store:
            self.assertEqual(store.count('klines', 'BTCUSDT'), 2)

    def test_partial_tail_corruption_and_truncation_fail(self):
        with SharedPublicStore(self.root) as store:
            store.append('klines', 'BTCUSDT', [bar()])
        path = self.paths()[0]
        original = path.read_bytes()
        for tail in (b'{', b'not-json\n', b'{}\n'):
            path.write_bytes(original+tail)
            with self.assertRaises(ValueError):
                SharedPublicStore(self.root)
        path.write_bytes(original[:-1])
        with self.assertRaisesRegex(ValueError, 'truncated'):
            SharedPublicStore(self.root)

    def test_predecessor_mismatch_is_not_discarded(self):
        with SharedPublicStore(self.root) as store:
            store.append('klines', 'BTCUSDT', [bar()])
        path = self.paths()[0]
        line = path.read_bytes()
        with path.open('ab') as handle:
            handle.write(line)
        with self.assertRaisesRegex(ValueError, 'predecessor'):
            SharedPublicStore(self.root)

    def test_single_writer_and_bad_identity(self):
        with SharedPublicStore(self.root) as store:
            with self.assertRaises(OSError):
                SharedPublicStore(self.root)
            for kind, symbol in [('other', 'BTCUSDT'), ('klines', '../BTC'), ('klines', 'btcusdt')]:
                with self.assertRaises(ValueError):
                    store.append(kind, symbol, [bar()])
            with self.assertRaises(ValueError):
                store.append('klines', 'BTCUSDT', [dict(bar(), received_at_ms=True)])
        with SharedPublicStore(self.root):
            pass

    def test_funding_cache_and_absence(self):
        rows = [normalize_funding({'symbol': 'BTCUSDT', 'fundingTime': i*HOUR, 'fundingRate': '0'},
                                  symbol='BTCUSDT', requested_at_ms=100*HOUR,
                                  received_at_ms=100*HOUR+1) for i in range(4)]
        with SharedPublicStore(self.root, funding_retention=2) as store:
            self.assertIsNone(store.latest_event('funding', 'BTCUSDT'))
            self.assertIsNone(store.state_get('missing'))
            store.append('funding', 'BTCUSDT', rows)
            self.assertEqual([row['timestamp'] for row in store.recent('funding', 'BTCUSDT', 9)], [2*HOUR, 3*HOUR])

    def test_unicode_symbol_is_safe_component(self):
        symbol = '测试USDT'
        row = normalize_funding({'symbol': symbol, 'fundingTime': HOUR, 'fundingRate': '0'},
                                symbol=symbol, requested_at_ms=2*HOUR, received_at_ms=2*HOUR+1)
        with SharedPublicStore(self.root) as store:
            store.append('funding', symbol, [row])
        with SharedPublicStore(self.root) as store:
            self.assertEqual(store.count('funding', symbol), 1)

    def test_readonly_missing_is_explicit_and_creates_nothing(self):
        with self.assertRaisesRegex(FileNotFoundError, 'readonly shared public cache missing'):
            SharedPublicStore(self.root, readonly=True)
        self.assertFalse((self.root / 'data_lake').exists())

    def test_readonly_coherent_snapshot_while_writer_is_alive(self):
        writer = SharedPublicStore(self.root)
        reader = None
        try:
            writer.append('klines', 'BTCUSDT', [bar(0)])
            reader = SharedPublicStore(self.root, readonly=True)
            # The reader neither owns nor interferes with the writer lock.
            with self.assertRaises(OSError):
                SharedPublicStore(self.root)
            with reader.snapshot_read():
                self.assertEqual(reader.count('klines', 'BTCUSDT'), 1)
                writer.append('klines', 'BTCUSDT', [bar(1)])
                self.assertEqual(reader.count('klines', 'BTCUSDT'), 1)
            with reader.snapshot_read():
                self.assertEqual(reader.count('klines', 'BTCUSDT'), 2)
                self.assertEqual(reader.latest_event('klines', 'BTCUSDT'), 2*HOUR-1)
        finally:
            if reader is not None:
                reader.close()
            writer.close()

    def test_readonly_rejects_all_store_writes(self):
        with SharedPublicStore(self.root) as writer:
            writer.append('klines', 'BTCUSDT', [bar()])
        with SharedPublicStore(self.root, readonly=True) as reader:
            with self.assertRaisesRegex(RuntimeError, 'readonly'):
                reader.append('klines', 'BTCUSDT', [bar(1)])
            with self.assertRaisesRegex(RuntimeError, 'readonly'):
                reader.state_set('cursor', {'end': HOUR})


if __name__ == '__main__':
    unittest.main()

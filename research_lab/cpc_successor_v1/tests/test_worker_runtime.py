import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research_lab.cpc_successor_v1.worker_runtime import MarkStream, WriterLock
from research_lab.cpc_successor_v1.capture_store import CaptureStore
from research_lab.cpc_successor_v1.run_forward_capture import check_disk
from research_lab.cpc_successor_v1.run_sweep_worker import due_boundary


class LockTests(unittest.TestCase):
    def test_failed_http_attempt_budget_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'marks.sqlite'
            row = {'decision_time': 100, 'symbol': 'BTCUSDT', 'side': 'long'}
            store = CaptureStore(path)
            self.assertTrue(store.can_attempt(row, 200, maximum=2, interval_ms=100))
            store.record_attempt(row, 200)
            store = CaptureStore(path)
            self.assertFalse(store.can_attempt(row, 250, maximum=2, interval_ms=100))
            self.assertTrue(store.can_attempt(row, 300, maximum=2, interval_ms=100))
            store.record_attempt(row, 300)
            self.assertFalse(store.can_attempt(row, 1000, maximum=2, interval_ms=100))
    def test_sweep_waits_for_two_minute_cache_settlement(self):
        self.assertEqual(due_boundary(3_600_000 + 119_999), -1)
        self.assertEqual(due_boundary(3_600_000 + 120_000), 3_599_999)
    def test_second_writer_rejected_and_released_on_exit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'writer.lock'
            with WriterLock(path):
                with self.assertRaisesRegex(ValueError, 'forward_writer_already_running'):
                    with WriterLock(path):
                        pass
            with WriterLock(path):
                pass

    def test_disk_and_store_bounds(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch('shutil.disk_usage') as disk:
                disk.return_value.free = 100
                with self.assertRaisesRegex(ValueError, 'forward_disk_free_bound'):
                    check_disk(root, {'min_disk_free_bytes': 101})
                CaptureStore(root / 'cpc_successor_mark_capture.sqlite')
                with self.assertRaisesRegex(ValueError, 'forward_store_size_bound'):
                    check_disk(root, {'min_disk_free_bytes': 1, 'max_store_bytes': 1})


class StreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_subscription_changes_preserve_common_symbol_socket_and_marks(self):
        with tempfile.TemporaryDirectory() as folder:
            store = CaptureStore(Path(folder)/'marks.sqlite')
            queue = asyncio.Queue()
            sent, calls = [], []

            class Socket:
                async def __aenter__(self):
                    await queue.put(json.dumps({'e': 'markPriceUpdate', 's': 'BTCUSDT', 'E': 1000, 'p': '100'}))
                    return self
                async def __aexit__(self, *_):
                    pass
                async def recv(self):
                    return await queue.get()
                async def send(self, payload):
                    command = json.loads(payload)
                    sent.append(command)
                    await queue.put(json.dumps({'id': command['id'], 'result': None}))

            def factory(url, **options):
                calls.append(url)
                return Socket()

            stream = MarkStream(store, connect_factory=factory)
            try:
                await stream.subscribe(['BTCUSDT', 'ETHUSDT'])
                await stream.subscribe(['BTCUSDT', 'SOLUSDT'])
                await queue.put(json.dumps({'e': 'markPriceUpdate', 's': 'ETHUSDT', 'E': 2000, 'p': '100'}))
                await queue.put(json.dumps({'e': 'markPriceUpdate', 's': 'BTCUSDT', 'E': 2000, 'p': '101'}))
                for _ in range(50):
                    if stream.events_received == 2:
                        break
                    await asyncio.sleep(.01)
                self.assertEqual(len(calls), 1)
                self.assertEqual(stream.reconnects, 0)
                self.assertEqual([c['method'] for c in sent], ['UNSUBSCRIBE', 'SUBSCRIBE'])
                self.assertEqual(sent[0]['params'], ['ethusdt@markPrice@1s'])
                self.assertEqual(sent[1]['params'], ['solusdt@markPrice@1s'])
                self.assertEqual(len(store.events('BTCUSDT', 999, 2001, limit=3)), 2)
            finally:
                await stream.close()

    async def test_reconnect_and_same_subscription_keep_one_socket(self):
        with tempfile.TemporaryDirectory() as folder:
            store = CaptureStore(Path(folder) / 'marks.sqlite')
            calls = []
            hold = asyncio.Event()

            class Socket:
                def __init__(self, number):
                    self.number = number
                    self.sent = False

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *_):
                    pass

                async def recv(self):
                    if self.number == 1:
                        raise ConnectionError('simulated_disconnect')
                    if self.sent:
                        await hold.wait()
                    self.sent = True
                    return json.dumps({'e': 'markPriceUpdate', 's': 'BTCUSDT', 'E': 1000, 'p': '100'})

            def factory(url, **options):
                calls.append((url, options))
                return Socket(len(calls))

            stream = MarkStream(store, connect_factory=factory, retry_seconds=.01)
            try:
                await stream.subscribe(['BTCUSDT'])
                await stream.subscribe(['BTCUSDT'])
                self.assertEqual(len(calls), 2)
                self.assertEqual(stream.reconnects, 1)
                self.assertIsNone(stream.error_code)
                self.assertEqual(len(store.events('BTCUSDT', 999, 1001, limit=2)), 1)
                self.assertIn('/market/stream?', calls[0][0])
                self.assertEqual(calls[0][1]['max_queue'], 128)
                await stream.subscribe([])
                self.assertIsNone(stream.task)
            finally:
                await stream.close()

    async def test_idle_timeout_reconnects_without_fabricating_events(self):
        with tempfile.TemporaryDirectory() as folder:
            store = CaptureStore(Path(folder) / 'marks.sqlite')
            calls = []

            class Socket:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, *_):
                    pass

                async def recv(self):
                    await asyncio.sleep(10)

            def factory(*_, **__):
                calls.append(1)
                return Socket()

            stream = MarkStream(store, connect_factory=factory, retry_seconds=.01, idle_timeout=.01)
            stream.symbols = ('BTCUSDT',)
            stream.task = asyncio.create_task(stream._run())
            try:
                await asyncio.sleep(.08)
                self.assertGreaterEqual(stream.reconnects, 2)
                self.assertEqual(stream.events_received, 0)
                self.assertEqual(store.events('BTCUSDT', 0, 10000, limit=2), [])
            finally:
                await stream.close()

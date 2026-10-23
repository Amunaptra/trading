import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock
from research_lab.alpha_program_v1.shared_public_capture import SharedPublicCapture, HOUR_MS


class MissingClosedHourTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.now = [10 * HOUR_MS + 20_000]
        self.capture = SharedPublicCapture(Path(self.folder.name), AsyncMock(), clock=lambda: self.now[0])
        self.latest = {'BTCUSDT': 0, 'MISSINGUSDT': 0, 'CURRENTUSDT': 10 * HOUR_MS - 1}

        class Store:
            def latest_event(store, kind, symbol):
                return self.latest.get(symbol)

        self.capture.store = Store()
        self.capture.universe = list(self.latest)

    async def test_only_missing_nonbtc_queued_without_HTTP(self):
        self.assertEqual(self.capture.schedule_missing_closes(), 1)
        self.assertEqual(self.capture.close_notifications.get_nowait()[2], 'MISSINGUSDT')
        self.capture.transport.get_json.assert_not_awaited()
        self.assertEqual(self.capture.missing_close_repairs, 1)

    async def test_grace_and_fresh_bars_create_no_request(self):
        self.now[0] = 10 * HOUR_MS + 14_999
        self.assertEqual(self.capture.schedule_missing_closes(), 0)
        self.now[0] += 1
        self.latest['MISSINGUSDT'] = 10 * HOUR_MS - 1
        self.assertEqual(self.capture.schedule_missing_closes(), 0)

    async def test_ws_and_watchdog_deduplicate_pending_or_inflight_symbol(self):
        self.assertTrue(self.capture.queue_close_repair('MISSINGUSDT'))
        self.assertFalse(self.capture.queue_close_repair('MISSINGUSDT'))
        self.assertEqual(self.capture.schedule_missing_closes(), 0)
        self.capture.close_notifications.get_nowait()  # In flight, not yet completed.
        self.assertFalse(self.capture.queue_close_repair('MISSINGUSDT'))

    async def test_failure_retries_after_minute_and_completed_bar_stops_retry(self):
        self.capture.schedule_missing_closes()
        self.capture.close_notifications.get_nowait()
        self.capture._queued_close_symbols.discard('MISSINGUSDT')
        self.now[0] += 59_999
        self.assertEqual(self.capture.schedule_missing_closes(), 0)
        self.now[0] += 1
        self.assertEqual(self.capture.schedule_missing_closes(), 1)
        self.capture.close_notifications.get_nowait()
        self.capture._queued_close_symbols.discard('MISSINGUSDT')
        self.latest['MISSINGUSDT'] = 10 * HOUR_MS - 1
        self.now[0] += 60_000
        self.assertEqual(self.capture.schedule_missing_closes(), 0)

    async def test_worker_keeps_existing_latest_only_path_and_releases_dedup(self):
        self.capture.schedule_missing_closes()
        self.capture.write_status = lambda: None

        async def repaired(symbol, budget, *, latest_only=False):
            self.assertEqual(symbol, 'MISSINGUSDT')
            self.assertTrue(latest_only)
            self.assertEqual(budget.remaining, 1)
            self.capture.stop.set()

        self.capture.capture_klines = repaired
        await asyncio.wait_for(self.capture.process_close_notifications(), timeout=1)
        self.assertEqual(self.capture._queued_close_symbols, set())
        self.assertEqual(self.capture.close_notifications.qsize(), 0)

    async def test_failed_worker_releases_dedup_not_a_stuck_queue(self):
        self.capture.schedule_missing_closes()
        self.capture.write_status = lambda: None

        async def failed(*args, **kwargs):
            self.capture.stop.set()
            raise OSError('injected')

        self.capture.capture_klines = failed
        with self.assertLogs(level='ERROR'):
            await asyncio.wait_for(self.capture.process_close_notifications(), timeout=1)
        self.assertEqual(self.capture._queued_close_symbols, set())
        self.assertTrue(self.capture.last_error.startswith('ws_repair:'))

    async def test_full_queue_and_universe_bound_cannot_grow_unbounded(self):
        for i in range(4096):
            self.capture.close_notifications.put_nowait((1, i, str(i)))
        self.assertFalse(self.capture.queue_close_repair('MISSINGUSDT'))
        self.assertEqual(self.capture._queued_close_symbols, set())
        self.capture.universe = ['X' + str(i) for i in range(1025)]
        with self.assertRaises(ValueError):
            self.capture.schedule_missing_closes()

    async def test_previous_hour_retry_does_not_delay_new_hour(self):
        self.now[0] = 11 * HOUR_MS - 10_000
        self.capture.schedule_missing_closes()
        self.capture.close_notifications.get_nowait()
        self.capture._queued_close_symbols.discard('MISSINGUSDT')
        self.now[0] = 11 * HOUR_MS + 15_000
        self.latest['CURRENTUSDT'] = 11 * HOUR_MS - 1
        self.assertEqual(self.capture.schedule_missing_closes(), 1)


if __name__ == '__main__':
    unittest.main()

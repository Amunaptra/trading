import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from research_lab.alpha_program_v1.shared_public_capture import (
    SharedPublicCapture, RequestBudget, RateLimited, KLINES_ENDPOINT, Response, HOUR_MS,
)
from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore


class SchedulerTests(unittest.IsolatedAsyncioTestCase):
    async def test_missed_btc_close_repaired_without_waiting_for_rotation(self):
        class Store:
            def latest_event(self, kind, symbol):
                return 1
        self.capture.store = Store()
        self.capture.universe = ['BTCUSDT']
        async def capture(symbol, budget, *, latest_only=False):
            self.assertEqual(symbol, 'BTCUSDT')
            self.assertTrue(latest_only)
            self.capture.stop.set()
        self.capture.capture_klines = capture
        self.capture.write_status = lambda: None
        await self.capture.monitor_btc_close()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.transport = AsyncMock()
        self.capture = SharedPublicCapture(Path(self.temp.name), self.transport)

    async def test_backfill_and_repair_share_retry_after_and_pacing(self):
        now = [100.0]
        waits = []

        async def wait(delay):
            waits.append(delay)
            now[0] += delay

        self.capture._stop_wait = wait
        self.transport.get_json.side_effect = [RateLimited(429, 12), Response([], 1, 2), Response([], 3, 4)]
        with patch('research_lab.alpha_program_v1.shared_public_capture.time.monotonic', lambda: now[0]):
            with self.assertRaises(RateLimited):
                await self.capture._request(RequestBudget(4), KLINES_ENDPOINT, {})
            await self.capture._request(RequestBudget(1), KLINES_ENDPOINT, {})
            await self.capture._request(RequestBudget(4), KLINES_ENDPOINT, {})
        self.assertEqual(waits, [12.0, 1.0])

    async def test_stop_during_backoff_does_not_send(self):
        async def wait(delay):
            self.capture.stop.set()
        self.capture._stop_wait = wait
        self.capture._retry_until = float('inf')
        result = await self.capture._request(RequestBudget(1), KLINES_ENDPOINT, {})
        self.assertIsNone(result)
        self.transport.get_json.assert_not_awaited()

    async def test_failed_symbol_advances_persistent_rotation(self):
        class Store:
            state = {}
            def state_get(self, key):
                return self.state.get(key)
            def state_set(self, key, value):
                self.state[key] = value
        store = Store()
        self.capture.store = store
        self.capture.universe = ['BTCUSDT', 'ETHUSDT']
        self.capture.refresh_universe = AsyncMock()
        self.capture.capture_klines = AsyncMock(side_effect=ValueError('bad payload'))
        with self.assertRaises(ValueError):
            await self.capture.cycle()
        self.assertEqual(store.state['capture_rotation_v1']['index'], 1)

    def test_invalid_retry_after_is_bounded(self):
        self.assertEqual(RateLimited(429, float('nan')).retry_after_seconds, 60)
        self.assertEqual(RateLimited(429, -2).retry_after_seconds, 1)

    async def test_initial_cycle_failure_is_retried_without_exiting(self):
        calls = []
        async def cycle():
            calls.append(1)
            if len(calls) == 1:
                raise ValueError('temporary startup failure')
            self.capture.stop.set()
        self.capture.cycle = cycle
        self.capture.write_status = lambda: None
        self.capture._stop_wait = AsyncMock()
        with patch('research_lab.alpha_program_v1.shared_public_capture.SharedPublicStore'):
            await self.capture.run()
        self.assertEqual(len(calls), 2)

    async def test_live_repair_does_not_skip_backfill_after_restart(self):
        current = 3000 * HOUR_MS
        starts = []
        async def request(endpoint, params):
            start = params['startTime']
            starts.append(start)
            row = [start, '10', '12', '9', '11', '100', start + HOUR_MS-1,
                   '1000', 20, '40', '400', '0']
            return Response([row], current, current+1)
        self.transport.get_json.side_effect = request
        with SharedPublicStore(Path(self.temp.name)) as store:
            self.capture.store = store
            self.capture.clock = lambda: current
            self.capture._stop_wait = AsyncMock()
            await self.capture.capture_klines('BTCUSDT', RequestBudget(1))
            first_cursor = store.state_get('kline_backfill_cursor_v1:BTCUSDT')
            await self.capture.capture_klines('BTCUSDT', RequestBudget(1), latest_only=True)
            self.assertEqual(store.state_get('kline_backfill_cursor_v1:BTCUSDT'), first_cursor)
        with SharedPublicStore(Path(self.temp.name)) as store:
            restarted = SharedPublicCapture(Path(self.temp.name), self.transport, clock=lambda: current)
            restarted.store = store
            await restarted.capture_klines('BTCUSDT', RequestBudget(1))
        self.assertEqual(starts, [840*HOUR_MS, 2998*HOUR_MS, 841*HOUR_MS])

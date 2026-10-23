"""Offline contract tests for the sole shared OI writer's optional scope."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from research_lab.alpha_program_v1 import liquidation_stabilization_forward_capture as capture_module


class SharedOIScopeTest(unittest.TestCase):
    def test_optional_config_preserves_default_and_cli_precedence(self):
        config = self.root / 'capture-config.json'
        self.assertIsNone(capture_module.configured_oi_symbols_file(None, config))
        config.write_text('broken')
        explicit = Path('explicit.json')
        self.assertEqual(capture_module.configured_oi_symbols_file(explicit, config), explicit)
        with self.assertRaises(ValueError):
            capture_module.configured_oi_symbols_file(None, config)

    def test_enabled_config_only_selects_shared_public_membership(self):
        config = self.root / 'capture-config.json'
        payload = {'schema_version': 'SharedOICaptureConfigV1', 'enabled': True,
                   'symbols_file': 'research_lab/runtime/shared_public_universe.json'}
        config.write_text(json.dumps(payload))
        self.assertEqual(capture_module.configured_oi_symbols_file(None, config), Path(payload['symbols_file']))
        payload['symbols_file'] = '../../other.json'
        config.write_text(json.dumps(payload))
        with self.assertRaises(ValueError):
            capture_module.configured_oi_symbols_file(None, config)
        payload['enabled'] = False
        config.write_text(json.dumps(payload))
        self.assertIsNone(capture_module.configured_oi_symbols_file(None, config))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.scope = self.root / "universe.json"
        self.now = 1_800_000_000_000
        self.clock = patch.object(capture_module, "now_ms", return_value=self.now)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.write_scope(["BTCUSDT", "SOLUSDT"])

    def write_scope(self, symbols, **changes):
        data = dict(schema_version="SharedPublicUniverseV1", symbols=symbols,
                    market_environment="binance_usdm_public", received_at_ms=self.now,
                    source_ref="public exchangeInfo")
        data.update(changes)
        self.scope.write_text(json.dumps(data), encoding="utf-8")

    def make_capture(self, optin=True):
        return capture_module.ForwardCapture(
            symbols=["BTCUSDT", "ETHUSDT"], liquidation_root=self.root / "liq",
            coverage_root=self.root / "coverage", oi_root=self.root / "oi",
            status_path=self.root / "status.json", oi_symbols_file=self.scope if optin else None)

    def test_scope_is_separate_and_reloaded(self):
        capture = self.make_capture()
        self.assertEqual(capture.oi_symbols, ["BTCUSDT", "SOLUSDT"])
        self.assertEqual(capture.symbols, ["BTCUSDT", "ETHUSDT"])
        self.assertEqual(capture.coverage.symbols, ("BTCUSDT", "ETHUSDT"))
        self.assertIsNone(capture.handle_force_order(json.dumps({"o": {"s": "SOLUSDT"}})))
        self.assertEqual(capture.websocket_non_target, 1)
        self.write_scope(["ADAUSDT"])
        self.assertEqual(capture.reload_oi_scope(), ["ADAUSDT"])
        self.assertEqual(self.make_capture(False).oi_symbols, ["BTCUSDT", "ETHUSDT"])

    def test_bad_scope_never_falls_back(self):
        for symbols in ([], ["btcusdt"], ["BTCUSDT", "BTCUSDT"], ["SOLUSDT", "BTCUSDT"], ["BAD-USD"], ["X" * 65]):
            self.write_scope(symbols)
            with self.assertRaises(ValueError):
                self.make_capture()
        for receipt in (self.now + 1, self.now - 86_400_001):
            self.write_scope(["BTCUSDT"], received_at_ms=receipt)
            with self.assertRaises(ValueError):
                self.make_capture()
        self.write_scope(["BTCUSDT"])
        capture = self.make_capture()
        self.scope.unlink()
        with self.assertRaises(OSError):
            capture.reload_oi_scope()
        self.assertIsNotNone(capture.oi_scope_error)

    def test_unicode_exchange_symbol_and_bounded_reverse_reader(self):
        self.write_scope(["测试USDT"])
        self.assertEqual(self.make_capture().oi_symbols, ["测试USDT"])
        path = self.root / "lines"
        path.write_bytes(b"first\nsecond\nthird\n")
        self.assertEqual(list(capture_module._reverse_lines(path, 3)),
                         [b"", b"third", b"second", b"first"])
        path.write_bytes(b"first\nlast")
        self.assertEqual(list(capture_module._reverse_lines(path, 2)), [b"last", b"first"])

    def test_bootstrap_limits_receipt_partition_and_dedup(self):
        capture = self.make_capture()
        timestamp = self.now - 2 * 86_400_000
        class Response:
            status = 200
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            def raise_for_status(self): pass
            async def json(self):
                return [dict(symbol="SOLUSDT", timestamp=timestamp,
                             sumOpenInterest="10", sumOpenInterestValue="20")]
        class Session:
            def get(self, url):
                self.url = url
                return Response()
        session = Session()
        self.assertEqual(asyncio.run(capture.fetch_oi(session, "SOLUSDT")), 1)
        self.assertEqual(parse_qs(urlparse(session.url).query)["limit"], ["165"])
        paths = list((self.root / "oi").glob("date=*/observations.jsonl"))
        record = json.loads(paths[0].read_text())
        self.assertEqual(paths[0].parent.name, "date=" + capture_module.utc_iso(self.now)[:10])
        self.assertEqual(record["period_end_ms"], timestamp)
        self.assertEqual(record["partition_timestamp_semantics"], "RECEIPT_TIME")
        capture._oi_next_request_at = 0
        self.assertEqual(asyncio.run(capture.fetch_oi(session, "SOLUSDT")), 0)
        self.assertEqual(parse_qs(urlparse(session.url).query)["limit"], ["500"])
        self.assertEqual(capture_module.verify_chain(paths)["records"], 1)
        capture.last_oi_timestamp["SOLUSDT"] = self.now
        capture._oi_next_request_at = 0
        asyncio.run(capture.fetch_oi(session, "SOLUSDT"))
        self.assertEqual(parse_qs(urlparse(session.url).query)["limit"], ["3"])

    def test_stop_prevents_request_and_interrupts_backoff(self):
        capture = self.make_capture()
        capture.stop.set()
        self.assertEqual(asyncio.run(capture.fetch_oi(None, "SOLUSDT")), 0)
        self.assertTrue(asyncio.run(capture.wait_or_stop(3600)))
        self.assertEqual(capture.oi_requests, 0)

    def test_rate_limit_retry_after(self):
        capture = self.make_capture()
        class Response:
            status = 429
            headers = {"Retry-After": "120"}
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
        class Session:
            def get(self, url): return Response()
        with self.assertRaises(capture_module.OIRateLimitError) as caught:
            asyncio.run(capture.fetch_oi(Session(), "SOLUSDT"))
        self.assertEqual(caught.exception.retry_seconds, 120)
        self.assertGreater(capture._oi_next_request_at, 0)

    def test_second_running_writer_is_rejected_and_lock_released(self):
        first = self.make_capture()
        second = self.make_capture()
        async def contend():
            with self.assertRaises(OSError):
                await second.run()
        first._run_locked = contend
        asyncio.run(first.run())
        second._run_locked = AsyncMock()
        asyncio.run(second.run())
        second._run_locked.assert_awaited_once()

    def test_wait_is_interruptible_after_it_starts(self):
        capture = self.make_capture()
        async def exercise():
            task = asyncio.create_task(capture.wait_or_stop(3600))
            await asyncio.sleep(0)
            capture.stop.set()
            self.assertTrue(await asyncio.wait_for(task, timeout=1))
        asyncio.run(exercise())


if __name__ == "__main__":
    unittest.main()

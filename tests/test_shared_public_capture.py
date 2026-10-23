from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.shared_public_capture import (
    RequestBudget,
    Response,
    SharedPublicCapture,
    STABLE_BASES,
    healthcheck,
)
from research_lab.alpha_program_v1.shared_public_protocol import (
    EXCHANGE_INFO_ENDPOINT,
    FUNDING_ENDPOINT,
    HOUR_MS,
    KLINES_ENDPOINT,
)
from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore


NOW = 10_000 * HOUR_MS + 1234


def candle(open_time: int, close: str = "11") -> list:
    return [open_time, "10", "12", "9", close, "100", open_time + HOUR_MS - 1,
            "1050", 42, "55", "580", "0"]


def symbol_row(symbol: str, **changes: object) -> dict:
    row = {"symbol": symbol, "status": "TRADING", "contractType": "PERPETUAL",
           "quoteAsset": "USDT", "marginAsset": "USDT", "underlyingType": "COIN"}
    row.update(changes)
    return row


class ScriptedTransport:
    def __init__(self, scripts: dict[str, list[object]]):
        self.scripts = {key: list(values) for key, values in scripts.items()}
        self.calls: list[tuple[str, dict]] = []

    async def get_json(self, endpoint: str, params: dict) -> Response:
        self.calls.append((endpoint, dict(params)))
        value = self.scripts[endpoint].pop(0)
        if isinstance(value, Exception):
            raise value
        requested, received = NOW - 20, NOW - 10
        return Response(value, requested, received)


class SharedPublicCaptureTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    async def test_universe_is_full_scope_filtered_and_shared_atomically(self) -> None:
        payload = {"symbols": [
            symbol_row("ETHUSDT"), symbol_row("BTCUSDT"), symbol_row("USDCUSDT"),
            symbol_row("XRPBUSD"), symbol_row("OLDUSDT", status="BREAK"),
            symbol_row("QUARTERUSDT", contractType="CURRENT_QUARTER"),
        ]}
        transport = ScriptedTransport({EXCHANGE_INFO_ENDPOINT: [payload, payload]})
        capture = SharedPublicCapture(self.root, transport, clock=lambda: NOW)
        with SharedPublicStore(self.root) as store:
            capture.store = store
            symbols = await capture.refresh_universe(RequestBudget(1))
            await capture.refresh_universe(RequestBudget(1))
            state = store.state_get("public_universe")
        self.assertEqual(["BTCUSDT", "ETHUSDT"], symbols)
        self.assertEqual(symbols, state["symbols"])
        self.assertEqual(sorted(STABLE_BASES), state["stable_base_exclusions"])
        disk = json.loads(capture.universe_path.read_text())
        self.assertEqual(state, disk)
        self.assertEqual(NOW - 20, disk["requested_at_ms"])
        self.assertEqual(NOW - 10, disk["received_at_ms"])
        durable = next((self.root / "data_lake/market_state/binance_usdm/exchange_info").glob("date=*/observations.jsonl"))
        record = json.loads(durable.read_text().splitlines()[0])
        self.assertEqual(1, len(durable.read_text().splitlines()))
        self.assertEqual(disk["source_ref"], record["source_ref"])
        self.assertIsNone(record["previous_record_sha256"])

    async def test_history_failure_resume_and_overlap_are_idempotent(self) -> None:
        first_open = (NOW // HOUR_MS) * HOUR_MS - 3 * HOUR_MS
        page = [candle(first_open), candle(first_open + HOUR_MS)]
        overlap_page = [candle(first_open + HOUR_MS)]
        transport = ScriptedTransport({KLINES_ENDPOINT: [page, RuntimeError("network"), overlap_page]})
        capture = SharedPublicCapture(self.root, transport, request_budget=10, clock=lambda: NOW)
        with SharedPublicStore(self.root) as store:
            capture.store = store
            with self.assertRaisesRegex(RuntimeError, "network"):
                await capture.capture_klines("BTCUSDT", RequestBudget(2))
            self.assertEqual(2, store.count("klines", "BTCUSDT"))
            # Restart semantics derive the cursor from durable store state. The
            # overlap response is a duplicate and must not append again.
            appended = await capture.capture_klines("BTCUSDT", RequestBudget(1), latest_only=True)
            self.assertEqual(0, appended)
            self.assertEqual(2, store.count("klines", "BTCUSDT"))
        raw_path = next((self.root / "data_lake/market_state/binance_usdm/closed_klines_1h").glob("date=*/symbol=BTCUSDT/observations.jsonl"))
        self.assertEqual(NOW - 20, json.loads(raw_path.read_text().splitlines()[0])["record"]["requested_at_ms"])

    async def test_funding_keeps_zero_settlement_and_real_receipt(self) -> None:
        funding = [{"symbol": "BTCUSDT", "fundingTime": NOW - HOUR_MS,
                    "fundingRate": "0.00000000"}]
        transport = ScriptedTransport({FUNDING_ENDPOINT: [funding, funding]})
        capture = SharedPublicCapture(self.root, transport, clock=lambda: NOW)
        with SharedPublicStore(self.root) as store:
            capture.store = store
            self.assertEqual(1, await capture.capture_funding("BTCUSDT", RequestBudget(1)))
            self.assertEqual(0, await capture.capture_funding("BTCUSDT", RequestBudget(1)))
            row = store.recent("funding", "BTCUSDT", 31)[0]
        self.assertEqual("0E-8", row["funding_rate"])
        self.assertEqual(NOW - 20, row["requested_at_ms"])
        self.assertEqual(NOW - 10, row["received_at_ms"])
        self.assertEqual(FUNDING_ENDPOINT, row["endpoint"])

    async def test_closed_websocket_message_only_enqueues_known_symbol_repair(self) -> None:
        capture = SharedPublicCapture(self.root, ScriptedTransport({}), clock=lambda: NOW)
        capture.universe = ["BTCUSDT"]
        event = {"stream": "btcusdt@kline_1h", "data": {"e": "kline", "s": "BTCUSDT",
                 "k": {"s": "BTCUSDT", "i": "1h", "x": True}}}
        self.assertTrue(capture.handle_ws_message(json.dumps(event), NOW - 5))
        self.assertEqual("BTCUSDT", capture.close_notifications.get_nowait()[2])
        event["data"]["k"]["x"] = False
        self.assertFalse(capture.handle_ws_message(json.dumps(event)))
        event["data"]["s"] = event["data"]["k"]["s"] = "ETHUSDT"
        event["data"]["k"]["x"] = True
        self.assertFalse(capture.handle_ws_message(json.dumps(event)))

    async def test_btc_close_repair_is_prioritized_over_existing_symbol_queue(self) -> None:
        capture = SharedPublicCapture(self.root, ScriptedTransport({}), clock=lambda: NOW)
        capture.universe = ["ALTUSDT", "BTCUSDT"]
        for symbol in ("ALTUSDT", "BTCUSDT"):
            event = {"data": {"e": "kline", "s": symbol,
                              "k": {"s": symbol, "i": "1h", "x": True}}}
            self.assertTrue(capture.handle_ws_message(json.dumps(event)))
        self.assertEqual("BTCUSDT", capture.close_notifications.get_nowait()[2])

    def test_healthcheck_is_bounded_and_never_implies_orders(self) -> None:
        path = self.root / "status.json"
        path.write_text(json.dumps({"schema_version": "SharedPublicCaptureStatusV1",
                                    "last_success_ms": NOW - 1000, "orders_enabled": False,
                                    "health_state": "HEALTHY"}))
        self.assertTrue(healthcheck(path, max_age_ms=2000, clock=lambda: NOW))
        self.assertFalse(healthcheck(path, max_age_ms=500, clock=lambda: NOW))
        payload = json.loads(path.read_text())
        payload["health_state"] = "DEGRADED"
        path.write_text(json.dumps(payload))
        self.assertFalse(healthcheck(path, max_age_ms=2000, clock=lambda: NOW))
        payload["health_state"] = "HEALTHY"
        payload["orders_enabled"] = True
        path.write_text(json.dumps(payload))
        self.assertFalse(healthcheck(path, max_age_ms=2000, clock=lambda: NOW))


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from decimal import Decimal

from tools.cpc_demo_chain_probe import Journal, cleanup_owned, preflight, probe_geometry, position_row, demo_quote_and_commission, exchange_rules


class FakeClient:
    base_url = "https://demo-fapi.binance.com"
    def __init__(self):
        self.cancelled = []
        self.submitted = []
        self.risk = {"ok": True, "data": [{"symbol": "ETHUSDT", "positionAmt": "0"}]}
        self.algos = {"ok": True, "data": []}
    def position_risk(self, symbol=None): return self.risk
    def open_orders(self, symbol=None): return {"ok": True, "data": []}
    def open_algo_orders(self, symbol=None): return self.algos
    def account(self): return {"ok": True, "data": {"multiAssetsMargin": False}}
    def signed_get(self, path, params=None): return {"ok": True, "data": {"dualSidePosition": False}}
    def submit_order(self, request): self.submitted.append(request); return {"ok": True, "data": {}}
    def cancel_algo_order(self, symbol, algo_id=None, client_algo_id=None):
        self.cancelled.append((symbol, algo_id, client_algo_id)); return {"ok": True, "data": {}}


class ProbeSafetyTest(unittest.TestCase):
    def test_demo_filters_are_saved_in_existing_v4_cache_shape(self):
        import json
        client = FakeClient()
        payload = {"symbols": [{"symbol": "ETHUSDT", "filters": [
            {"filterType": "LOT_SIZE", "stepSize": "0.001", "minQty": "0.001"},
            {"filterType": "PRICE_FILTER", "tickSize": "0.01"},
            {"filterType": "MIN_NOTIONAL", "notional": "5"}]}]}
        def read(path, params=None):
            self.assertEqual(path, "/fapi/v1/exchangeInfo")
            return {"ok": True, "data": payload}
        client.signed_get = read
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "filters.json"
            result = exchange_rules(client, "ETHUSDT", cache)
            self.assertEqual(result["tick"], Decimal("0.01"))
            self.assertEqual(json.loads(cache.read_text()), payload)

    def test_fee_precedes_quote_and_venue_event_time_is_preserved(self):
        calls = []
        client = FakeClient()
        def signed_get(path, params=None):
            calls.append(path)
            return {"ok": True, "data": (
                {"takerCommissionRate": "0.0004"} if path.endswith("commissionRate")
                else {"bidPrice": "100", "askPrice": "100.01", "time": 123456})}
        client.signed_get = signed_get
        quote, fee = demo_quote_and_commission(client, "ETHUSDT")
        self.assertEqual(calls, ["/fapi/v1/commissionRate", "/fapi/v1/ticker/bookTicker"])
        self.assertEqual(quote["observed_at_ms"], 123456)
        self.assertEqual(fee["taker_rate"], "0.0004")

    def test_empty_v3_positions_are_flat(self):
        client = FakeClient()
        client.risk = {"ok": True, "data": []}
        self.assertIsNone(position_row(client, "ETHUSDT"))

    def test_frozen_stop_and_single_2r_geometry_both_sides(self):
        for side in ("long", "short"):
            anchor, stop, target = probe_geometry(side, Decimal("100"), Decimal("100.01"),
                                                   Decimal("2"), Decimal("0.01"))
            self.assertEqual(abs(anchor - stop), Decimal("2.50"))
            self.assertEqual(abs(target - anchor), 2 * abs(anchor - stop))
            if side == "long":
                self.assertLessEqual(anchor, Decimal("100.01") * Decimal("1.0015"))
                self.assertLess(stop, anchor)
            else:
                self.assertGreaterEqual(anchor, Decimal("100") * Decimal("0.9985"))
                self.assertGreater(stop, anchor)

    def test_tighter_probe_band_does_not_change_exit_policy(self):
        anchor, stop, target = probe_geometry("long", Decimal("100"), Decimal("100.01"),
                                              Decimal("2"), Decimal("0.01"), Decimal("3"))
        self.assertLessEqual(anchor, Decimal("100.01") * Decimal("1.0003"))
        self.assertEqual(anchor - stop, Decimal("2.50"))
        self.assertEqual(target - anchor, Decimal("5"))
        with self.assertRaisesRegex(RuntimeError, "approved_maximum"):
            probe_geometry("long", Decimal("100"), Decimal("100.01"), Decimal("2"),
                           Decimal("0.01"), Decimal("16"))

    def test_failed_position_read_is_not_flat(self):
        client = FakeClient()
        client.risk = {"ok": False, "error": {"code": 500}}
        with self.assertRaisesRegex(RuntimeError, "position_risk_read_failed"):
            preflight(client, "ETHUSDT")

    def test_mainnet_is_rejected_before_account_reads(self):
        client = FakeClient()
        client.base_url = "https://fapi.binance.com"
        with self.assertRaisesRegex(RuntimeError, "exact_demo_hostname_required"):
            preflight(client, "ETHUSDT")

    def test_cleanup_cancels_only_owned_protection(self):
        client = FakeClient()
        client.algos = {"ok": True, "data": [
            {"clientAlgoId": "owned-stop", "algoId": 11},
            {"clientAlgoId": "unrelated", "algoId": 12},
        ]}
        original = client.cancel_algo_order
        def cancel(symbol, algo_id=None, client_algo_id=None):
            result = original(symbol, algo_id, client_algo_id)
            client.algos["data"] = [x for x in client.algos["data"] if x.get("algoId") != algo_id]
            return result
        client.cancel_algo_order = cancel
        with tempfile.TemporaryDirectory() as tmp:
            journal = Journal(Path(tmp) / "events.jsonl", "test")
            self.assertTrue(cleanup_owned(client, "ETHUSDT", True, "entry1", {"owned-stop"}, journal))
        self.assertEqual(client.cancelled, [("ETHUSDT", 11, None)])

    def test_cleanup_read_failure_never_reports_success(self):
        client = FakeClient()
        client.risk = {"ok": False, "error": {"code": 500}}
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(cleanup_owned(client, "ETHUSDT", True, "entry1", set(), Journal(Path(tmp) / "e", "t")))


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import copy
import unittest

from research_lab.alpha_program_v1.cpc_v4_gateway import (
    CpcV4Gateway,
    DemoEndpointError,
    DemoSymbolUnavailableError,
    LookupStatus,
    classify_ioc_outcome,
    require_demo_base_url,
)


class FakeClient:
    base_url = "https://demo-fapi.binance.com"

    def __init__(self):
        self.submit_calls = []
        self.protection_calls = []

    def submit_order(self, request):
        self.submit_calls.append(request)
        return {"ok": True, "data": {"status": "EXPIRED", "executedQty": "0", "origQty": request["quantity"]}}

    def submit_algo_order(self, request):
        self.protection_calls.append(request)
        return {"ok": True, "data": {"algoId": 7}}


class EvidenceClient(FakeClient):
    public_base_url = "https://fapi.binance.com"

    def __init__(self, symbol="BTCUSDT"):
        super().__init__()
        self.symbol = symbol
        self.leverage = 10
        self.signed_get_calls = []

    def signed_get(self, path, params=None):
        self.signed_get_calls.append((path, params))
        if path.endswith("commissionRate"):
            return {"ok": True, "data": {"takerCommissionRate": "0.0004"}}
        if path.endswith("bookTicker"):
            return {"ok": True, "data": {"bidPrice": "99.9", "askPrice": "100.1"}}
        if path.endswith("exchangeInfo"):
            return {"ok": True, "data": {"symbols": [{"symbol": self.symbol,
                "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT",
                "filters": [
                {"filterType": "PRICE_FILTER", "tickSize": "0.1"},
                {"filterType": "LOT_SIZE", "stepSize": "0.001", "minQty": "0.001", "maxQty": "100"},
                {"filterType": "MIN_NOTIONAL", "notional": "5"},
            ]}]}}
        if path.endswith("positionSide/dual"):
            return {"ok": True, "data": {"dualSidePosition": False}}
        if path.endswith("multiAssetsMargin"):
            return {"ok": True, "data": {"multiAssetsMargin": False}}
        if path.endswith("premiumIndex"):
            return {"ok": True, "data": {"markPrice": "100"}}
        raise AssertionError(path)

    def _request(self, method, base, path, params, signed=False):
        return {"ok": True, "data": {"price": "100"}}

    def position_risk(self, symbol=None):
        return {"ok": True, "data": ([{"symbol": self.symbol, "positionAmt": "0",
                                        "marginType": "isolated", "leverage": str(self.leverage)}])}

    def open_orders(self, symbol=None):
        return {"ok": True, "data": []}

    def open_algo_orders(self, symbol=None):
        return {"ok": True, "data": []}

    def account(self):
        return {"ok": True, "data": {"multiAssetsMargin": False}}

    def set_margin_type(self, symbol, margin):
        return {"ok": True}

    def set_leverage(self, symbol, leverage):
        self.leverage = leverage
        return {"ok": True}


class FlatOmittedEvidenceClient(EvidenceClient):
    def position_risk(self, symbol=None):
        return {"ok": True, "data": []}

    def set_margin_type(self, symbol, margin):
        return {"ok": False, "data": {"code": -4046, "msg": "No need to change margin type."}}


class FlakyPublicEvidenceClient(EvidenceClient):
    def __init__(self):
        super().__init__()
        self.public_attempts = 0

    def _request(self, method, base, path, params, signed=False):
        self.public_attempts += 1
        if self.public_attempts == 1:
            return {"ok": False, "http_status": None, "error": "temporary_network_failure"}
        return {"ok": True, "data": {"price": "100"}}


def ioc_request(**overrides):
    request = {
        "symbol": "BTCUSDT",
        "side": "BUY",
        "type": "LIMIT",
        "timeInForce": "IOC",
        "quantity": "1",
        "price": "100",
        "newClientOrderId": "p0_exec_123",
    }
    request.update(overrides)
    return request


class DemoGateTests(unittest.TestCase):
    def test_exact_https_demo_hostname_is_required(self):
        self.assertEqual(require_demo_base_url("https://demo-fapi.binance.com/"), "https://demo-fapi.binance.com")
        for url in (
            "https://fapi.binance.com",
            "https://evil.demo-fapi.binance.com",
            "http://demo-fapi.binance.com",
            "https://demo-fapi.binance.com:443",
            "",
        ):
            with self.subTest(url=url):
                with self.assertRaises(DemoEndpointError):
                    require_demo_base_url(url)


class PureIocClassifierTests(unittest.TestCase):
    def test_zero_partial_and_full_fill_are_deterministic(self):
        for executed, expected, protection in (
            ("0", "ioc_zero_fill_terminal", False),
            ("0.5", "ioc_partial_fill", True),
            ("1", "ioc_full_fill", True),
        ):
            with self.subTest(executed=executed):
                result = classify_ioc_outcome(
                    ioc_request(),
                    {"ok": True, "data": {"status": "EXPIRED", "executedQty": executed, "origQty": "1"}},
                )
                self.assertEqual(result["classification"], expected)
                self.assertEqual(result["protection_required"], protection)
                self.assertTrue(result["terminal"])

    def test_submit_failure_requires_reconciliation_and_is_not_a_negative_lookup(self):
        result = classify_ioc_outcome(ioc_request(), {"ok": False, "http_status": 500, "error": "timeout"})
        self.assertEqual(result["classification"], "submit_failed")
        self.assertTrue(result["reconciliation_required"])
        self.assertFalse(result["terminal"])

    def test_non_ioc_is_not_reclassified_as_ioc(self):
        result = classify_ioc_outcome(ioc_request(timeInForce="GTC"), {"ok": True, "data": {}})
        self.assertEqual(result["classification"], "not_ioc")
        self.assertFalse(result["is_ioc"])


class LookupAndTransportTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.terminal_calls = []
        self.open_calls = []

    def gateway(self, terminal, open_orders):
        def terminal_read(symbol, client_id):
            self.terminal_calls.append((symbol, client_id))
            return terminal

        def open_read(symbol):
            self.open_calls.append(symbol)
            return open_orders

        return CpcV4Gateway(
            self.client,
            terminal_order_lookup=terminal_read,
            open_orders_lookup=open_read,
        )

    def test_terminal_found_is_preferred_and_open_orders_is_not_scanned(self):
        order = {"clientOrderId": "p0_exec_123", "status": "FILLED", "executedQty": "1", "origQty": "1"}
        result = self.gateway({"ok": True, "data": order}, {"ok": True, "data": []}).lookup_order_by_client_id("btcusdt", "p0_exec_123")
        self.assertEqual(result["status"], LookupStatus.FOUND.value)
        self.assertEqual(result["source"], "terminal_order_query")
        self.assertEqual(self.open_calls, [])

    def test_terminal_not_found_then_open_found_returns_found(self):
        result = self.gateway(
            {"ok": False, "http_status": 400, "error": {"code": -2013, "msg": "Order does not exist."}},
            {"ok": True, "data": [{"clientOrderId": "p0_exec_123", "status": "EXPIRED"}]},
        ).lookup_order_by_client_id("BTCUSDT", "p0_exec_123")
        self.assertEqual(result["status"], LookupStatus.FOUND.value)
        self.assertEqual(result["source"], "open_orders")
        self.assertEqual(len(self.open_calls), 1)

    def test_terminal_not_found_and_successful_empty_open_scan_is_not_found(self):
        result = self.gateway(
            {"ok": False, "error": {"code": -2013}}, {"ok": True, "data": []}
        ).lookup_order_by_client_id("BTCUSDT", "p0_exec_123")
        self.assertEqual(result["status"], LookupStatus.NOT_FOUND.value)

    def test_any_failed_read_is_unknown_never_not_found(self):
        result = self.gateway(
            {"ok": False, "http_status": 503, "error": {"code": -1003}},
            {"ok": True, "data": []},
        ).lookup_order_by_client_id("BTCUSDT", "p0_exec_123")
        self.assertEqual(result["status"], LookupStatus.UNKNOWN.value)
        self.assertEqual(self.open_calls, [])

        result = self.gateway(
            {"ok": False, "error": {"code": -2013}}, {"ok": False, "http_status": 503, "error": "timeout"}
        ).lookup_order_by_client_id("BTCUSDT", "p0_exec_123")
        self.assertEqual(result["status"], LookupStatus.UNKNOWN.value)

    def test_terminal_success_with_wrong_id_is_unknown(self):
        result = self.gateway(
            {"ok": True, "data": {"clientOrderId": "other-id", "status": "FILLED"}},
            {"ok": True, "data": [{"clientOrderId": "p0_exec_123"}]},
        ).lookup_order_by_client_id("BTCUSDT", "p0_exec_123")
        self.assertEqual(result["status"], LookupStatus.UNKNOWN.value)

    def test_entry_submit_is_one_call_and_does_not_modify_prebuilt_request(self):
        gateway = CpcV4Gateway(self.client)
        request = ioc_request()
        before = copy.deepcopy(request)
        response = gateway.submit_entry(request)
        self.assertTrue(response["ok"])
        self.assertEqual(self.client.submit_calls, [before])
        self.assertEqual(request, before)

    def test_protection_uses_injected_transport_without_dynamic_policy(self):
        seen = []
        gateway = CpcV4Gateway(self.client, protection_submitter=lambda request: seen.append(request) or {"ok": True})
        request = {"symbol": "BTCUSDT", "type": "STOP_MARKET", "stopPrice": "90", "quantity": "1"}
        self.assertEqual(gateway.submit_protection(request), {"ok": True})
        self.assertEqual(seen, [request])
        self.assertEqual(self.client.protection_calls, [])

    def test_protection_translates_canonical_fields_for_binance_algo_transport(self):
        gateway = CpcV4Gateway(self.client)
        request = {"symbol": "BTCUSDT", "side": "SELL", "type": "STOP_MARKET",
                   "stopPrice": "90", "quantity": "1", "reduceOnly": True,
                   "workingType": "MARK_PRICE", "newClientOrderId": "cpcsl_123"}
        before = copy.deepcopy(request)
        self.assertTrue(gateway.submit_protection(request)["ok"])
        self.assertEqual(request, before)
        sent = self.client.protection_calls[0]
        self.assertEqual("90", sent["triggerPrice"])
        self.assertEqual("cpcsl_123", sent["clientAlgoId"])
        self.assertEqual("BOTH", sent["positionSide"])
        self.assertEqual("true", sent["reduceOnly"])
        self.assertNotIn("stopPrice", sent)
        self.assertNotIn("newClientOrderId", sent)


class ReconciliationTests(unittest.TestCase):
    def test_failed_submit_reconciles_by_exact_client_id(self):
        client = FakeClient()
        seen = []
        gateway = CpcV4Gateway(
            client,
            terminal_order_lookup=lambda symbol, client_id: seen.append((symbol, client_id)) or {
                "ok": False, "error": {"code": -2013}
            },
            open_orders_lookup=lambda symbol: {"ok": True, "data": []},
        )
        result = gateway.reconcile_ioc(ioc_request(), {"ok": False, "http_status": 500, "error": "timeout"})
        self.assertEqual(result["classification"], "ioc_client_id_not_found")
        self.assertEqual(seen, [("BTCUSDT", "p0_exec_123")])

    def test_unknown_lookup_keeps_reconciliation_required(self):
        gateway = CpcV4Gateway(
            FakeClient(),
            terminal_order_lookup=lambda symbol, client_id: {"ok": False, "http_status": 503, "error": "timeout"},
            open_orders_lookup=lambda symbol: {"ok": True, "data": []},
        )
        result = gateway.reconcile_ioc(ioc_request(), {"ok": False, "http_status": 500, "error": "timeout"})
        self.assertEqual(result["classification"], "ioc_reconciliation_unknown")
        self.assertTrue(result["reconciliation_required"])
        self.assertTrue(result["protection_required"])


class RuntimeEvidenceTests(unittest.TestCase):
    def test_invalid_demo_symbol_is_explicitly_classified(self):
        client = EvidenceClient()
        with self.assertRaisesRegex(
                DemoSymbolUnavailableError,
                "not_listed_in_demo_execution_universe"):
            CpcV4Gateway(client).capture_symbol_rules("GENIUSUSDT")

    def test_current_demo_evidence_and_final_guard(self):
        client = EvidenceClient()
        gateway = CpcV4Gateway(client)
        evidence = gateway.capture_candidate_evidence("btcusdt", observed_at_ms=10_000)
        self.assertEqual("0.1", evidence["rules"]["tick_size"])
        self.assertEqual("0.0004", evidence["commission"]["taker_rate"])
        self.assertIn(
            ("/fapi/v1/exchangeInfo", {}),
            client.signed_get_calls,
        )
        gateway.capture_candidate_evidence("BTCUSDT", observed_at_ms=10_001)
        self.assertEqual(
            1,
            sum(path == "/fapi/v1/exchangeInfo"
                for path, _ in client.signed_get_calls),
        )
        refreshed = gateway.capture_execution_commission("btcusdt", observed_at_ms=10_000)
        self.assertEqual("0.0004", refreshed["taker_rate"])
        self.assertEqual("BTCUSDT", refreshed["symbol"])
        guard = gateway.final_guard(intent_id="intent-1", observed_at_ms=10_001)
        self.assertEqual("ALLOWED", guard["status"])
        self.assertTrue(guard["reference"].startswith("cpc-final-guard:"))

    def test_symbol_rules_cache_is_bounded_by_monotonic_ttl(self):
        client = EvidenceClient()
        monotonic = [1_000]
        gateway = CpcV4Gateway(
            client, monotonic_ms=lambda: monotonic[0], rules_cache_ttl_ms=100)
        gateway.capture_symbol_rules("BTCUSDT")
        gateway.capture_symbol_rules("BTCUSDT")
        monotonic[0] = 1_101
        gateway.capture_symbol_rules("BTCUSDT")
        self.assertEqual(
            2,
            sum(path == "/fapi/v1/exchangeInfo"
                for path, _ in client.signed_get_calls),
        )

    def test_public_price_read_retries_only_after_failure(self):
        client = FlakyPublicEvidenceClient()
        gateway = CpcV4Gateway(
            client, public_read_retry_attempts=3,
            public_read_retry_delay_seconds=0)
        quote = gateway.capture_execution_quote("BTCUSDT", observed_at_ms=10_000)
        self.assertEqual("100", quote["public_price"])
        self.assertEqual(2, client.public_attempts)

    def test_static_candidate_evidence_does_not_read_public_quote(self):
        client = FlakyPublicEvidenceClient()
        gateway = CpcV4Gateway(client)
        evidence = gateway.capture_candidate_static_evidence(
            "BTCUSDT", observed_at_ms=10_000)
        self.assertEqual("0.0004", evidence["commission"]["taker_rate"])
        self.assertEqual("0.1", evidence["rules"]["tick_size"])
        self.assertEqual(0, client.public_attempts)

    def test_commission_cache_is_bounded_and_preserves_observation_time(self):
        client = EvidenceClient()
        monotonic = [1_000]
        clock = [10_000]
        gateway = CpcV4Gateway(
            client, monotonic_ms=lambda: monotonic[0],
            clock_ms=lambda: clock[0], commission_cache_ttl_ms=100)
        first = gateway.capture_execution_commission("BTCUSDT")
        clock[0] = 10_050
        second = gateway.capture_execution_commission("BTCUSDT")
        self.assertEqual(first, second)
        self.assertEqual(10_000, second["observed_at_ms"])
        monotonic[0] = 1_101
        clock[0] = 10_101
        third = gateway.capture_execution_commission("BTCUSDT")
        self.assertEqual(10_101, third["observed_at_ms"])
        self.assertEqual(
            2,
            sum(path == "/fapi/v1/commissionRate"
                for path, _ in client.signed_get_calls),
        )

    def test_symbol_settings_and_position_reads_are_verified(self):
        gateway = CpcV4Gateway(EvidenceClient())
        self.assertEqual("VERIFIED", gateway.prepare_symbol_settings(
            symbol="BTCUSDT", margin_type="ISOLATED", leverage=10)["status"])
        self.assertIsNone(gateway.open_position("BTCUSDT"))
        self.assertEqual("100", gateway.mark_price("BTCUSDT"))

    def test_flat_symbol_omitted_by_demo_uses_successful_write_ack(self):
        gateway = CpcV4Gateway(FlatOmittedEvidenceClient())
        result = gateway.prepare_symbol_settings(
            symbol="BTCUSDT", margin_type="ISOLATED", leverage=10)
        self.assertEqual("VERIFIED", result["status"])
        self.assertEqual(
            "successful_write_ack_pending_position_risk_convergence",
            result["verification_source"],
        )


if __name__ == "__main__":
    unittest.main()

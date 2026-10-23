import json
import tempfile
import threading
import unittest
from pathlib import Path

from execution_layer_v4.cpc_runtime_once import run_cpc_cycle
from research_lab.alpha_program_v1.cpc_v4_gateway import CpcV4Gateway
from research_lab.alpha_program_v1.tests.test_cpc_queue import inputs
from research_lab.alpha_program_v1.tests.test_cpc_v4_gateway import EvidenceClient


class ZeroSpreadEvidenceClient(EvidenceClient):
    def signed_get(self, path, params=None):
        if path.endswith("bookTicker"):
            return {"ok": True, "data": {"bidPrice": "100", "askPrice": "100"}}
        if path.endswith("/order"):
            return {"ok": False, "error": {"code": -2013, "msg": "not found"}}
        return super().signed_get(path, params)


class FilledEvidenceClient(ZeroSpreadEvidenceClient):
    def __init__(self, symbol):
        super().__init__(symbol)
        self.position = None
        self.algos = []

    def position_risk(self, symbol=None):
        row = {"symbol": self.symbol, "positionAmt": self.position or "0",
               "entryPrice": "100", "marginType": "isolated", "leverage": str(self.leverage)}
        return {"ok": True, "data": [row]}

    def open_algo_orders(self, symbol=None):
        return {"ok": True, "data": list(self.algos)}

    def submit_order(self, request):
        self.submit_calls.append(request)
        if request.get("reduceOnly") is True:
            self.position = None
        else:
            self.position = request["quantity"]
        return {"ok": True, "data": {"status": "FILLED",
                "origQty": request["quantity"], "executedQty": request["quantity"],
                "clientOrderId": request["newClientOrderId"]}}

    def submit_algo_order(self, request):
        row = dict(request)
        self.algos.append(row)
        return {"ok": True, "data": row}


class SlowFinalEvidenceGateway(CpcV4Gateway):
    def __init__(self, client, clock):
        super().__init__(client, clock_ms=lambda: clock["now"])
        self.clock = clock
        self.barrier = threading.Barrier(2)
        self.guard_ready = threading.Event()

    def final_guard(self, **kwargs):
        self.barrier.wait(timeout=2)
        self.clock["now"] += 3_000
        self.guard_ready.set()
        return super().final_guard(observed_at_ms=self.clock["now"], **kwargs)

    def capture_execution_quote(self, *args, **kwargs):
        self.barrier.wait(timeout=2)
        self.guard_ready.wait(timeout=2)
        return super().capture_execution_quote(
            *args, observed_at_ms=self.clock["now"], **kwargs)


class SkewedFinalEvidenceGateway(CpcV4Gateway):
    def __init__(self, client, clock):
        super().__init__(client, clock_ms=lambda: clock["now"])
        self.clock = clock
        self.quote_done = threading.Event()
        self.guard_calls = 0

    def capture_execution_quote(self, *args, **kwargs):
        result = super().capture_execution_quote(
            *args, observed_at_ms=self.clock["now"], **kwargs)
        self.quote_done.set()
        return result

    def final_guard(self, **kwargs):
        self.guard_calls += 1
        if self.guard_calls == 1:
            self.quote_done.wait(timeout=2)
            self.clock["now"] += 2_100
        return super().final_guard(observed_at_ms=self.clock["now"], **kwargs)


class CPCRuntimeOnceTests(unittest.TestCase):
    def fixture(self, root):
        seed = inputs(root / "unused.sqlite3")
        runtime = root / "research_lab" / "runtime"
        runtime.mkdir(parents=True)
        (runtime / "cpc_feature_snapshot.json").write_text(
            json.dumps(seed["feature_snapshot"]), encoding="utf-8")
        policy = seed["approved_policy"]
        policy.update(max_final_guard_age_ms=2_000)
        settings = {"environment": "binance_futures_demo", "order_submit_enabled": True}
        return settings, policy, seed["now_ms"]

    def test_zero_fill_is_journaled_reconciled_and_released(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, timestamp = self.fixture(root)
            gateway = CpcV4Gateway(ZeroSpreadEvidenceClient("S000USDT"), clock_ms=lambda: timestamp)
            result = run_cpc_cycle(root=root, settings=settings, policy=policy,
                                   gateway=gateway, now=lambda: timestamp)
            self.assertEqual("CANCELED", result["status"])
            self.assertTrue(Path(result["artifact"]).exists())
            events = (root / "research_lab/runtime/cpc_execution_events.jsonl").read_text()
            self.assertIn("SYMBOL_SETTINGS_VERIFIED", events)
            self.assertIn("CANCELED", events)

    def test_disabled_runtime_performs_no_exchange_reads(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, timestamp = self.fixture(root)
            policy["automatic_execution_enabled"] = False
            result = run_cpc_cycle(root=root, settings=settings, policy=policy,
                                   gateway=object(), now=lambda: timestamp)
            self.assertEqual("DISABLED", result["status"])

    def test_fill_installs_exact_stop_and_one_full_target(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, timestamp = self.fixture(root)
            client = FilledEvidenceClient("S000USDT")
            gateway = CpcV4Gateway(client, clock_ms=lambda: timestamp)
            result = run_cpc_cycle(root=root, settings=settings, policy=policy,
                                   gateway=gateway, now=lambda: timestamp)
            self.assertEqual("PROTECTED_OPEN", result["status"])
            self.assertEqual(2, len(client.algos))
            self.assertEqual({"STOP_MARKET", "TAKE_PROFIT_MARKET"},
                             {row["type"] for row in client.algos})
            self.assertEqual(1, len([row for row in client.algos
                                     if row["type"] == "TAKE_PROFIT_MARKET"]))
            self.assertTrue(all(row["reduceOnly"] == "true" for row in client.algos))
            replay = run_cpc_cycle(root=root, settings=settings, policy=policy,
                                   gateway=gateway, now=lambda: timestamp)
            self.assertEqual("NO_NEW_ENTRY", replay["status"])
            self.assertEqual(1, len(client.submit_calls))
            self.assertEqual(2, len(client.algos))

    def test_open_position_remains_protected_after_entry_ttl_expires(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, timestamp = self.fixture(root)
            client = FilledEvidenceClient("S000USDT")
            gateway = CpcV4Gateway(client, clock_ms=lambda: timestamp)
            first = run_cpc_cycle(root=root, settings=settings, policy=policy,
                                  gateway=gateway, now=lambda: timestamp)
            self.assertEqual("PROTECTED_OPEN", first["status"])

            expired = timestamp + int(policy["intent_ttl_seconds"] * 1000) + 1
            gateway._clock_ms = lambda: expired
            replay = run_cpc_cycle(root=root, settings=settings, policy=policy,
                                   gateway=gateway, now=lambda: expired)

            self.assertEqual("NO_NEW_ENTRY", replay["status"])
            self.assertEqual("RECOVERED_PROTECTED", replay["recovery"][0]["status"])
            self.assertIsNotNone(client.position)
            self.assertEqual(1, len(client.submit_calls))
            self.assertEqual(2, len(client.algos))

    def test_live_observed_170_second_pipeline_delay_remains_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, _ = self.fixture(root)
            policy["intent_ttl_seconds"] = 240
            snapshot = json.loads(
                (root / "research_lab/runtime/cpc_feature_snapshot.json").read_text(
                    encoding="utf-8"))
            timestamp = int(snapshot["decision_time"]) + 170_000
            client = FilledEvidenceClient("S000USDT")
            gateway = CpcV4Gateway(client, clock_ms=lambda: timestamp)

            result = run_cpc_cycle(root=root, settings=settings, policy=policy,
                                   gateway=gateway, now=lambda: timestamp)

            self.assertEqual("PROTECTED_OPEN", result["status"])
            self.assertEqual(1, len(client.submit_calls))
            self.assertEqual(2, len(client.algos))

    def test_fixed_closed_bar_ttl_rejects_exact_240_second_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, _ = self.fixture(root)
            policy["intent_ttl_seconds"] = 240
            snapshot = json.loads(
                (root / "research_lab/runtime/cpc_feature_snapshot.json").read_text(
                    encoding="utf-8"))
            timestamp = int(snapshot["decision_time"]) + 1 + 240_000
            client = ZeroSpreadEvidenceClient("S000USDT")
            gateway = CpcV4Gateway(client, clock_ms=lambda: timestamp)

            result = run_cpc_cycle(root=root, settings=settings, policy=policy,
                                   gateway=gateway, now=lambda: timestamp)

            self.assertEqual("STALE_CANDIDATE", result["status"])
            self.assertEqual([], client.submit_calls)

    def test_execution_quote_is_refreshed_after_slow_final_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, timestamp = self.fixture(root)
            policy["max_final_guard_age_ms"] = 5_000
            clock = {"now": timestamp}
            client = FilledEvidenceClient("S000USDT")
            gateway = SlowFinalEvidenceGateway(client, clock)

            result = run_cpc_cycle(root=root, settings=settings, policy=policy,
                                   gateway=gateway, now=lambda: clock["now"])

            self.assertEqual("PROTECTED_OPEN", result["status"])
            artifact = json.loads(Path(result["artifact"]).read_text(encoding="utf-8"))
            self.assertEqual(timestamp + 3_000,
                             artifact["execution_quote"]["observed_at_ms"])
            self.assertEqual(1, len(client.submit_calls))

    def test_skewed_final_reads_are_realigned_without_relaxing_age_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, timestamp = self.fixture(root)
            policy["max_final_guard_age_ms"] = 5_000
            clock = {"now": timestamp}
            client = FilledEvidenceClient("S000USDT")
            gateway = SkewedFinalEvidenceGateway(client, clock)

            result = run_cpc_cycle(root=root, settings=settings, policy=policy,
                                   gateway=gateway, now=lambda: clock["now"])

            self.assertEqual("PROTECTED_OPEN", result["status"])
            artifact = json.loads(Path(result["artifact"]).read_text(encoding="utf-8"))
            timing = artifact["final_evidence_timing"]
            self.assertEqual(2, timing["attempt"])
            self.assertEqual([1, 2], [row["attempt"] for row in timing["attempts"]])
            self.assertLessEqual(timing["quote_age_ms"], 2_000)
            self.assertLessEqual(timing["guard_age_ms"], 5_000)


if __name__ == "__main__":
    unittest.main()

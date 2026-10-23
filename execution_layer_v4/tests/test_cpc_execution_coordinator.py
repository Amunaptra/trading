import tempfile
import unittest
from pathlib import Path

from execution_layer_v4.cpc_execution_coordinator import (
    emergency_close_cpc_position_once, execute_cpc_entry_once, protect_cpc_position_once,
)
from execution_layer_v4.src.cpc_execution_plan import prepare_cpc_execution_plan
from execution_layer_v4.src.cpc_protection_plan import prepare_cpc_protection_plan
from execution_layer_v4.tests.test_cpc_execution_plan import inputs
from research_lab.alpha_program_v1.cpc_execution_journal import CPCExecutionJournal


class FakeGateway:
    def __init__(self, *, lookup=None, response=None, reconcile=None):
        self.lookup = lookup or {"status": "NOT_FOUND", "order": None}
        self.response = response or {"ok": True, "data": {"status": "EXPIRED", "origQty": "0.399", "executedQty": "0"}}
        self.reconciled = reconcile
        self.submit_calls = 0
        self.lookup_calls = 0
        self.protection = {}
        self.settings_calls = 0
        self.position = None

    def lookup_order_by_client_id(self, symbol, client_id):
        self.lookup_calls += 1
        return self.lookup

    def submit_entry(self, request):
        self.submit_calls += 1
        if request.get("reduceOnly") is True and request.get("type") == "MARKET":
            self.position = None
            return {"ok": True, "data": {"status": "FILLED"}}
        return self.response

    def prepare_symbol_settings(self, **kwargs):
        self.settings_calls += 1
        return {"status": "VERIFIED", **kwargs}

    def reconcile_ioc(self, request, response):
        return self.reconciled or {"classification": "ioc_reconciliation_unknown",
                                   "protection_required": True}

    def lookup_protection_by_client_id(self, symbol, client_id):
        return ({"status": "FOUND", "order": self.protection[client_id]}
                if client_id in self.protection else {"status": "NOT_FOUND", "order": None})

    def submit_protection(self, request):
        self.protection[request["newClientOrderId"]] = dict(request)
        return {"ok": True, "data": {"clientAlgoId": request["newClientOrderId"]}}

    def open_position(self, symbol):
        return self.position


def ready():
    args = inputs()
    result = prepare_cpc_execution_plan(**args)
    return args["intent"], result["plan"], args["now_ms"]


class CPCExecutionCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.journal = CPCExecutionJournal(Path(self.temp.name) / "events.jsonl")

    def tearDown(self):
        self.temp.cleanup()

    def test_durable_prepare_and_lookup_precede_single_submit(self):
        intent, plan, now = ready(); gateway = FakeGateway()
        result = execute_cpc_entry_once(intent=intent, plan=plan, journal=self.journal,
                                        gateway=gateway, now_ms=now)
        self.assertEqual((result["status"], gateway.submit_calls), ("CANCELED", 1))
        states = [row["state"] for row in self.journal.read_events()]
        self.assertEqual(states, ["INTENT_PREPARED", "LOOKUP_STARTED",
                                  "SYMBOL_SETTINGS_STARTED", "SYMBOL_SETTINGS_VERIFIED",
                                  "ACKNOWLEDGED", "CANCELED"])
        self.assertEqual(gateway.settings_calls, 1)

    def test_found_fill_reconciles_without_submit_and_requires_protection(self):
        intent, plan, now = ready()
        request = plan["entry_request"]
        gateway = FakeGateway(lookup={"status": "FOUND", "order": {
            "clientOrderId": request["newClientOrderId"], "status": "FILLED",
            "origQty": request["quantity"], "executedQty": request["quantity"],
        }})
        result = execute_cpc_entry_once(intent=intent, plan=plan, journal=self.journal,
                                        gateway=gateway, now_ms=now)
        self.assertEqual((result["status"], gateway.submit_calls), ("FILLED", 0))
        self.assertTrue(result["protection_required"])

    def test_unknown_lookup_never_submits(self):
        intent, plan, now = ready(); gateway = FakeGateway(lookup={"status": "UNKNOWN"})
        result = execute_cpc_entry_once(intent=intent, plan=plan, journal=self.journal,
                                        gateway=gateway, now_ms=now)
        self.assertEqual((result["status"], gateway.submit_calls), ("OUTCOME_UNKNOWN", 0))

    def test_second_invocation_after_ack_does_not_resubmit_when_lookup_surprises(self):
        intent, plan, now = ready(); gateway = FakeGateway(response={
            "ok": True, "data": {"status": "FILLED", "origQty": "0.399", "executedQty": "0.399"}})
        first = execute_cpc_entry_once(intent=intent, plan=plan, journal=self.journal,
                                       gateway=gateway, now_ms=now)
        self.assertEqual(first["status"], "FILLED")
        second = execute_cpc_entry_once(intent=intent, plan=plan, journal=self.journal,
                                        gateway=gateway, now_ms=now)
        self.assertEqual(second["reason"], "not_found_after_exposure_state")
        self.assertEqual(gateway.submit_calls, 1)

    def test_failed_submit_is_reconciled_and_not_retried_same_call(self):
        intent, plan, now = ready(); gateway = FakeGateway(
            response={"ok": False, "error": "timeout"},
            reconcile={"classification": "ioc_reconciliation_unknown", "protection_required": True})
        result = execute_cpc_entry_once(intent=intent, plan=plan, journal=self.journal,
                                        gateway=gateway, now_ms=now)
        self.assertEqual((result["status"], gateway.submit_calls), ("OUTCOME_UNKNOWN", 1))

    def test_durable_stream_reconciles_after_ttl_but_never_submits(self):
        intent, plan, now = ready()
        gateway = FakeGateway()
        identity = {
            "intent_id": plan["intent_id"], "plan_hash": plan["plan_hash"],
            "symbol": plan["symbol"],
            "client_order_id": plan["entry_request"]["newClientOrderId"],
            "entry_request_hash": __import__(
                "execution_layer_v4.cpc_execution_coordinator", fromlist=["_hash"]
            )._hash(plan["entry_request"]),
            "prepared_at_ms": plan["prepared_at_ms"],
        }
        with self.journal.writer():
            self.journal.append(execution_id=plan["execution_id"],
                                state="INTENT_PREPARED", payload=identity)
        result = execute_cpc_entry_once(
            intent=intent, plan=plan, journal=self.journal, gateway=gateway,
            now_ms=plan["valid_until_ms"] + 1)
        self.assertEqual("EXPIRED", result["status"])
        self.assertEqual(0, gateway.submit_calls)

    def test_ttl_expiring_during_symbol_settings_never_submits(self):
        intent, plan, now = ready()
        gateway = FakeGateway()
        times = iter((now, plan["valid_until_ms"]))
        result = execute_cpc_entry_once(
            intent=intent, plan=plan, journal=self.journal, gateway=gateway,
            now_ms=now, clock=lambda: next(times))
        self.assertEqual("EXPIRED", result["status"])
        self.assertEqual("intent_expired_after_symbol_settings", result["reason"])
        self.assertEqual(0, gateway.submit_calls)
        self.assertEqual("EXPIRED", list(self.journal.read_events())[-1]["state"])

    def test_fill_then_stop_and_single_target_are_durable_and_idempotent(self):
        intent, plan, now = ready(); gateway = FakeGateway(lookup={"status": "FOUND", "order": {
            "clientOrderId": plan["entry_request"]["newClientOrderId"], "status": "FILLED",
            "origQty": plan["entry_request"]["quantity"], "executedQty": plan["entry_request"]["quantity"]}})
        entry = execute_cpc_entry_once(intent=intent, plan=plan, journal=self.journal,
                                       gateway=gateway, now_ms=now)
        self.assertEqual(entry["status"], "FILLED")
        args = inputs()
        protection = prepare_cpc_protection_plan(
            execution_plan=plan,
            position={"symbol": plan["symbol"], "positionAmt": "0.399", "entryPrice": "100.02"},
            rules=args["rules"], mark_price="100.02", now_ms=now)["plan"]
        first = protect_cpc_position_once(execution_plan=plan, protection_plan=protection,
                                          journal=self.journal, gateway=gateway, now_ms=now)
        second = protect_cpc_position_once(execution_plan=plan, protection_plan=protection,
                                           journal=self.journal, gateway=gateway, now_ms=now)
        self.assertEqual((first["status"], first["submitted_count"]), ("PROTECTED_OPEN", 2))
        self.assertEqual((second["status"], second["submitted_count"]), ("PROTECTED_OPEN", 0))
        self.assertEqual(len(gateway.protection), 2)

    def test_protection_failure_can_close_only_owned_position(self):
        intent, plan, now = ready()
        gateway = FakeGateway(response={
            "ok": True, "data": {"status": "FILLED", "origQty": "0.399", "executedQty": "0.399"}})
        execute_cpc_entry_once(intent=intent, plan=plan, journal=self.journal,
                               gateway=gateway, now_ms=now)
        position = {"symbol": plan["symbol"], "positionAmt": "0.399", "entryPrice": "100"}
        gateway.position = position
        result = emergency_close_cpc_position_once(
            execution_plan=plan, position=position, journal=self.journal,
            gateway=gateway, now_ms=now)
        self.assertEqual("CLOSED", result["status"])
        self.assertTrue(result["response"]["ok"])
        self.assertEqual("CLOSED", self.journal.replay()[plan["execution_id"]]["state"])


if __name__ == "__main__":
    unittest.main()

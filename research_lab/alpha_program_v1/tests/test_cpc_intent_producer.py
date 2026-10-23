import tempfile
import unittest
from pathlib import Path
from research_lab.alpha_program_v1.cpc_acceptance import ReservationLedger
from research_lab.alpha_program_v1.cpc_intent_producer import (
    prepare_cpc_portfolio_trade_intent, prepare_cpc_trade_intent_from_snapshot,
)
from research_lab.alpha_program_v1.cpc_portfolio_decision import decide_candidate_pool
from research_lab.alpha_program_v1.cpc_portfolio_plan import build_allocation_plan
from research_lab.alpha_program_v1.tests.test_cpc_demo_decision import TIME, eligible, fixture
from research_lab.alpha_program_v1.tests.test_cpc_queue import inputs


class CPCIntentProducerTests(unittest.TestCase):
    @staticmethod
    def args(path):
        value = inputs(path)
        value.pop("last_selected")
        return value

    def test_new_boundary_builds_immutable_intent_and_leaves_selection_to_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            args = self.args(Path(directory) / "ledger.sqlite3")
            result = prepare_cpc_trade_intent_from_snapshot(**args)
            self.assertEqual("TRADE_INTENT_READY", result["status"])
            intent = result["intent"]
            self.assertEqual("CPCTradeIntentV2", intent["schema_version"])
            self.assertNotIn("quantity", str(intent))
            ledger = ReservationLedger(Path(directory) / "ledger.sqlite3")
            self.assertEqual({}, ledger.last_selected())

    def test_disabled_path_has_no_reservation_side_effect(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.sqlite3"
            args = self.args(path)
            args["enabled"] = False
            result = prepare_cpc_trade_intent_from_snapshot(**args)
            self.assertEqual("authorization", result["failed_step"])
            self.assertEqual({}, ReservationLedger(path).last_selected())

    def test_cost_rejection_does_not_accept_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.sqlite3"
            args = self.args(path)
            args["approved_policy"]["max_cost_r"] = "0.00001"
            result = prepare_cpc_trade_intent_from_snapshot(**args)
            self.assertEqual("cost_acceptance", result["failed_step"])
            self.assertEqual({}, ReservationLedger(path).last_selected())

    def test_v2_two_allocated_candidates_create_independent_intents(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.sqlite3"
            base = self.args(path)
            snapshot = fixture()
            snapshot.update(decision_time=TIME, runtime_authority="NONE")
            for index, strength in enumerate((0.9, 0.8)):
                eligible(snapshot["rows"][index], strength)["close"] = 100.0
            pool = decide_candidate_pool(snapshot, decision_time=TIME, last_selected={})
            policy = {**base["approved_policy"],
                      "schema_version": "CPCPortfolioRiskApprovalCardV2",
                      "approval_status": "APPROVED", "target_risk_usdt": "1.5",
                      "total_risk_usdt": "9", "max_positions": 8,
                      "max_direction_risk_usdt": "6",
                      "max_correlation_cluster_positions": 2,
                      "max_correlation_cluster_risk_usdt": "3",
                      "correlation_threshold_abs": 0.8}
            correlations = {
                "schema_version": "CPCPortfolioCorrelationEvidenceV1",
                "snapshot_id": snapshot["snapshot_id"], "decision_time": TIME,
                "evidence_id": "corr", "pairs": {
                    "|".join(sorted((pool["candidates"][0]["symbol"],
                                     pool["candidates"][1]["symbol"]))): 0.2}}
            plan = build_allocation_plan(
                pool=pool, correlations=correlations,
                active_positions=[], policy=policy)
            self.assertEqual("ALLOCATION_READY", plan["status"])
            ledger = ReservationLedger(path)
            results = []
            for candidate in pool["candidates"]:
                symbol = candidate["symbol"]
                quote = {**base["quote"], "symbol": symbol}
                commission = {**base["commission"], "symbol": symbol}
                rules = {**base["symbol_rules"], "symbol": symbol}
                results.append(prepare_cpc_portfolio_trade_intent(
                    feature_snapshot=snapshot, candidate=candidate,
                    allocation_plan=plan, quote=quote, commission=commission,
                    symbol_rules=rules, approved_policy=policy,
                    reservation_ledger=ledger, now_ms=TIME + 1_000, enabled=True))
            self.assertEqual(["TRADE_INTENT_READY", "TRADE_INTENT_READY"],
                             [result["status"] for result in results])
            self.assertEqual(2, len(ledger.active_reservations()))

    def test_v2_rejects_candidate_not_in_allocation(self):
        with tempfile.TemporaryDirectory() as directory:
            base = self.args(Path(directory) / "ledger.sqlite3")
            policy = {**base["approved_policy"],
                      "schema_version": "CPCPortfolioRiskApprovalCardV2",
                      "approval_status": "APPROVED"}
            result = prepare_cpc_portfolio_trade_intent(
                feature_snapshot=base["feature_snapshot"], candidate={"candidate_id": "x"},
                allocation_plan={"schema_version": "CPCPortfolioAllocationPlanV1",
                                 "status": "ALLOCATION_READY",
                                 "snapshot_id": base["feature_snapshot"]["snapshot_id"],
                                 "allocation": {"accepted": []}},
                quote=base["quote"], commission=base["commission"],
                symbol_rules=base["symbol_rules"], approved_policy=policy,
                reservation_ledger=base["reservation_ledger"],
                now_ms=base["now_ms"], enabled=True)
            self.assertEqual("allocation", result["failed_step"])


if __name__ == "__main__":
    unittest.main()

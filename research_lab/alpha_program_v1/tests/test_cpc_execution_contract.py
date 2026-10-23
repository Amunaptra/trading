import copy
import hashlib
import json
import unittest

from research_lab.alpha_program_v1.cpc_execution_contract import (
    NEEDS_APPROVAL, PURPOSE, prepare_execution_contract,
)


TIME = 1_800_000_000_000
SNAPSHOT_ID = "snapshot-contract-fixture"
SYMBOL = "BTCUSDT"


def candidate():
    candidate_id = hashlib.sha256(json.dumps(
        ["cpc_demo_decision_v1", SNAPSHOT_ID, TIME, SYMBOL], separators=(",", ":")
    ).encode()).hexdigest()
    return {"candidate_id": candidate_id, "snapshot_id": SNAPSHOT_ID,
            "decision_time": TIME, "as_of_ms": TIME + 1000,
            "symbol": SYMBOL, "side": "long"}


def snapshot():
    return {"snapshot_id": SNAPSHOT_ID, "decision_time": TIME, "as_of_ms": TIME + 1000,
            "rows": [{"symbol": SYMBOL, "atr14": "8",
                      "source_refs": {"closed_1h": {"ref": "snapshot-bars-hash",
                                                     "quality": "VALID"}}}]}


def source_bar():
    return {"symbol": SYMBOL, "close_time": TIME, "received_at_ms": TIME + 500,
            "market_environment": "binance_usdm_public", "source_ref": "raw-bar-hash",
            "snapshot_source_ref": "snapshot-bars-hash", "public_reference_price": "100"}


def card():
    return {"schema_version": "CPCRiskApprovalCardV1", "approval_status": "APPROVED",
            "approval_ref": "operator-decision-1", "approved_by": "operator",
            "approved_at": "2026-09-09T00:00:00Z", "target_risk_usdt": "5",
            "total_risk_usdt": "25", "max_positions": 5, "max_notional_usdt": "40",
            "leverage": 2, "margin_type": "ISOLATED", "intent_ttl_seconds": 30,
            "signal_validity_seconds": 3600, "entry_attempt_ttl_seconds": 30,
            "max_abs_basis_bp": "12", "max_basis_r_fraction": "0.2",
            "max_cost_r": "0.15", "max_demo_spread_bp": "20",
            "cost_policy_id": "approved-cost-policy-v1"}


class CPCExecutionContractTests(unittest.TestCase):
    def test_missing_or_unapproved_card_never_produces_plan(self):
        for approval in (None, {}, {**card(), "approval_status": "PENDING"}):
            with self.subTest(approval=approval):
                result = prepare_execution_contract(candidate(), snapshot(), source_bar(), approval)
                self.assertEqual(result["status"], NEEDS_APPROVAL)
                self.assertFalse(result["executable"])
                self.assertIsNone(result["plan"])

    def test_explicit_card_builds_unbound_draft_and_caps_quantity_by_notional(self):
        result = prepare_execution_contract(candidate(), snapshot(), source_bar(), card())
        self.assertEqual(result["status"], "DRAFT_READY")
        self.assertEqual(result["purpose"], PURPOSE)
        self.assertFalse(result["executable"])
        plan = result["plan"]
        self.assertEqual(plan["quantity"], "0.4")
        self.assertEqual(plan["proposed_notional_usdt"], "40")
        self.assertEqual(plan["proposed_stop_risk_usdt"], "4")
        self.assertEqual(plan["stop"], "90")
        self.assertEqual(plan["target"], "120")
        self.assertNotEqual(plan.get("purpose"), "strategy_v4_plan_v1")

    def test_risk_quantity_is_used_when_below_notional_cap(self):
        approval = {**card(), "max_notional_usdt": "1000"}
        result = prepare_execution_contract(candidate(), snapshot(), source_bar(), approval)
        self.assertEqual(result["plan"]["quantity"], "0.5")
        self.assertEqual(result["plan"]["proposed_stop_risk_usdt"], "5")

    def test_ids_and_inputs_are_immutable_and_asof_is_identity(self):
        args = [candidate(), snapshot(), source_bar(), card()]
        before = copy.deepcopy(args)
        first = prepare_execution_contract(*args)
        second = prepare_execution_contract(*args)
        self.assertEqual(first, second)
        self.assertEqual(args, before)
        changed_candidate, changed_snapshot = candidate(), snapshot()
        changed_candidate["as_of_ms"] += 1
        changed_snapshot["as_of_ms"] += 1
        changed = prepare_execution_contract(changed_candidate, changed_snapshot, source_bar(), card())
        self.assertNotEqual(first["plan"]["draft_id"], changed["plan"]["draft_id"])

    def test_candidate_and_source_lineage_fail_closed(self):
        cases = []
        bad_candidate = candidate(); bad_candidate["candidate_id"] = "wrong"; cases.append((bad_candidate, snapshot(), source_bar()))
        bad_candidate = candidate(); bad_candidate["snapshot_id"] = "wrong"; cases.append((bad_candidate, snapshot(), source_bar()))
        bad_bar = source_bar(); bad_bar["snapshot_source_ref"] = "wrong"; cases.append((candidate(), snapshot(), bad_bar))
        bad_bar = source_bar(); bad_bar["received_at_ms"] = TIME + 1001; cases.append((candidate(), snapshot(), bad_bar))
        for cand, snap, bar in cases:
            with self.subTest(cand=cand, bar=bar):
                result = prepare_execution_contract(cand, snap, bar, card())
                self.assertEqual(result["status"], "INVALID_INPUT")
                self.assertIsNone(result["plan"])

    def test_v2_candidate_identity_is_explicit_and_v1_stays_default(self):
        v2 = candidate()
        v2["decision_version"] = "CPCDemoPortfolioDecisionV2"
        v2["candidate_id"] = hashlib.sha256(json.dumps(
            [v2["decision_version"], SNAPSHOT_ID, TIME, SYMBOL], separators=(",", ":")
        ).encode()).hexdigest()
        approval = {**card(), "schema_version": "CPCPortfolioRiskApprovalCardV2"}
        result = prepare_execution_contract(v2, snapshot(), source_bar(), approval)
        self.assertEqual("DRAFT_READY", result["status"])
        self.assertEqual(v2["decision_version"], result["plan"]["decision_version"])
        invalid = {**v2, "decision_version": "unknown"}
        self.assertEqual("INVALID_INPUT", prepare_execution_contract(
            invalid, snapshot(), source_bar(), approval)["status"])

    def test_v2_hard_position_ceiling_may_exceed_aggregate_full_risk_slots(self):
        v2 = candidate()
        v2["decision_version"] = "CPCDemoPortfolioDecisionV2"
        v2["candidate_id"] = hashlib.sha256(json.dumps(
            [v2["decision_version"], SNAPSHOT_ID, TIME, SYMBOL], separators=(",", ":")
        ).encode()).hexdigest()
        approval = {**card(), "schema_version": "CPCPortfolioRiskApprovalCardV2",
                    "target_risk_usdt": "1.5", "total_risk_usdt": "9",
                    "max_positions": 8}
        self.assertEqual("DRAFT_READY", prepare_execution_contract(
            v2, snapshot(), source_bar(), approval)["status"])

    def test_card_has_no_numeric_defaults_and_enforces_safety_invariants(self):
        required = card(); del required["intent_ttl_seconds"]
        self.assertEqual(prepare_execution_contract(candidate(), snapshot(), source_bar(), required)["status"], NEEDS_APPROVAL)
        for update in ({"target_risk_usdt": 0}, {"margin_type": "CROSS"},
                       {"target_risk_usdt": "6", "total_risk_usdt": "5"},
                       {"target_risk_usdt": "5", "total_risk_usdt": "20", "max_positions": 5}):
            result = prepare_execution_contract(candidate(), snapshot(), source_bar(), {**card(), **update})
            self.assertEqual(result["status"], NEEDS_APPROVAL)
            self.assertIsNone(result["plan"])

    def test_v2_requires_explicit_signal_and_attempt_clocks(self):
        approval = {**card(), "schema_version": "CPCPortfolioRiskApprovalCardV2"}
        for field in ("signal_validity_seconds", "entry_attempt_ttl_seconds"):
            missing = dict(approval)
            del missing[field]
            result = prepare_execution_contract(candidate(), snapshot(), source_bar(), missing)
            self.assertEqual(NEEDS_APPROVAL, result["status"])
            self.assertIn(field, result["missing_or_invalid"])
        invalid = {**approval, "signal_validity_seconds": 30,
                   "entry_attempt_ttl_seconds": 60}
        result = prepare_execution_contract(candidate(), snapshot(), source_bar(), invalid)
        self.assertEqual(NEEDS_APPROVAL, result["status"])
        self.assertIn("entry_attempt_ttl_exceeds_signal_validity",
                      result["missing_or_invalid"])


if __name__ == "__main__":
    unittest.main()

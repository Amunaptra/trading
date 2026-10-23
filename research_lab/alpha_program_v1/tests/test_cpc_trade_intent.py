import copy
import unittest

from research_lab.alpha_program_v1.cpc_execution_contract import _hash
from research_lab.alpha_program_v1.cpc_trade_intent import (
    FORBIDDEN_EXECUTION_FIELDS,
    build_cpc_trade_intent,
    validate_cpc_trade_intent,
)
from research_lab.alpha_program_v1.tests.test_cpc_v4_adapter import (
    TIME, evidence_for, geometry_result,
)


def built():
    draft, geometry = geometry_result()
    evidence = evidence_for(draft, geometry)
    evidence["cost_acceptance"]["reference"] = "cpc-cost:" + "a" * 64
    evidence["cost_acceptance"]["estimate"] = {
        "adverse_slippage_band_bp_each_way": "3",
    }
    evidence["portfolio_reservation"]["reference"] = "cpc-reservation:" + "b" * 64
    evidence["geometry_hash"] = _hash(geometry["geometry"])
    return draft, geometry, evidence, build_cpc_trade_intent(
        draft=draft, geometry_result=geometry, evidence=evidence, now_ms=TIME + 1000,
    )


class CPCTradeIntentTests(unittest.TestCase):
    def test_ready_intent_contains_alpha_ownership_only(self):
        _, _, _, result = built()
        self.assertEqual(result["status"], "TRADE_INTENT_READY")
        intent = result["intent"]
        self.assertEqual(validate_cpc_trade_intent(intent, now_ms=TIME + 1000), [])
        serialized = str(intent)
        for field in FORBIDDEN_EXECUTION_FIELDS:
            self.assertNotIn(f"'{field}'", serialized)
        self.assertEqual(intent["alpha_plan"]["exit_objective"], {
            "stop_atr_multiple": "1.25", "target_r": "2", "horizon_hours": 24,
        })

    def test_content_change_breaks_identity(self):
        _, _, _, result = built()
        intent = copy.deepcopy(result["intent"])
        intent["alpha_plan"]["why"] = "mutated"
        self.assertIn("intent_hash_mismatch", validate_cpc_trade_intent(intent))

    def test_execution_field_is_rejected_at_any_depth(self):
        _, _, _, result = built()
        intent = copy.deepcopy(result["intent"])
        intent["alpha_plan"]["quantity"] = "1"
        reasons = validate_cpc_trade_intent(intent)
        self.assertTrue(any("quantity" in reason for reason in reasons))

    def test_acceptance_must_bind_exact_geometry(self):
        draft, geometry, evidence, _ = built()
        evidence["geometry_hash"] = "wrong"
        result = build_cpc_trade_intent(
            draft=draft, geometry_result=geometry, evidence=evidence, now_ms=TIME + 1000,
        )
        self.assertEqual((result["status"], result["reason"]),
                         ("REJECTED", "acceptance_identity_mismatch"))

    def test_expired_and_nonaccepted_evidence_fail_closed(self):
        draft, geometry, evidence, _ = built()
        evidence["cost_acceptance"]["status"] = "REJECTED"
        self.assertEqual(build_cpc_trade_intent(
            draft=draft, geometry_result=geometry, evidence=evidence, now_ms=TIME + 1000,
        )["reason"], "cost_not_accepted")
        evidence["cost_acceptance"]["status"] = "ACCEPTED"
        self.assertEqual(build_cpc_trade_intent(
            draft=draft, geometry_result=geometry, evidence=evidence,
            now_ms=geometry["geometry"]["expires_at_ms"],
        )["reason"], "intent_expired")

    def test_entry_zone_and_invalidation_use_demo_rebased_geometry(self):
        from research_lab.alpha_program_v1.cpc_demo_geometry import prepare_demo_geometry
        from research_lab.alpha_program_v1.cpc_execution_contract import prepare_execution_contract
        from research_lab.alpha_program_v1.tests.test_cpc_execution_contract import (
            candidate, snapshot, source_bar, card,
        )
        from research_lab.alpha_program_v1.tests.test_cpc_v4_adapter import quote, rules, evidence_for

        approval = {**card(), "schema_version": "CPCPortfolioRiskApprovalCardV2"}
        draft = prepare_execution_contract(candidate(), snapshot(), source_bar(), approval)
        demo_quote = {**quote(), "public_price": "100", "best_bid": "100.09", "best_ask": "100.1"}
        geometry = prepare_demo_geometry(
            draft, quote=demo_quote, rules=rules(), now_ms=TIME + 1_000,
            max_quote_age_ms=1_000,
        )
        evidence = evidence_for(draft, geometry)
        evidence["cost_acceptance"].update(
            reference="cpc-cost:" + "a" * 64,
            estimate={"adverse_slippage_band_bp_each_way": "3"},
        )
        evidence["portfolio_reservation"]["reference"] = "cpc-reservation:" + "b" * 64
        result = build_cpc_trade_intent(
            draft=draft, geometry_result=geometry, evidence=evidence, now_ms=TIME + 1_000)

        self.assertEqual("TRADE_INTENT_READY", result["status"])
        alpha = result["intent"]["alpha_plan"]
        self.assertEqual(geometry["geometry"]["entry_anchor"], alpha["entry_anchor"])
        self.assertEqual(geometry["geometry"]["stop"], alpha["invalidation_price"])
        self.assertNotEqual(draft["plan"]["entry_reference"], alpha["entry_anchor"])
        self.assertEqual("demo_rebased_anchor_cost_band_v2", alpha["entry_zone_model"])

    def test_late_discovery_gets_fresh_attempt_inside_one_hour_signal_window(self):
        from research_lab.alpha_program_v1.cpc_demo_geometry import prepare_demo_geometry
        from research_lab.alpha_program_v1.cpc_execution_contract import prepare_execution_contract
        from research_lab.alpha_program_v1.tests.test_cpc_execution_contract import (
            candidate, snapshot, source_bar, card,
        )
        from research_lab.alpha_program_v1.tests.test_cpc_v4_adapter import quote, rules, evidence_for

        approval = {**card(), "schema_version": "CPCPortfolioRiskApprovalCardV2",
                    "entry_attempt_ttl_seconds": 240}
        draft = prepare_execution_contract(candidate(), snapshot(), source_bar(), approval)
        late = TIME + 1_200_000
        late_quote = {**quote(), "public_observed_at_ms": late, "demo_observed_at_ms": late}
        geometry = prepare_demo_geometry(
            draft, quote=late_quote, rules=rules(), now_ms=late, max_quote_age_ms=1_000)
        evidence = evidence_for(draft, geometry, accepted_at_ms=late)
        evidence["cost_acceptance"].update(
            reference="cpc-cost:" + "a" * 64,
            estimate={"adverse_slippage_band_bp_each_way": "3"},
        )
        evidence["portfolio_reservation"]["reference"] = "cpc-reservation:" + "b" * 64
        result = build_cpc_trade_intent(
            draft=draft, geometry_result=geometry, evidence=evidence, now_ms=late)

        self.assertEqual("TRADE_INTENT_READY", result["status"])
        intent = result["intent"]
        self.assertEqual(late + 240_000, intent["valid_until_ms"])
        self.assertEqual(TIME + 1 + 3_600_000,
                         intent["provenance"]["signal_valid_until_ms"])


if __name__ == "__main__":
    unittest.main()

import copy
import unittest

from research_lab.alpha_program_v1.cpc_demo_geometry import prepare_demo_geometry
from research_lab.alpha_program_v1.cpc_execution_contract import _hash, prepare_execution_contract
from research_lab.alpha_program_v1.cpc_v4_adapter import (
    CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION,
    CPC_V4_ENGINE,
    EVIDENCE_SCHEMA_VERSION,
    adapt_cpc_geometry_to_v4_intent,
)
from research_lab.alpha_program_v1.tests.test_cpc_execution_contract import (
    candidate, snapshot, source_bar, card, TIME,
)


def quote():
    return dict(symbol="BTCUSDT", execution_environment="binance_futures_demo",
                public_environment="binance_usdm_public", public_price="100",
                best_bid="100", best_ask="100",
                public_observed_at_ms=TIME + 1000, demo_observed_at_ms=TIME + 1000)


def rules():
    return dict(symbol="BTCUSDT", tick_size="0.01", step_size="0.001",
                min_qty="0.001", max_qty="100", min_notional="1")


def geometry_result(side="long"):
    cand = candidate()
    cand["side"] = side
    draft = prepare_execution_contract(cand, snapshot(), source_bar(), card())
    result = prepare_demo_geometry(draft=draft, quote=quote(), rules=rules(),
                                    now_ms=TIME + 1000, max_quote_age_ms=1000)
    return draft, result


def evidence_for(draft, result, *, accepted_at_ms=TIME + 1000):
    geometry_hash = _hash(result["geometry"])
    return {
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "draft_id": draft["plan"]["draft_id"],
        "candidate_id": draft["plan"]["candidate_id"],
        "geometry_hash": geometry_hash,
        "cost_acceptance": {
            "status": "ACCEPTED", "reference": "cost-ledger-1", "accepted_at_ms": accepted_at_ms,
        },
        "portfolio_reservation": {
            "status": "ACCEPTED", "reference": "portfolio-ledger-1", "accepted_at_ms": accepted_at_ms,
        },
    }


def adapt(side="long", *, now_ms=None, evidence=None, draft=None, result=None):
    if draft is None or result is None:
        draft, result = geometry_result(side)
    if evidence is None:
        evidence = evidence_for(draft, result)
    return adapt_cpc_geometry_to_v4_intent(
        draft=draft, geometry_result=result, approval_card=card(),
        evidence=evidence, now_ms=now_ms if now_ms is not None else TIME + 1000,
    )


class LongShortConversionTests(unittest.TestCase):
    def test_rehashed_oversize_geometry_rejected(self):
        draft,result=geometry_result()
        result['geometry']['quantity']='99999'
        self.assertEqual(adapt(draft=draft,result=result)['status'],'REJECTED')

    def test_rehashed_extended_ttl_rejected(self):
        draft,result=geometry_result()
        result['geometry']['expires_at_ms']+=86400000
        self.assertEqual(adapt(draft=draft,result=result,now_ms=TIME+60000)['status'],'REJECTED')

    def test_acceptance_before_snapshot_rejected(self):
        draft,result=geometry_result()
        self.assertEqual(adapt(draft=draft,result=result,evidence=evidence_for(draft,result,accepted_at_ms=1))['status'],'REJECTED')

    def test_long_side_produces_ready_v4_shaped_intent(self):
        outcome = adapt("long")
        self.assertEqual(outcome["status"], "V4_INTENT_READY")
        self.assertFalse(outcome["executable"])
        intent = outcome["intent"]
        self.assertEqual(intent["symbol"], "BTCUSDT")
        self.assertEqual(intent["side"], "long")
        self.assertEqual(intent["engine"], CPC_V4_ENGINE)
        plan = intent["source_plan"]
        self.assertEqual(plan["schema_version"], CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION)
        self.assertEqual(plan["target_count"], 1)
        self.assertEqual(plan["stop"], "90")
        self.assertEqual(plan["target"], "120")
        self.assertEqual(plan["quantity"], "0.4")
        self.assertEqual(plan["leverage"], 2)
        self.assertEqual(plan["margin_type"], "ISOLATED")

    def test_short_side_produces_ready_v4_shaped_intent(self):
        outcome = adapt("short")
        self.assertEqual(outcome["status"], "V4_INTENT_READY")
        intent = outcome["intent"]
        self.assertEqual(intent["side"], "short")
        plan = intent["source_plan"]
        self.assertEqual(plan["side"], "short")
        self.assertEqual(plan["stop"], "110")
        self.assertEqual(plan["target"], "80")
        self.assertEqual(plan["leverage"], 2)
        self.assertEqual(plan["margin_type"], "ISOLATED")


class ApprovedRiskCardSizingPropagationTests(unittest.TestCase):
    def test_leverage_is_taken_from_approved_card_not_invented(self):
        draft, result = geometry_result("long")
        custom_card = {**card(), "leverage": 7}
        evidence = evidence_for(draft, result)
        # Draft/geometry were produced with leverage=2 baked into draft_id's
        # hash, so a differently-leveraged card must fail the plan/card
        # cross-check rather than silently overriding the bound draft.
        outcome = adapt_cpc_geometry_to_v4_intent(
            draft=draft, geometry_result=result, approval_card=custom_card,
            evidence=evidence, now_ms=TIME + 1000,
        )
        self.assertEqual(outcome["status"], "REJECTED")
        self.assertEqual(outcome["reasons"], ["risk_card_plan_mismatch"])

    def test_margin_type_mismatch_in_draft_risk_contract_rejects(self):
        draft, result = geometry_result("long")
        tampered_draft = copy.deepcopy(draft)
        tampered_draft["plan"]["risk_contract"]["margin_type"] = "CROSSED"
        evidence = evidence_for(tampered_draft, result)
        outcome = adapt_cpc_geometry_to_v4_intent(
            draft=tampered_draft, geometry_result=result, approval_card=card(),
            evidence=evidence, now_ms=TIME + 1000,
        )
        self.assertEqual(outcome["status"], "REJECTED")
        # draft_id no longer matches its own (now-tampered) content hash,
        # so this fails identity first; the margin_type cross-check is the
        # second line of defense proven by test_margin_type_cross_check_alone.
        self.assertEqual(outcome["reasons"], ["draft_hash_mismatch"])

    def test_margin_type_cross_check_alone_rejects_without_breaking_draft_hash(self):
        draft, result = geometry_result("long")
        tampered_draft = copy.deepcopy(draft)
        tampered_draft["plan"]["risk_contract"] = {
            **tampered_draft["plan"]["risk_contract"], "margin_type": "CROSSED",
        }
        # Re-stamp draft_id over the tampered risk_contract so only the
        # margin_type cross-check (not draft_hash_mismatch) can fire.
        plan_without_id = {k: v for k, v in tampered_draft["plan"].items() if k != "draft_id"}
        tampered_draft["plan"]["draft_id"] = _hash(plan_without_id)
        evidence = evidence_for(tampered_draft, result)
        outcome = adapt_cpc_geometry_to_v4_intent(
            draft=tampered_draft, geometry_result=result, approval_card=card(),
            evidence=evidence, now_ms=TIME + 1000,
        )
        self.assertEqual(outcome["status"], "REJECTED")
        self.assertEqual(outcome["reasons"], ["risk_card_plan_mismatch"])


class DeterministicIdentityTests(unittest.TestCase):
    def test_duplicate_call_produces_stable_identity(self):
        draft, result = geometry_result("long")
        evidence = evidence_for(draft, result)
        first = adapt("long", draft=draft, result=result, evidence=evidence)
        second = adapt("long", draft=draft, result=result, evidence=evidence)
        self.assertEqual(first["status"], "V4_INTENT_READY")
        self.assertEqual(first["intent"]["plan_hash"], second["intent"]["plan_hash"])
        self.assertEqual(first["intent"]["candidate_id"], second["intent"]["candidate_id"])
        self.assertEqual(first["intent"]["source_plan"], second["intent"]["source_plan"])

    def test_changed_geometry_payload_conflicts_with_prior_evidence(self):
        draft, result = geometry_result("long")
        evidence = evidence_for(draft, result)
        tampered_result = {**result, "geometry": {**result["geometry"], "target": "121"}}
        outcome = adapt_cpc_geometry_to_v4_intent(
            draft=draft, geometry_result=tampered_result, approval_card=card(),
            evidence=evidence, now_ms=TIME + 1000,
        )
        self.assertEqual(outcome["status"], "REJECTED")
        self.assertEqual(outcome["reasons"], ["evidence_geometry_hash_mismatch"])


class BadEvidenceTests(unittest.TestCase):
    def test_missing_cost_acceptance_rejects(self):
        draft, result = geometry_result("long")
        evidence = evidence_for(draft, result)
        del evidence["cost_acceptance"]
        outcome = adapt("long", draft=draft, result=result, evidence=evidence)
        self.assertEqual(outcome["status"], "REJECTED")
        self.assertEqual(outcome["reasons"], ["cost_acceptance_missing"])

    def test_not_accepted_status_rejects(self):
        draft, result = geometry_result("long")
        evidence = evidence_for(draft, result)
        evidence["portfolio_reservation"]["status"] = "PENDING"
        outcome = adapt("long", draft=draft, result=result, evidence=evidence)
        self.assertEqual(outcome["status"], "REJECTED")
        self.assertEqual(outcome["reasons"], ["portfolio_reservation_not_accepted"])

    def test_future_accepted_at_rejects(self):
        draft, result = geometry_result("long")
        evidence = evidence_for(draft, result, accepted_at_ms=TIME + 5000)
        outcome = adapt("long", draft=draft, result=result, evidence=evidence)
        self.assertEqual(outcome["status"], "REJECTED")
        self.assertEqual(outcome["reasons"], ["cost_acceptance_accepted_in_future"])

    def test_evidence_bound_to_wrong_draft_rejects(self):
        draft, result = geometry_result("long")
        other_draft, other_result = geometry_result("short")
        evidence = evidence_for(other_draft, other_result)
        outcome = adapt("long", draft=draft, result=result, evidence=evidence)
        self.assertEqual(outcome["status"], "REJECTED")
        self.assertEqual(outcome["reasons"], ["evidence_identity_mismatch"])

    def test_missing_reference_rejects(self):
        draft, result = geometry_result("long")
        evidence = evidence_for(draft, result)
        evidence["cost_acceptance"]["reference"] = ""
        outcome = adapt("long", draft=draft, result=result, evidence=evidence)
        self.assertEqual(outcome["status"], "REJECTED")
        self.assertEqual(outcome["reasons"], ["missing_text"])

    def test_never_fabricates_approval_when_card_missing(self):
        draft, result = geometry_result("long")
        evidence = evidence_for(draft, result)
        outcome = adapt_cpc_geometry_to_v4_intent(
            draft=draft, geometry_result=result, approval_card=None,
            evidence=evidence, now_ms=TIME + 1000,
        )
        self.assertEqual(outcome["status"], "REJECTED")
        self.assertTrue(outcome["reasons"][0].startswith("risk_card_invalid:"))


class StaleGeometryTests(unittest.TestCase):
    def test_expired_geometry_rejects(self):
        draft, result = geometry_result("long")
        evidence = evidence_for(draft, result)
        outcome = adapt("long", draft=draft, result=result, evidence=evidence,
                         now_ms=result["geometry"]["expires_at_ms"])
        self.assertEqual(outcome["status"], "REJECTED")
        self.assertEqual(outcome["reasons"], ["geometry_expired"])


if __name__ == "__main__":
    unittest.main()

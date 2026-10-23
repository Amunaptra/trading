import copy
import unittest

from execution_layer_v4.src.cpc_execution_plan import (
    deterministic_client_order_id, prepare_cpc_execution_plan,
)
from research_lab.alpha_program_v1.tests.test_cpc_trade_intent import built
from research_lab.alpha_program_v1.tests.test_cpc_v4_adapter import TIME


def inputs(side="long"):
    draft, geometry, evidence, result = built()
    if side == "short":
        # Reuse the source fixtures through their normal short geometry path.
        from research_lab.alpha_program_v1.tests.test_cpc_v4_adapter import geometry_result, evidence_for
        from research_lab.alpha_program_v1.cpc_execution_contract import _hash
        from research_lab.alpha_program_v1.cpc_trade_intent import build_cpc_trade_intent
        draft, geometry = geometry_result("short")
        evidence = evidence_for(draft, geometry)
        evidence["cost_acceptance"].update(reference="cpc-cost:" + "a" * 64,
                                             estimate={"adverse_slippage_band_bp_each_way": "3"})
        evidence["portfolio_reservation"]["reference"] = "cpc-reservation:" + "b" * 64
        evidence["geometry_hash"] = _hash(geometry["geometry"])
        result = build_cpc_trade_intent(draft=draft, geometry_result=geometry,
                                        evidence=evidence, now_ms=TIME + 1000)
    intent = result["intent"]
    symbol = intent["symbol"]
    quote = {"ok": True, "symbol": symbol, "best_bid": "99.99", "best_ask": "100.01",
             "observed_at_ms": TIME + 1000}
    rules = {"symbol": symbol, "tick_size": "0.01", "step_size": "0.001",
             "min_qty": "0.001", "max_qty": "100", "min_notional": "1"}
    policy = {"status": "APPROVED", "environment": "binance_futures_demo",
              "entry_execution_model": "bounded_marketable_ioc", "leverage": 10,
              "margin_type": "ISOLATED", "max_quote_age_ms": 2000,
              "max_final_guard_age_ms": 2000, "max_entry_adverse_band_bp": "3",
              "max_demo_spread_bp": "20"}
    guard = {"status": "ALLOWED", "environment": "binance_futures_demo",
             "intent_id": intent["intent_id"], "observed_at_ms": TIME + 1000,
             "reference": "final-guard:" + "c" * 64}
    return dict(intent=intent, quote=quote, rules=rules, execution_policy=policy,
                final_guard=guard, now_ms=TIME + 1000)


class CPCExecutionPlanTests(unittest.TestCase):
    def test_long_plan_owns_order_fields_and_is_deterministic(self):
        args = inputs()
        first = prepare_cpc_execution_plan(**args)
        second = prepare_cpc_execution_plan(**args)
        self.assertEqual(first, second)
        self.assertEqual(first["status"], "EXECUTION_PLAN_READY")
        plan = first["plan"]
        self.assertEqual(plan["entry_request"]["timeInForce"], "IOC")
        self.assertEqual(plan["margin_request"], {"margin_type": "ISOLATED", "leverage": 10})
        self.assertEqual(len(plan["entry_request"]["newClientOrderId"]), 35)
        self.assertLessEqual(float(plan["risk_evidence"]["planned_stop_risk_usdt"]),
                             float(plan["risk_evidence"]["max_loss_usdt"]))

    def test_short_plan_preserves_short_geometry(self):
        result = prepare_cpc_execution_plan(**inputs("short"))
        self.assertEqual(result["status"], "EXECUTION_PLAN_READY")
        self.assertEqual(result["plan"]["entry_request"]["side"], "SELL")
        self.assertGreater(float(result["plan"]["protection_spec"]["invalidation_price"]), 100)

    def test_quote_outside_alpha_entry_zone_is_not_chased(self):
        args = inputs("short")
        args["quote"].update(best_bid="102", best_ask="102.01")
        result = prepare_cpc_execution_plan(**args)
        self.assertEqual("REJECTED", result["status"])
        self.assertEqual("marketable_price_outside_desired_entry_zone", result["reason"])

    def test_final_quote_spread_is_capped_before_order_plan(self):
        args = inputs()
        args["quote"].update(best_bid="99.89", best_ask="100.11")
        result = prepare_cpc_execution_plan(**args)
        self.assertEqual("REJECTED", result["status"])
        self.assertEqual("demo_spread_exceeds_maximum", result["reason"])

    def test_stale_guard_wrong_environment_and_large_band_reject(self):
        args = inputs()
        args["final_guard"]["observed_at_ms"] -= 5000
        self.assertEqual(prepare_cpc_execution_plan(**args)["reason"], "final_guard_stale")
        args = inputs(); args["execution_policy"]["environment"] = "production"
        self.assertEqual(prepare_cpc_execution_plan(**args)["reason"], "demo_only")
        args = inputs(); args["execution_policy"]["max_entry_adverse_band_bp"] = "16"
        self.assertEqual(prepare_cpc_execution_plan(**args)["reason"],
                         "max_entry_adverse_band_bp_exceeds_demo_cap")

    def test_tampered_intent_and_identity_change_fail(self):
        args = inputs()
        args["intent"] = copy.deepcopy(args["intent"])
        args["intent"]["alpha_plan"]["max_notional_usdt"] = "999"
        self.assertTrue(prepare_cpc_execution_plan(**args)["reason"].startswith("trade_intent_invalid:"))
        intent_id = inputs()["intent"]["intent_id"]
        self.assertEqual(deterministic_client_order_id(intent_id, 1),
                         deterministic_client_order_id(intent_id, 1))


if __name__ == "__main__":
    unittest.main()

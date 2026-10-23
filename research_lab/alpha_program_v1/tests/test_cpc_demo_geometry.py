import copy
import unittest
from decimal import Decimal

from research_lab.alpha_program_v1.cpc_demo_geometry import prepare_demo_geometry
from research_lab.alpha_program_v1.cpc_execution_contract import prepare_execution_contract
from research_lab.alpha_program_v1.tests.test_cpc_execution_contract import (
    candidate, snapshot, source_bar, card, TIME,
)


class GeometryTests(unittest.TestCase):
    def args(self, side="long"):
        cand = candidate()
        cand["side"] = side
        return dict(draft=prepare_execution_contract(cand, snapshot(), source_bar(), card()),
                    quote=dict(symbol="BTCUSDT", execution_environment="binance_futures_demo",
                               public_environment="binance_usdm_public", public_price="100",
                               best_bid="100", best_ask="100",
                               public_observed_at_ms=TIME+1000, demo_observed_at_ms=TIME+1000),
                    rules=dict(symbol="BTCUSDT", tick_size="0.01", step_size="0.001",
                               min_qty="0.001", max_qty="100", min_notional="1"),
                    now_ms=TIME+1000, max_quote_age_ms=1000)

    def test_long_short_single_target_and_immutability(self):
        for side, stop, target in [("long", "90", "120"), ("short", "110", "80")]:
            args = self.args(side)
            before = copy.deepcopy(args)
            result = prepare_demo_geometry(**args)
            self.assertEqual(result["status"], "GEOMETRY_READY")
            self.assertFalse(result["executable"])
            g = result["geometry"]
            self.assertEqual((g["stop"],g["target"],g["target_count"]), (stop,target,1))
            self.assertEqual(g["target_quantity"],g["quantity"])
            self.assertEqual(args,before)

    def test_bad_draft_returns_rejection_not_exception(self):
        for value in (None, [], "draft", {}, {"status":"DRAFT_READY","executable":False,"plan":None}):
            args=self.args(); args["draft"]=value
            self.assertEqual(prepare_demo_geometry(**args)["status"],"REJECTED")

    def test_hash_detects_mutation(self):
        args=self.args(); args["draft"]["plan"]["risk_contract"]["target_risk_usdt"]="999"
        self.assertEqual(prepare_demo_geometry(**args)["reason"],"draft_hash_mismatch")

    def test_ttl_expiry_boundary(self):
        args=self.args(); args["now_ms"]=TIME+30001
        self.assertEqual(prepare_demo_geometry(**args)["reason"],"decision_not_current")
        args=self.args(); args["now_ms"]=TIME+30000
        args["quote"].update(public_observed_at_ms=TIME+30000,demo_observed_at_ms=TIME+30000)
        self.assertEqual(prepare_demo_geometry(**args)["status"],"GEOMETRY_READY")

    def test_quote_freshness_environment_and_basis(self):
        cases=[("public_observed_at_ms",TIME-1,"quote_not_current"),
               ("demo_observed_at_ms",TIME+1001,"quote_not_current"),
               ("execution_environment","mainnet","demo_only"),
               ("public_price","90","public_demo_basis_outside_contract"),
               ("best_bid","101","crossed_book")]
        for field,value,reason in cases:
            args=self.args(); args["quote"][field]=value
            self.assertEqual(prepare_demo_geometry(**args)["reason"],reason)

    def test_rounding_keeps_risk_caps_and_at_least_two_r(self):
        for side in ("long","short"):
            args=self.args(side); args["rules"]["tick_size"]="0.3"
            g=prepare_demo_geometry(**args)["geometry"]
            entry,stop,target,qty=map(Decimal,[g["entry_anchor"],g["stop"],g["target"],g["quantity"]])
            self.assertGreaterEqual(abs(target-entry),2*abs(entry-stop))
            self.assertLessEqual(qty*abs(entry-stop),Decimal(card()["target_risk_usdt"]))
            self.assertLessEqual(qty*entry,Decimal(card()["max_notional_usdt"]))

    def test_symbol_rules_minimum_and_nonfinite(self):
        for field,value in [("tick_size","NaN"),("step_size",0),("min_qty","10"),
                            ("max_qty","0.1"),("min_notional","1000")]:
            args=self.args(); args["rules"][field]=value
            self.assertEqual(prepare_demo_geometry(**args)["status"],"REJECTED")

    def test_approval_values_change_draft_identity(self):
        first=self.args()["draft"]
        changed=prepare_execution_contract(candidate(),snapshot(),source_bar(),{**card(),"intent_ttl_seconds":60})
        self.assertNotEqual(first["plan"]["draft_id"],changed["plan"]["draft_id"])


if __name__ == "__main__":
    unittest.main()

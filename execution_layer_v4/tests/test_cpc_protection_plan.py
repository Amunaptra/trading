import unittest

from execution_layer_v4.src.cpc_execution_plan import prepare_cpc_execution_plan
from execution_layer_v4.src.cpc_protection_plan import prepare_cpc_protection_plan
from execution_layer_v4.tests.test_cpc_execution_plan import inputs


class CPCProtectionPlanTests(unittest.TestCase):
    def test_actual_fill_builds_one_stop_and_one_full_target(self):
        args = inputs(); execution = prepare_cpc_execution_plan(**args)["plan"]
        result = prepare_cpc_protection_plan(
            execution_plan=execution,
            position={"symbol": execution["symbol"], "positionAmt": "0.399", "entryPrice": "100.02"},
            rules=args["rules"], mark_price="100.02", now_ms=args["now_ms"])
        self.assertEqual(result["status"], "PROTECTION_PLAN_READY")
        plan = result["plan"]
        self.assertEqual(plan["stop_request"]["quantity"], "0.399")
        self.assertEqual(plan["target_request"]["quantity"], "0.399")
        self.assertEqual(plan["stop_request"]["stopPrice"], "90.00")
        self.assertEqual(plan["target_request"]["stopPrice"], "120.06")
        self.assertTrue(plan["stop_request"]["reduceOnly"])

    def test_wrong_side_and_immediate_trigger_fail_closed(self):
        args = inputs(); execution = prepare_cpc_execution_plan(**args)["plan"]
        base = dict(execution_plan=execution,
                    position={"symbol": execution["symbol"], "positionAmt": "-0.399", "entryPrice": "100.02"},
                    rules=args["rules"], mark_price="100.02", now_ms=args["now_ms"])
        self.assertEqual(prepare_cpc_protection_plan(**base)["reason"], "position_side_mismatch")
        base["position"]["positionAmt"] = "0.399"; base["mark_price"] = "89"
        self.assertEqual(prepare_cpc_protection_plan(**base)["reason"],
                         "protection_would_immediately_trigger")


if __name__ == "__main__":
    unittest.main()

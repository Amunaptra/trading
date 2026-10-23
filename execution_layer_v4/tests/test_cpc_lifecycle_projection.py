from decimal import Decimal
import unittest

from execution_layer_v4.lifecycle_reconcile_once import (
    build_state,
    cpc_plan_from_artifact,
    find_cpc_owned_plan,
)


def _claim() -> dict:
    return {
        "candidate_id": "candidate-1",
        "symbol": "UNIUSDT",
        "side": "long",
        "protection_client_ids": ["cpcsl_hash", "cpctp_hash"],
    }


def _artifact() -> dict:
    return {
        "schema_version": "CPCPortfolioRuntimeArtifactV2",
        "candidate": {"candidate_id": "candidate-1", "symbol": "UNIUSDT"},
        "execution_plan": {
            "symbol": "UNIUSDT",
            "side": "long",
            "plan_hash": "hash",
            "entry_request": {"price": "6.767", "quantity": "6"},
            "margin_request": {"leverage": 10, "margin_type": "ISOLATED"},
        },
        "intent": {
            "strategy": {
                "strategy_id": "coordinated_participation_continuation_v1",
                "strategy_version": "cpc_demo_decision_v1",
            },
            "alpha_plan": {
                "exit_profile": "fixed_single_2r_24h_v1",
                "exit_objective": {"target_r": "2"},
            },
        },
        "protection_plan": {
            "stop_request": {"stopPrice": "6.521", "quantity": "6"},
            "target_request": {"stopPrice": "7.250", "quantity": "6"},
        },
    }


class CPCLifecycleProjectionTests(unittest.TestCase):
    def test_cpc_artifact_projects_single_target_plan_and_protected_lifecycle(self) -> None:
        plan = cpc_plan_from_artifact(_claim(), _artifact())
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertEqual("cpc_portfolio_v2", plan["engine"])
        self.assertEqual("1h", plan["timeframe"])
        self.assertEqual(1, plan["target_count"])
        self.assertEqual("single_full_quantity_2r", plan["target_model"])
        self.assertEqual("7.250", plan["tp1"])
        self.assertIsNone(plan["tp2"])
        self.assertEqual(10, plan["leverage"])
        self.assertEqual(plan, find_cpc_owned_plan(
            {"symbol": "UNIUSDT", "positionAmt": "6"}, [plan]
        ))

        state = build_state(
            {
                "symbol": "UNIUSDT", "positionAmt": "6", "entryPrice": "6.764",
                "markPrice": "6.84", "unRealizedProfit": "0.45",
                "leverage": "10", "marginType": "isolated", "notional": "41.04",
            },
            plan,
            [
                {
                    "symbol": "UNIUSDT", "side": "SELL", "orderType": "STOP_MARKET",
                    "clientAlgoId": "cpcsl_hash", "triggerPrice": "6.521",
                    "quantity": "6", "reduceOnly": True,
                },
                {
                    "symbol": "UNIUSDT", "side": "SELL",
                    "orderType": "TAKE_PROFIT_MARKET", "clientAlgoId": "cpctp_hash",
                    "triggerPrice": "7.250", "quantity": "6", "reduceOnly": True,
                },
            ],
            {"UNIUSDT": {"tick_size": Decimal("0.001")}},
            {},
        )
        self.assertEqual("PROTECTED_OPEN", state["state"])
        self.assertIn("plan_recovered_from_cpc_portfolio", state["state_reasons"])
        self.assertTrue(state["plan_snapshot"]["recovered_plan_source"].endswith("cpc_artifacts"))

    def test_cpc_projection_rejects_symbol_or_side_mismatch(self) -> None:
        plan = cpc_plan_from_artifact(_claim(), _artifact())
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertIsNone(find_cpc_owned_plan(
            {"symbol": "ETHUSDT", "positionAmt": "6"}, [plan]
        ))
        self.assertIsNone(find_cpc_owned_plan(
            {"symbol": "UNIUSDT", "positionAmt": "-6"}, [plan]
        ))


if __name__ == "__main__":
    unittest.main()

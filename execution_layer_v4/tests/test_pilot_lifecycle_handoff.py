from __future__ import annotations

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from execution_layer_v4.lifecycle_reconcile_once import load_pilot_lifecycle_plans
from execution_layer_v4.pilot_entry_policy import build_execution_plan_from_trade_intent
from execution_layer_v4.pilot_lifecycle_handoff import (
    V4_PILOT_EXIT_POLICY_VERSION,
    write_pilot_lifecycle_handoff,
)
from pilot_runtime_v0.models import TradeIntentV1
from pilot_runtime_v0.tests.test_contract_and_adapter import valid_intent_payload


def _intent_and_plan():
    payload = valid_intent_payload()
    payload["strategy"]["strategy_version"] = "trend-pullback-v0-draft-1"
    intent = TradeIntentV1.from_dict(payload)
    plan = build_execution_plan_from_trade_intent(
        intent,
        quantity_step=Decimal("0.001"),
        price_tick=Decimal("0.01"),
        risk_version="risk-v1",
        exit_version="v4-trailing-pinned-v1",
        release_version="test",
    )
    return intent, plan


class PilotLifecycleHandoffTests(unittest.TestCase):
    def test_handoff_is_idempotent_and_lifecycle_loadable(self) -> None:
        intent, plan = _intent_and_plan()
        with tempfile.TemporaryDirectory() as temp:
            runtime = Path(temp)
            first = write_pilot_lifecycle_handoff(
                runtime,
                intent,
                plan,
                Decimal("0.25"),
                {"avgPrice": str(plan.entry.limit_price)},
            )
            second = write_pilot_lifecycle_handoff(
                runtime,
                intent,
                plan,
                Decimal("0.25"),
                {"avgPrice": str(plan.entry.limit_price)},
            )
            self.assertEqual(first.status, "WRITTEN")
            self.assertEqual(second.status, "ALREADY_PRESENT")
            plans = load_pilot_lifecycle_plans(runtime)
            self.assertEqual(len(plans), 1)
            self.assertEqual(plans[0]["execution_identity"], plan.execution_id)
            self.assertEqual(plans[0]["exit_policy_id"], "profit_lock_trail_v1")
            self.assertEqual(plans[0]["exit_policy"]["policy_version"], V4_PILOT_EXIT_POLICY_VERSION)

    def test_handoff_rejects_unapproved_strategy_version(self) -> None:
        payload = valid_intent_payload()
        intent = TradeIntentV1.from_dict(payload)
        plan = build_execution_plan_from_trade_intent(
            intent,
            quantity_step=Decimal("0.001"),
            price_tick=Decimal("0.01"),
            risk_version="risk-v1",
            exit_version="v4-trailing-pinned-v1",
            release_version="test",
        )
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(Exception, "strategy_version_forbidden"):
                write_pilot_lifecycle_handoff(Path(temp), intent, plan, Decimal("1"), {})


if __name__ == "__main__":
    unittest.main()

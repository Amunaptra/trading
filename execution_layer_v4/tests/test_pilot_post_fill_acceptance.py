from __future__ import annotations

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from execution_layer_v4.lifecycle_reconcile_once import (
    lifecycle_state,
    load_pilot_lifecycle_plans,
)
from execution_layer_v4.pilot_post_fill import secure_filled_exposure
from execution_layer_v4.profit_lock_mirror_once import strategy_trail_exit_owner
from pilot_runtime_v0.execution_plan import ExecutionPlanV1
from pilot_runtime_v0.gateway import FakeExchangeGateway
from pilot_runtime_v0.journal import DurableJsonlJournal
from pilot_runtime_v0.models import TradeIntentV1
from pilot_runtime_v0.tests.test_contract_and_adapter import (
    valid_execution_plan_payload,
    valid_intent_payload,
)


def intent_plan() -> tuple[TradeIntentV1, ExecutionPlanV1]:
    payload = valid_intent_payload()
    payload["strategy"]["strategy_version"] = "trend-pullback-v0-draft-1"
    intent = TradeIntentV1.from_dict(payload)
    return intent, ExecutionPlanV1.from_dict(valid_execution_plan_payload(payload), intent)


def trail_settings() -> dict:
    return {
        "apply_stop_update_enabled": True,
        "profit_lock_mirror": {
            "apply_stop_update": True,
            "strategy_trail": {
                "enabled": True,
                "validated": True,
                "strategy_versions": ["trend-pullback-v0-draft-1"],
            },
        },
    }


class PilotPostFillAcceptanceTests(unittest.TestCase):
    def test_partial_fill_to_protection_handoff_lifecycle_and_trail_owner(self) -> None:
        intent, plan = intent_plan()
        gateway = FakeExchangeGateway()
        gateway.position_quantity = "0.004"
        with tempfile.TemporaryDirectory() as temp:
            runtime = Path(temp)
            released: list[str] = []
            outcome = secure_filled_exposure(
                gateway=gateway,
                journal=DurableJsonlJournal(runtime / "execution.jsonl"),
                release_version="test",
                v4_runtime=runtime,
                intent=intent,
                plan=plan,
                filled_quantity=Decimal("0.004"),
                exchange_order={"avgPrice": "60050"},
                exposure_reader=lambda _symbol: Decimal(gateway.position_quantity),
                release_reservation=released.append,
            )
            plans = load_pilot_lifecycle_plans(runtime)
        self.assertEqual(outcome.status, "PROTECTED_OPEN")
        self.assertEqual(outcome.protected_quantity, Decimal("0.004"))
        self.assertEqual(outcome.lifecycle_handoff_status, "WRITTEN")
        self.assertEqual(released, [])
        self.assertEqual(len(plans), 1)
        protection = {
            "stop_count": 1,
            "tp_count": 0,
            "wrong_side_count": 0,
            "stop_orders": [{"triggerPrice": "59400", "side": "SELL"}],
        }
        state, reasons = lifecycle_state(
            plans[0],
            {"symbol": "BTCUSDT", "positionAmt": "0.004"},
            protection,
            {"BTCUSDT": {"tick_size": Decimal("0.1")}},
            trail_settings(),
        )
        self.assertEqual(state, "PROTECTED_OPEN")
        self.assertEqual(reasons, ["stop_and_strategy_trail_seen"])
        self.assertTrue(strategy_trail_exit_owner(trail_settings(), plans[0]))

    def test_protection_failure_emergency_closes_then_releases_reservation(self) -> None:
        intent, plan = intent_plan()
        gateway = FakeExchangeGateway()
        gateway.position_quantity = "0.004"
        gateway.reject_next_protection = True
        released: list[str] = []
        with tempfile.TemporaryDirectory() as temp:
            journal = DurableJsonlJournal(Path(temp) / "execution.jsonl")
            outcome = secure_filled_exposure(
                gateway=gateway,
                journal=journal,
                release_version="test",
                v4_runtime=Path(temp),
                intent=intent,
                plan=plan,
                filled_quantity=Decimal("0.004"),
                exchange_order={"avgPrice": "60050"},
                exposure_reader=lambda _symbol: Decimal(gateway.position_quantity),
                release_reservation=released.append,
            )
            event_types = [event["event_type"] for event in journal.read_events()]
        self.assertEqual(outcome.status, "EMERGENCY_CLOSE_FLAT_VERIFIED")
        self.assertEqual(gateway.close_calls, 1)
        self.assertTrue(outcome.emergency_flat_verified)
        self.assertEqual(released, ["protection_failed_emergency_closed"])
        self.assertIsNone(outcome.lifecycle_handoff_path)
        self.assertIn("EMERGENCY_CLOSE_STARTED", event_types)
        self.assertIn("EMERGENCY_CLOSE_ACKNOWLEDGED", event_types)
        self.assertIn("EMERGENCY_CLOSE_FLAT_VERIFIED", event_types)

    def test_retry_after_protected_open_does_not_duplicate_stop_or_handoff(self) -> None:
        intent, plan = intent_plan()
        gateway = FakeExchangeGateway()
        gateway.position_quantity = "0.010"
        with tempfile.TemporaryDirectory() as temp:
            runtime = Path(temp)
            arguments = dict(
                gateway=gateway,
                journal=DurableJsonlJournal(runtime / "execution.jsonl"),
                release_version="test",
                v4_runtime=runtime,
                intent=intent,
                plan=plan,
                filled_quantity=Decimal("0.010"),
                exchange_order={"avgPrice": "60050"},
                exposure_reader=lambda _symbol: Decimal(gateway.position_quantity),
                release_reservation=lambda _reason: None,
            )
            first = secure_filled_exposure(**arguments)
            second = secure_filled_exposure(**arguments)
            handoffs = list((runtime / "pilot_lifecycle_intents").glob("*.json"))
        self.assertEqual(first.lifecycle_handoff_status, "WRITTEN")
        self.assertEqual(second.lifecycle_handoff_status, "ALREADY_PRESENT")
        self.assertEqual(gateway.protection_submit_calls, 1)
        self.assertEqual(len(handoffs), 1)

    def test_failed_emergency_close_keeps_reservation_and_no_handoff(self) -> None:
        intent, plan = intent_plan()
        gateway = FakeExchangeGateway()
        gateway.position_quantity = "0.004"
        gateway.reject_next_protection = True
        gateway.reject_next_close = True
        released: list[str] = []
        with tempfile.TemporaryDirectory() as temp:
            outcome = secure_filled_exposure(
                gateway=gateway,
                journal=DurableJsonlJournal(Path(temp) / "execution.jsonl"),
                release_version="test",
                v4_runtime=Path(temp),
                intent=intent,
                plan=plan,
                filled_quantity=Decimal("0.004"),
                exchange_order={},
                exposure_reader=lambda _symbol: Decimal(gateway.position_quantity),
                release_reservation=released.append,
            )
        self.assertEqual(outcome.status, "EMERGENCY_CLOSE_FAILED")
        self.assertFalse(outcome.emergency_flat_verified)
        self.assertEqual(released, [])
        self.assertIsNone(outcome.lifecycle_handoff_path)


if __name__ == "__main__":
    unittest.main()

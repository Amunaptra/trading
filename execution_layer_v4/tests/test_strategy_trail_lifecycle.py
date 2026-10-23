from __future__ import annotations

import json
import tempfile
from pathlib import Path

from execution_layer_v4.lifecycle_reconcile_once import (
    hold_transient_empty_position_read,
    lifecycle_state,
)


def settings() -> dict:
    return {
        "apply_stop_update_enabled": True,
        "profit_lock_mirror": {
            "apply_stop_update": True,
            "strategy_trail": {
                "enabled": True,
                "validated": True,
                "strategy_versions": [
                    "breakout_acceptance_continuation_v1",
                    "trend-pullback-v0-draft-1",
                ],
            },
        },
    }


def plan(policy_id: str) -> dict:
    return {
        "symbol": "BTCUSDT",
        "side": "long",
        "stop": "98",
        "exit_policy_id": policy_id,
        "strategy_version": "breakout_acceptance_continuation_v1",
    }


def protection() -> dict:
    return {
        "stop_count": 1,
        "tp_count": 0,
        "wrong_side_count": 0,
        "stop_orders": [{"triggerPrice": "98", "side": "SELL"}],
    }


def test_trail_policy_requires_stop_but_not_fixed_tp() -> None:
    state, reasons = lifecycle_state(
        plan("profit_lock_trail_v1"),
        {"symbol": "BTCUSDT", "positionAmt": "1"},
        protection(),
        {"BTCUSDT": {"tick_size": 0}},
        settings(),
    )
    assert state == "PROTECTED_OPEN"
    assert reasons == ["stop_and_strategy_trail_seen"]


def test_fixed_policy_still_requires_take_profit() -> None:
    state, reasons = lifecycle_state(
        plan("fixed_tp_v1"),
        {"symbol": "BTCUSDT", "positionAmt": "1"},
        protection(),
        {"BTCUSDT": {"tick_size": 0}},
        settings(),
    )
    assert state == "OPEN_UNPROTECTED"
    assert "missing_tp_order" in reasons


def test_pilot_trend_pullback_is_v4_trail_owned() -> None:
    pilot_plan = plan("profit_lock_trail_v1")
    pilot_plan["strategy_version"] = "trend-pullback-v0-draft-1"
    state, reasons = lifecycle_state(
        pilot_plan,
        {"symbol": "BTCUSDT", "positionAmt": "1"},
        protection(),
        {"BTCUSDT": {"tick_size": 0}},
        settings(),
    )
    assert state == "PROTECTED_OPEN"
    assert reasons == ["stop_and_strategy_trail_seen"]


def test_empty_position_guard_releases_after_bound_with_orphan_tp() -> None:
    with tempfile.TemporaryDirectory() as temp:
        state_path = Path(temp) / "positions_state.json"
        state_path.write_text(
            json.dumps(
                {
                    "positions": [
                        {
                            "position_open": True,
                            "symbol": "BTCUSDT",
                            "stale_empty_read_hold_count": 6,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        held, rows, guard = hold_transient_empty_position_read(
            state_path,
            [],
            [
                {
                    "symbol": "BTCUSDT",
                    "type": "TAKE_PROFIT_MARKET",
                    "reduceOnly": True,
                }
            ],
            {
                "position_risk": {"ok": True},
                "open_orders": {"ok": True},
                "open_algo_orders": {"ok": True},
            },
        )
        assert held is False
        assert rows == []
        assert guard is None


if __name__ == "__main__":
    test_trail_policy_requires_stop_but_not_fixed_tp()
    test_fixed_policy_still_requires_take_profit()
    test_pilot_trend_pullback_is_v4_trail_owned()
    test_empty_position_guard_releases_after_bound_with_orphan_tp()
    print("manual_strategy_trail_lifecycle_tests=4_pass")

#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "strategy_exit_counterfactual_v1.py"
SPEC = importlib.util.spec_from_file_location("exit_eval", SCRIPT)
assert SPEC and SPEC.loader
MOD = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MOD
SPEC.loader.exec_module(MOD)


def bar(index: int, low: str, high: str, close: str) -> object:
    opened = index * 300_000
    return MOD.Bar(opened, opened + 299_999, Decimal(close), Decimal(high), Decimal(low), Decimal(close))


def base_trade() -> tuple[dict, dict]:
    trade = {
        "side": "long", "entry_price": "100", "qty": "1",
        "opened_at": datetime.fromtimestamp(0, timezone.utc).isoformat(),
    }
    plan = {
        "engine": "sweep_reclaim_fvg_1h", "initial_stop": "99", "tp1": "102",
        "estimated_cost_pct": "0.26",
        "exit_policy": {
            "activation_r": 1, "min_stop_step_r": 0.1,
            "floor_tiers": [{"min_mfe_r": 1, "protected_r": 0.1}],
            "atr": {"period": 14, "mult": 1.65, "timeframe": "1h"},
            "mfe_giveback": {"starts_at_r": 4, "lock_ratio": 0.7},
        },
    }
    return trade, plan


def test_stop_wins_same_bar_collision() -> None:
    trade, plan = base_trade()
    bars = [bar(i, "98.5", "102.5", "101") for i in range(12)]
    result = MOD.replay(trade=trade, plan=plan, bars_5m=bars, bars_1h=[], spec=MOD.ReplaySpec("fixed", use_trail=False, full_tp=True), horizon_hours=1)
    assert result["exit_reason"] == "stop"
    assert result["gross_usdt"] == -1.0


def test_full_tp_exits_at_frozen_tp1() -> None:
    trade, plan = base_trade()
    bars = [bar(i, "100", "102.1" if i == 2 else "101", "101") for i in range(12)]
    result = MOD.replay(trade=trade, plan=plan, bars_5m=bars, bars_1h=[], spec=MOD.ReplaySpec("fixed", use_trail=False, full_tp=True), horizon_hours=1)
    assert result["exit_reason"] == "tp1_full"
    assert result["gross_usdt"] == 2.0
    assert result["net_usdt"] == 1.64


def test_trail_candidate_is_monotonic_and_lookahead_free() -> None:
    policy = {
        "activation_r": 1, "min_stop_step_r": 0.1,
        "floor_tiers": [{"min_mfe_r": 1, "protected_r": 0.25}],
        "atr": {"period": 14, "mult": 1.65},
        "mfe_giveback": {"starts_at_r": 2.5, "lock_ratio": 0.75},
    }
    candidate = MOD.trail_candidate(
        side="long", entry=Decimal("100"), qty=Decimal("10"), initial_stop=Decimal("99"),
        current_stop=Decimal("99"), peak=Decimal("103"), atr=Decimal("0.5"),
        cost_pct=Decimal("0.26"), policy=policy, close=Decimal("102.8"),
    )
    assert candidate > Decimal("100")
    assert MOD.trail_candidate(
        side="long", entry=Decimal("100"), qty=Decimal("10"), initial_stop=Decimal("99"),
        current_stop=candidate, peak=Decimal("102"), atr=Decimal("0.5"),
        cost_pct=Decimal("0.26"), policy=policy, close=Decimal("101.5"),
    ) == candidate


if __name__ == "__main__":
    test_stop_wins_same_bar_collision()
    test_full_tp_exits_at_frozen_tp1()
    test_trail_candidate_is_monotonic_and_lookahead_free()
    print("strategy_exit_counterfactual_v1_tests=3_pass")

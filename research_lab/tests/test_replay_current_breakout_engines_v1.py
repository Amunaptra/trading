from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd


SCRIPT = Path(__file__).parents[1] / "scripts" / "replay_current_breakout_engines_v1.py"
SPEC = importlib.util.spec_from_file_location("current_breakout_replay", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def frame(rows: list[tuple[int, float, float, float, float]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "open_time": open_time,
                "close_time": open_time + MODULE.FIVE_MINUTES_MS - 1,
                "open": open_price,
                "high": high,
                "low": low,
                "close": close,
                "volume": 1.0,
            }
            for open_time, open_price, high, low, close in rows
        ]
    )


def settings() -> dict:
    return {
        "strategy_v4_source": {
            "dynamic_margin": {
                "min_margin_usdt": 20,
                "max_leverage": 10,
            }
        },
        "risk": {
            "risk_normalized_sizing": {
                "target_risk_usdt": "1.5",
                "min_notional_usdt": "20",
                "max_notional_usdt": "500",
            }
        },
        "profit_lock_mirror": {
            "strategy_trail": {
                "economic_floor": {"enabled": False},
            }
        },
    }


def plan(side: str = "long") -> dict:
    return {
        "side": side,
        "entry": 100.0,
        "stop": 99.0 if side == "long" else 101.0,
        "event_time_ms": 999,
        "estimated_cost_pct": 0.26,
        "exit_policy": {
            "activation_r": 1.0,
            "min_stop_step_r": 0.1,
            "floor_tiers": [{"min_mfe_r": 1.0, "protected_r": 0.1}],
            "atr": {"period": 14, "timeframe": "1h", "mult": 1.65},
            "mfe_giveback": {"starts_at_r": 4.0, "lock_ratio": 0.7},
        },
    }


def hourly() -> pd.DataFrame:
    rows = []
    for index in range(20):
        open_time = (index - 20) * MODULE.HOUR_MS
        rows.append(
            {
                "open_time": open_time,
                "close_time": open_time + MODULE.HOUR_MS - 1,
                "open": 100.0,
                "high": 100.2,
                "low": 99.8,
                "close": 100.0,
                "volume": 1.0,
            }
        )
    result = pd.DataFrame(rows)
    result["atr14"] = MODULE.true_range_atr(result)
    return result


def test_same_bar_stop_wins_before_new_trail() -> None:
    bars = frame([(1000, 100.0, 102.0, 98.5, 101.5)])
    result = MODULE.simulate_exit(
        plan(), bars, hourly(), pd.DataFrame(), settings(), 0.0, 999999999
    )
    assert result["status"] == "closed"
    assert result["exit_reason"] == "initial_stop"
    assert result["exit_price"] == 99.0


def test_trail_update_only_protects_subsequent_bar() -> None:
    bars = frame(
        [
            (1000, 100.0, 101.2, 100.2, 101.19),
            (1000 + MODULE.FIVE_MINUTES_MS, 101.19, 101.2, 100.0, 100.2),
        ]
    )
    policy = plan()
    policy["exit_policy"]["atr"]["mult"] = 0.1
    result = MODULE.simulate_exit(
        policy, bars, hourly(), pd.DataFrame(), settings(), 0.0, 999999999
    )
    assert result["status"] == "closed"
    assert result["exit_reason"] == "strategy_trail_stop"
    assert result["trail_updates"] == 1


def test_long_short_rebase_is_symmetric() -> None:
    long_entry, long_stop = MODULE.rebase_geometry(plan("long"), 0.15)
    short_entry, short_stop = MODULE.rebase_geometry(plan("short"), 0.15)
    assert abs((long_entry - long_stop) / long_entry - 0.01) < 1e-12
    assert abs((short_stop - short_entry) / short_entry - 0.01) < 1e-12
    assert long_entry > 100.0
    assert short_entry < 100.0


def test_atr_asof_ignores_future_hour() -> None:
    bars = hourly()
    decision = int(bars.iloc[-2]["close_time"])
    baseline = MODULE.atr_asof(bars.iloc[:-1].copy(), decision)
    changed = bars.copy()
    changed.loc[changed.index[-1], ["high", "low"]] = [150.0, 50.0]
    changed["atr14"] = MODULE.true_range_atr(changed)
    assert MODULE.atr_asof(changed, decision) == baseline


if __name__ == "__main__":
    test_same_bar_stop_wins_before_new_trail()
    test_trail_update_only_protects_subsequent_bar()
    test_long_short_rebase_is_symmetric()
    test_atr_asof_ignores_future_hour()
    print("current_breakout_replay_tests=4_pass")

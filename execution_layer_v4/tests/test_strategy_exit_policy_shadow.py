from __future__ import annotations

import importlib.util
import json
import tempfile
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "strategy_exit_policy_shadow_once.py"
SPEC = importlib.util.spec_from_file_location("strategy_exit_shadow", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def configure(root: Path) -> None:
    MODULE.RUNTIME = root
    MODULE.STATE_PATH = root / "state.json"
    MODULE.REPORT_PATH = root / "report.json"
    MODULE.EVENTS_PATH = root / "events.jsonl"
    MODULE.SETTINGS_PATH = root / "settings.json"
    MODULE.SETTINGS_PATH.write_text(
        json.dumps({"runtime_dir": str(root), "profit_lock_mirror": {"strategy_trail": {"shadow_recommendations": True}}}),
        encoding="utf-8",
    )
    (root / "closed_trades.jsonl").write_text("", encoding="utf-8")


def position_row() -> dict:
    return {
        "symbol": "BTCUSDT",
        "side": "long",
        "position": {
            "symbol": "BTCUSDT",
            "positionAmt": "1",
            "entryPrice": "100",
            "markPrice": "104",
        },
        "plan_snapshot": {
            "execution_identity": "execid:v2:test",
            "plan_id": "plan:test",
            "strategy_version": "breakout_acceptance_continuation_v1",
            "symbol": "BTCUSDT",
            "side": "long",
            "entry": 100,
            "stop": 98,
            "tp1": 102.5,
            "tp2": 104,
            "estimated_notional_usdt": 100,
            "estimated_cost_pct": 0.26,
        },
    }


def write_runtime(root: Path, bars: list[dict]) -> None:
    (root / "positions_state.json").write_text(
        json.dumps({"positions": [position_row()]}),
        encoding="utf-8",
    )
    (root / "profit_lock_mirror.json").write_text(
        json.dumps(
            {
                "positions": [
                    {
                        "plan_meta": {"execution_identity": "execid:v2:test"},
                        "profit_lock": {
                            "strategy_trail_shadow": {
                                "active": True,
                                "candidate_stop": "101",
                                "peak_r": 2.0,
                            }
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    MODULE.profit_lock._MARKET_CACHE_MEMO = {
        "symbols": {"BTCUSDT": {"5m": bars}}
    }


def test_pair_starts_at_current_bar_and_updates_virtual_stop(tmp_path: Path) -> None:
    configure(tmp_path)
    write_runtime(
        tmp_path,
        [{"closed": True, "close_time": 1000, "high": 110, "low": 90, "close": 104}],
    )
    report = MODULE.run()
    assert report["tracked_count"] == 1
    item = report["positions"][0]
    assert item["virtual_status"] == "open"
    assert item["last_bar_close_time"] == 1000
    assert item["virtual_stop"] == "101"
    assert item["trail_update_count"] == 1


def test_new_bar_can_close_virtual_position_without_exchange_write(tmp_path: Path) -> None:
    configure(tmp_path)
    write_runtime(
        tmp_path,
        [{"closed": True, "close_time": 1000, "high": 104, "low": 99, "close": 103}],
    )
    MODULE.run()
    write_runtime(
        tmp_path,
        [
            {"closed": True, "close_time": 1000, "high": 104, "low": 99, "close": 103},
            {"closed": True, "close_time": 2000, "high": 103, "low": 100, "close": 100.5},
        ],
    )
    report = MODULE.run()
    item = report["positions"][0]
    assert item["virtual_status"] == "closed"
    assert item["virtual_exit_price"] == "101"
    assert report["mode"] == "READ_ONLY_NO_EXCHANGE_WRITE"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        test_pair_starts_at_current_bar_and_updates_virtual_stop(Path(temp))
    with tempfile.TemporaryDirectory() as temp:
        test_new_bar_can_close_virtual_position_without_exchange_write(Path(temp))
    print("manual_strategy_exit_policy_shadow_tests=2_pass")

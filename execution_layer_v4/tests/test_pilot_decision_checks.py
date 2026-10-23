from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


APP_PATH = Path(__file__).resolve().parents[1] / "ui" / "app.py"
SPEC = importlib.util.spec_from_file_location("execution_v4_ui_pilot_checks", APP_PATH)
assert SPEC and SPEC.loader
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


def config() -> dict:
    return {"setup": {
        "min_expansion_percent": 0.28, "min_pullback_depth_percent": 0.08,
        "max_pullback_depth_percent": 0.8, "pullback_relative_volume_max": 1.2,
        "min_pullback_to_expansion_ratio": 0.1, "max_atr_extension": 2.5,
        "min_continuation_room_r": 0.75, "long_rsi_ceiling": 72.0,
        "short_rsi_floor": 28.0, "trigger_min_body_percent": 0.03,
        "trigger_min_roc_percent": 0.01, "trigger_min_directional_acceleration_percent": 0.0,
        "trigger_relative_volume_min": 1.0,
    }}


def observation() -> dict:
    return {"symbols": [{
        "symbol": "SUIUSDT",
        "context": {"eligible_side": "LONG", "eligibility_reason": "LONG_ELIGIBLE"},
        "strategy_features": {
            "expansion_percent": 0.10, "pullback_depth_percent": 0.55,
            "relative_volume": 1.45, "pullback_to_expansion_ratio": 5.4,
            "atr_extension": 0.74, "continuation_room_r": 13.0, "rsi": 52.0,
            "candle_body_percent": 0.04, "local_reclaim_bps": -2.0,
            "rate_of_change_percent": 0.02, "directional_roc_acceleration_percent": 0.01,
            "trigger_relative_volume": 1.5, "latest_close_price": 0.6826,
        },
        "thesis_candidate": {"protected_level_id": None, "protected_level_price": None},
        "reclaim_candidate": {"level_id": "rolling", "level_price": 0.6830},
        "setup": {"reason_code": "STRUCTURE_LEVEL_UNKNOWN"},
        "trigger": {"reason_code": "reclaim_not_confirmed"},
    }]}


class PilotDecisionChecksTests(unittest.TestCase):
    def test_reports_all_independent_failures_not_only_primary_reason(self) -> None:
        result = APP.build_pilot_decision_checks(observation(), {"symbols": {}}, config())["SUIUSDT"]
        failed = {row["key"] for row in result["checks"] if row["state"] == "FAIL"}
        self.assertTrue({"expansion", "pullback_volume", "structure_level"}.issubset(failed))
        self.assertGreaterEqual(result["fail_count"], 3)

    def test_armed_reclaim_uses_frozen_level(self) -> None:
        setup = {"symbols": {"SUIUSDT": {
            "state": "ARMED", "frozen_thesis": {
                "protected_level_id": "structure-1", "protected_level_price": 0.6800,
                "reclaim_level_price": 0.6825,
            },
        }}}
        result = APP.build_pilot_decision_checks(observation(), setup, config())["SUIUSDT"]
        reclaim = next(row for row in result["checks"] if row["key"] == "reclaim")
        self.assertEqual(reclaim["threshold"], 0.6825)
        self.assertEqual(reclaim["state"], "PASS")


if __name__ == "__main__":
    unittest.main()

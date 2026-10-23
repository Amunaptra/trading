from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from research_lab.cpc_successor_v1.decision import evaluate_setup


ROOT = Path(__file__).resolve().parents[3]
POLICY = json.loads(
    (ROOT / "research_lab/config/cpc_successor_measurement_policy_v1.json").read_text(encoding="utf-8")
)


def snapshot() -> dict:
    return {
        "schema_version": "CPCSuccessorSetupSnapshotV1",
        "symbol": "BTCUSDT",
        "side": "long",
        "decision_time": 1_800_000_000_000,
        "source_close_time": 1_799_999_999_999,
        "closed_bar_only": True,
        "regime": {"state": "TRENDING", "direction": "UP", "confidence": 0.82},
        "movement": {
            "impulse_age_bars": 2,
            "pre_entry_extension_r": 0.35,
            "remaining_target_space_r": 3.1,
            "retracement_depth_r": 0.0,
            "recovery_quality": 0.8,
        },
        "momentum": {
            "directional_acceleration": 0.12,
            "decay_ratio": 1.2,
            "divergence": "NONE",
        },
        "liquidity": {
            "quote_volume_24h": 500_000_000,
            "bbo_spread_bps": 1.2,
            "executable_depth_10bps_usdt": 1_000_000,
        },
        "economics": {"gross_target_r": 2.0, "round_trip_cost_r": 0.12},
    }


class SuccessorDecisionTest(unittest.TestCase):
    def test_fresh_aligned_setup_is_replay_ready_but_never_executable(self):
        result = evaluate_setup(snapshot(), POLICY)
        self.assertEqual("READY_FOR_BOUNDED_REPLAY", result["status"])
        self.assertEqual("FRESH", result["timing_state"])
        self.assertFalse(result["eligible_for_execution"])
        self.assertEqual("NONE", result["execution_authority"])

    def test_extended_setup_waits_for_retrace_recovery(self):
        row = snapshot()
        row["movement"].update(
            impulse_age_bars=8,
            pre_entry_extension_r=1.4,
            retracement_depth_r=0.1,
            recovery_quality=0.4,
        )
        result = evaluate_setup(row, POLICY)
        self.assertEqual("WAIT_RETRACE", result["status"])
        self.assertEqual("EXTENDED", result["timing_state"])
        self.assertIn("entry_extension_above_ceiling", result["reason_codes"])
        self.assertIn("retrace_recovery_not_proven", result["reason_codes"])

    def test_old_setup_can_recover_only_with_proved_retrace(self):
        row = snapshot()
        row["movement"].update(
            impulse_age_bars=7,
            pre_entry_extension_r=0.8,
            retracement_depth_r=0.4,
            recovery_quality=0.75,
        )
        result = evaluate_setup(row, POLICY)
        self.assertEqual("READY_FOR_BOUNDED_REPLAY", result["status"])
        self.assertEqual("DEVELOPING", result["timing_state"])

    def test_short_uses_directionally_symmetric_regime_and_divergence(self):
        row = snapshot()
        row["symbol"] = "ETHUSDT"
        row["side"] = "short"
        row["regime"]["direction"] = "DOWN"
        row["momentum"]["divergence"] = "BULLISH"
        result = evaluate_setup(row, POLICY)
        self.assertEqual("WAIT_RETRACE", result["status"])
        self.assertIn("adverse_momentum_divergence", result["reason_codes"])

    def test_structural_room_is_a_hard_rejection(self):
        row = snapshot()
        row["movement"]["remaining_target_space_r"] = 1.4
        result = evaluate_setup(row, POLICY)
        self.assertEqual("REJECTED", result["status"])
        self.assertIn("insufficient_remaining_target_space", result["reason_codes"])

    def test_cost_and_liquidity_are_not_hidden_in_a_score(self):
        row = snapshot()
        row["liquidity"]["quote_volume_24h"] = 1_000_000
        row["liquidity"]["bbo_spread_bps"] = 25
        row["economics"]["round_trip_cost_r"] = 0.6
        result = evaluate_setup(row, POLICY)
        self.assertEqual("REJECTED", result["status"])
        self.assertIn("quote_volume_below_floor", result["reason_codes"])
        self.assertIn("spread_above_ceiling", result["reason_codes"])
        self.assertIn("cost_r_above_ceiling", result["reason_codes"])

    def test_missing_dimension_fails_closed(self):
        row = snapshot()
        del row["movement"]["remaining_target_space_r"]
        result = evaluate_setup(row, POLICY)
        self.assertEqual("UNAVAILABLE", result["status"])
        self.assertEqual(["remaining_target_space_r_missing"], result["reason_codes"])

    def test_open_bar_or_future_source_is_rejected_as_unavailable(self):
        open_bar = snapshot()
        open_bar["closed_bar_only"] = False
        self.assertEqual("UNAVAILABLE", evaluate_setup(open_bar, POLICY)["status"])
        future = snapshot()
        future["source_close_time"] = future["decision_time"] + 1
        self.assertEqual(["future_bar_leakage"], evaluate_setup(future, POLICY)["reason_codes"])

    def test_decision_id_is_stable_and_changes_with_evidence(self):
        first = evaluate_setup(snapshot(), POLICY)
        second = evaluate_setup(copy.deepcopy(snapshot()), POLICY)
        self.assertEqual(first["decision_id"], second["decision_id"])
        changed = snapshot()
        changed["movement"]["remaining_target_space_r"] = 3.2
        self.assertNotEqual(first["decision_id"], evaluate_setup(changed, POLICY)["decision_id"])


if __name__ == "__main__":
    unittest.main()

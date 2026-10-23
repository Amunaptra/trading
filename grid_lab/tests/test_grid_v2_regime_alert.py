from __future__ import annotations

import sys
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from send_grid_v2_regime_alert_once import evaluate_record  # noqa: E402


CFG = {
    "band_watch_low": 0.2, "band_watch_high": 0.8,
    "band_clear_low": 0.3, "band_clear_high": 0.7,
    "pressure_consecutive_samples": 2, "repeat_alert_seconds": 3600,
    "confirmed_reason_prefixes": ["chronos_strong_direction_long", "directional_15m_momentum"],
    "watch_reason_prefixes": ["near_15m_range_edge", "near_1h_range_edge"],
}


def record(mark=108.5, status="eligible", reason="collector_evaluation_ok_live_admission_pending"):
    return {
        "symbol": "TESTUSDT", "band_low": 90.0, "band_high": 110.0,
        "stop_lower": 85.0, "stop_upper": 115.0, "mark_price": mark,
        "candidate_status": status, "candidate_reason": reason,
        "total_net_pnl_usdt": 1.2, "mfe_total_pnl_usdt": 1.8, "mae_total_pnl_usdt": -0.3,
    }


class RegimeAlertTests(unittest.TestCase):
    def test_band_pressure_requires_two_samples(self):
        state, event = evaluate_record(record(), {}, CFG, 1000)
        self.assertIsNone(event)
        state, event = evaluate_record(record(), state, CFG, 1060)
        self.assertEqual("watch", event["kind"])
        self.assertEqual("up", event["direction"])

    def test_confirmed_directional_reason_alerts_immediately(self):
        _, event = evaluate_record(record(104, "blocked", "chronos_strong_direction_long"), {}, CFG, 1000)
        self.assertEqual("confirmed", event["kind"])
        self.assertEqual("up", event["direction"])

    def test_candidate_range_edge_is_immediate_watch(self):
        row = record(104, "blocked", "near_15m_range_edge")
        row["candidate_evidence"] = {"position": 0.1}
        _, event = evaluate_record(row, {}, CFG, 1000)
        self.assertEqual("watch", event["kind"])
        self.assertEqual("down", event["direction"])

    def test_same_fingerprint_is_deduplicated(self):
        state, first = evaluate_record(record(104, "blocked", "near_15m_range_edge"), {}, CFG, 1000)
        state, second = evaluate_record(record(104, "blocked", "near_15m_range_edge"), state, CFG, 1060)
        self.assertIsNotNone(first)
        self.assertIsNone(second)

    def test_recovery_uses_hysteresis(self):
        state, _ = evaluate_record(record(), {}, CFG, 1000)
        state, _ = evaluate_record(record(), state, CFG, 1060)
        _, event = evaluate_record(record(100), state, CFG, 1120)
        self.assertEqual("recovered", event["kind"])


if __name__ == "__main__":
    unittest.main()

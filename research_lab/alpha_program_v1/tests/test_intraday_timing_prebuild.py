from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.intraday_timing_prebuild import (
    BASE_COST,
    FROZEN_PAIRS,
    HourPair,
    build_pair_observations,
    build_report,
)


def synthetic_days(days: int, predictor_return: float, target_return: float) -> pd.DataFrame:
    rows = []
    start = pd.Timestamp("2025-02-01T00:00:00Z")
    for day in range(days):
        for hour in range(24):
            ts = start + pd.Timedelta(days=day, hours=hour)
            ret = 0.0
            if hour == 2:
                ret = predictor_return
            if hour == 4:
                ret = target_return
            rows.append({
                "open_time": int(ts.timestamp() * 1000),
                "open": 100.0,
                "close": 100.0 * (1.0 + ret),
            })
    return pd.DataFrame(rows)


class IntradayTimingPrebuildTest(unittest.TestCase):
    def test_frozen_matrix_is_exactly_seven_published_pairs(self):
        self.assertEqual(
            [(3, 5, -1), (3, 15, -1), (3, 17, 1), (8, 22, 1),
             (10, 11, -1), (12, 13, -1), (22, 23, -1)],
            [(p.predictor_hour, p.target_hour, p.published_sign) for p in FROZEN_PAIRS],
        )

    def test_negative_published_sign_fades_positive_predictor(self):
        observations = build_pair_observations(
            synthetic_days(20, predictor_return=0.01, target_return=-0.005),
            HourPair(3, 5, -1),
        )
        self.assertTrue((observations["side"] == -1).all())
        self.assertTrue(np.allclose(observations["gross_return"], 0.005))

    def test_cost_gate_rejects_gross_move_below_round_trip_cost(self):
        bars = synthetic_days(140, predictor_return=0.01, target_return=-0.001)
        report = build_report(bars)
        first = report["trials"][0]
        self.assertAlmostEqual(10.0, first["gross_expectancy_bps"], places=8)
        self.assertAlmostEqual((0.001 - BASE_COST) * 10_000, first["net_base_expectancy_bps"], places=8)
        self.assertFalse(first["pass_prebuild"])

    def test_report_cannot_claim_validation_or_runtime_authority(self):
        report = build_report(synthetic_days(140, 0.01, -0.005))
        self.assertFalse(report["scope"]["validation_read"])
        self.assertFalse(report["scope"]["holdout_read"])
        self.assertEqual("NONE", report["runtime_authority"])


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest

from research_lab.validation_harness.cpc_funding_quality_sensitivity_v1.run_paired_replay import (
    _paired_daily_delta,
)


class RunnerHelperTests(unittest.TestCase):
    def test_paired_daily_delta_uses_zero_for_missing_arm_day(self) -> None:
        baseline = [
            {"utc_day": "2026-01-01", "cost": {"net_usdt": 1.0}},
            {"utc_day": "2026-01-02", "cost": {"net_usdt": -0.5}},
        ]
        treatment = [
            {"utc_day": "2026-01-01", "cost": {"net_usdt": 1.5}},
            {"utc_day": "2026-01-03", "cost": {"net_usdt": 0.25}},
        ]
        result = _paired_daily_delta(baseline, treatment, seed=7)
        self.assertEqual(result["utc_days"], 3)
        self.assertAlmostEqual(result["sum_delta"], 1.25)
        self.assertAlmostEqual(result["mean_daily_delta"], 1.25 / 3.0)
        self.assertEqual(result["resamples"], 10_000)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest

from research_lab.cpc_successor_v1.coverage import audit_current_snapshot


class SuccessorCoverageTest(unittest.TestCase):
    def test_audit_does_not_pretend_v7_snapshot_is_bridge_ready(self):
        result = audit_current_snapshot({
            "version": "CPCFeatureSnapshotV1",
            "snapshot_id": "snap",
            "decision_time": 123,
            "rows": [
                {
                    "quality": "VALID",
                    "trend_age_up": 2,
                    "trend_age_down": 0,
                    "momentum_acceleration_1h_vs_prior3": 0.1,
                    "liquidity_median_daily_quote_30d": 12_000_000,
                },
                {"quality": "INVALID", "trend_age_up": 9},
            ],
        })
        self.assertEqual(2, result["universe_rows"])
        self.assertEqual(1, result["valid_rows"])
        self.assertFalse(result["bridge_ready"])
        self.assertIn("regime.confidence", result["required_new_fields"])
        self.assertEqual(
            1.0,
            result["direct_field_coverage"]["movement.impulse_age_bars.long"]["coverage"],
        )

    def test_empty_valid_population_is_explicit(self):
        result = audit_current_snapshot({"rows": [{"quality": "INVALID"}]})
        self.assertEqual(0, result["valid_rows"])
        self.assertEqual(
            0.0,
            result["direct_field_coverage"]["liquidity.quote_volume_24h_proxy"]["coverage"],
        )


if __name__ == "__main__":
    unittest.main()

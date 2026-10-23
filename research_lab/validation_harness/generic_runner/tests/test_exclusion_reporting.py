from __future__ import annotations

import unittest

from research_lab.validation_harness.generic_runner.exclusion_reporting import (
    partition_generation_exclusions,
)


class ExclusionReportingTests(unittest.TestCase):
    def test_generation_exclusions_are_partitioned_once(self) -> None:
        exclusions = (
            {"reason": "entry_unobservable", "cohort": "primary", "symbol": "AAAUSDT"},
            {
                "reason": "risk_undefined",
                "cohort": "all_momentum_threshold",
                "symbol": "BBBUSDT",
            },
            {"reason": "fixed_24h_overlap", "symbol": "CCCUSDT"},
        )

        scoped, unscoped = partition_generation_exclusions(exclusions)

        self.assertEqual(len(scoped["primary"]), 1)
        self.assertEqual(len(scoped["all_momentum_threshold_candidates"]), 1)
        self.assertEqual(len(unscoped), 1)
        flattened = [*unscoped, *(row for rows in scoped.values() for row in rows)]
        self.assertEqual(len(flattened), len(exclusions))
        self.assertTrue(
            all(row["exclusion_stage"] == "candidate_generation" for row in flattened)
        )
        self.assertEqual(
            scoped["all_momentum_threshold_candidates"][0]["source_cohort"],
            "all_momentum_threshold",
        )


if __name__ == "__main__":
    unittest.main()

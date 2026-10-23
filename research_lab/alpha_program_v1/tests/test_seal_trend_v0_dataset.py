from __future__ import annotations

import unittest

from research_lab.alpha_program_v1.seal_trend_v0_dataset import partition_plan


class TrendV0DatasetSealTest(unittest.TestCase):
    def test_frozen_partition_is_328_109_109_days(self):
        plan = partition_plan()
        self.assertEqual(plan["total_days"], 546)
        self.assertEqual(plan["development"]["days"], 328)
        self.assertEqual(plan["validation"]["days"], 109)
        self.assertEqual(plan["holdout"]["days"], 109)
        self.assertEqual(plan["development"]["end_exclusive"], "2025-12-26T00:00:00+00:00")
        self.assertEqual(plan["validation"]["end_exclusive"], "2026-04-14T00:00:00+00:00")
        self.assertEqual(plan["holdout"]["state"], "UNTOUCHED_CLOSED")


if __name__ == "__main__":
    unittest.main()

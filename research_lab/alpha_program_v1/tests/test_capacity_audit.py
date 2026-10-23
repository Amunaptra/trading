from __future__ import annotations

import unittest

from research_lab.alpha_program_v1.capacity_audit import count_episode_capacity
from research_lab.alpha_program_v1.feature_engine import align_completed_4h, build_causal_features
from research_lab.alpha_program_v1.tests.test_feature_engine import bars


class CapacityAuditTest(unittest.TestCase):
    def test_open_position_does_not_count_repeated_threshold_bars(self):
        one = build_causal_features(bars(900, 3_600_000, drift=0.003), "1h")
        four = build_causal_features(bars(240, 14_400_000, drift=0.006), "4h")
        episodes = count_episode_capacity(align_completed_4h(one, four))
        self.assertLessEqual(len(episodes), 3)
        self.assertTrue(all(item["exit_reason"] in {"ZERO_CROSS", "MAX_HOLD"} for item in episodes))


if __name__ == "__main__":
    unittest.main()

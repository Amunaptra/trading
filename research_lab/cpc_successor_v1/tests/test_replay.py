from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from research_lab.cpc_successor_v1.replay import evaluate_snapshots
from research_lab.cpc_successor_v1.tests.test_decision import POLICY, snapshot


class SuccessorReplayTest(unittest.TestCase):
    def test_replay_splits_side_timing_and_reasons(self):
        ready = snapshot()
        ready["decision_time"] = 30
        ready["source_close_time"] = 29

        wait = copy.deepcopy(ready)
        wait["symbol"] = "ETHUSDT"
        wait["side"] = "short"
        wait["regime"]["direction"] = "DOWN"
        wait["decision_time"] = 10
        wait["source_close_time"] = 9
        wait["movement"].update(
            impulse_age_bars=9,
            pre_entry_extension_r=1.3,
            retracement_depth_r=0.1,
            recovery_quality=0.3,
        )

        rejected = copy.deepcopy(ready)
        rejected["symbol"] = "SOLUSDT"
        rejected["decision_time"] = 20
        rejected["source_close_time"] = 19
        rejected["movement"]["remaining_target_space_r"] = 1.0

        report = evaluate_snapshots([ready, wait, rejected], POLICY)
        self.assertEqual("NONE", report["execution_authority"])
        self.assertEqual(3, report["counts"]["observations"])
        self.assertEqual(1, report["counts"]["ready_for_bounded_replay"])
        self.assertEqual(1, report["counts"]["wait_retrace"])
        self.assertEqual(1, report["counts"]["rejected"])
        self.assertEqual(2, report["by_side"]["LONG"]["observations"])
        self.assertEqual(1, report["by_side"]["SHORT"]["observations"])
        self.assertEqual(1, report["by_timing_state"]["EXTENDED"]["observations"])
        self.assertEqual(1, report["reason_counts"]["insufficient_remaining_target_space"])
        self.assertEqual(
            [10, 20, 30], [row["decision_time"] for row in report["decisions"]]
        )

    def test_same_inputs_are_deterministic(self):
        rows = [snapshot()]
        first = evaluate_snapshots(rows, POLICY)
        second = evaluate_snapshots(copy.deepcopy(rows), POLICY)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()

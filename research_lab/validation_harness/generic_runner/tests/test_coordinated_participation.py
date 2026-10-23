from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from research_lab.validation_harness.generic_runner.seals.coordinated_participation_seal import (
    verify_operator_seal,
)
from research_lab.validation_harness.generic_runner.strategies.coordinated_participation_plugin import (
    FOLDS,
    _top1_then_cooldown,
    split_for_time,
)


class CoordinatedParticipationTests(unittest.TestCase):
    def test_operator_seal_is_exact(self) -> None:
        root = Path(__file__).resolve().parents[4]
        seal = verify_operator_seal(root)
        self.assertEqual(seal["status"], "PASS")
        self.assertEqual(seal["promotion_eligibility"], "NOT_PROMOTION_ELIGIBLE")

    def test_top1_tie_break_and_symbol_cooldown_are_deterministic(self) -> None:
        hour = 3_600_000
        frame = pd.DataFrame([
            {"decision_time": 100 * hour, "selector_score": 0.8, "symbol": "BBBUSDT"},
            {"decision_time": 100 * hour, "selector_score": 0.8, "symbol": "AAAUSDT"},
            {"decision_time": 110 * hour, "selector_score": 0.9, "symbol": "AAAUSDT"},
            {"decision_time": 125 * hour, "selector_score": 0.7, "symbol": "AAAUSDT"},
        ])
        selected, excluded = _top1_then_cooldown(frame)
        self.assertEqual(selected["symbol"].tolist(), ["AAAUSDT", "AAAUSDT"])
        self.assertEqual(selected["decision_time"].tolist(), [100 * hour, 125 * hour])
        self.assertEqual([row["reason"] for row in excluded], ["fixed_24h_overlap"])

    def test_fold_boundaries_are_left_closed_right_open(self) -> None:
        for name, (start, end) in FOLDS.items():
            self.assertEqual(split_for_time(start), name)
            self.assertEqual(split_for_time(end - 1), name)
            self.assertNotEqual(split_for_time(end), name)

    def test_numpy_sign_zero_is_no_side(self) -> None:
        self.assertEqual(float(np.sign(0.0)), 0.0)

if __name__ == "__main__":
    unittest.main()

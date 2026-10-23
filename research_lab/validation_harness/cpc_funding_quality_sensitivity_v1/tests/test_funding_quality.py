from __future__ import annotations

import math
import unittest

from research_lab.validation_harness.cpc_funding_quality_sensitivity_v1.funding_quality import (
    classify_funding_quality,
)


class FundingQualityTests(unittest.TestCase):
    def test_no_variation_keeps_raw_z_null_and_exposes_neutral_signal(self) -> None:
        result = classify_funding_quality(0.00005, [0.00005] * 30)
        self.assertEqual(result["quality"], "NO_VARIATION")
        self.assertIsNone(result["raw_funding_z30"])
        self.assertEqual(result["decision_funding_signal"], 0.0)
        self.assertTrue(result["decision_eligible"])
        self.assertEqual(result["prior_observation_count"], 30)

    def test_twenty_prior_observations_are_sufficient(self) -> None:
        result = classify_funding_quality(-0.0001, [-0.0001] * 20)
        self.assertEqual(result["quality"], "NO_VARIATION")
        self.assertTrue(result["decision_eligible"])

    def test_nonzero_variance_uses_population_zscore(self) -> None:
        prior = [float(index) for index in range(20)]
        result = classify_funding_quality(20.0, prior)
        mean = sum(prior) / len(prior)
        expected_std = math.sqrt(sum((value - mean) ** 2 for value in prior) / len(prior))
        expected = (20.0 - mean) / expected_std
        self.assertEqual(result["quality"], "OK")
        self.assertAlmostEqual(result["raw_funding_z30"], expected, places=15)
        self.assertEqual(result["decision_funding_signal"], result["raw_funding_z30"])
        self.assertTrue(result["decision_eligible"])

    def test_missing_and_insufficient_history_are_distinct_and_fail_closed(self) -> None:
        cases = (
            (None, [0.0] * 20, "MISSING"),
            (0.0, None, "MISSING"),
            (0.0, [], "MISSING"),
            (0.0, [0.0, None] + [0.0] * 18, "MISSING"),
            (0.0, [0.0] * 19, "INSUFFICIENT_HISTORY"),
        )
        for current, prior, expected in cases:
            with self.subTest(expected=expected, prior=prior):
                result = classify_funding_quality(current, prior)
                self.assertEqual(result["quality"], expected)
                self.assertIsNone(result["raw_funding_z30"])
                self.assertIsNone(result["decision_funding_signal"])
                self.assertFalse(result["decision_eligible"])

    def test_nonfinite_values_are_distinct_and_fail_closed(self) -> None:
        for current, prior in (
            (float("nan"), [0.0] * 20),
            (float("inf"), [0.0] * 20),
            (0.0, [0.0] * 19 + [float("nan")]),
            (0.0, [0.0] * 19 + [-float("inf")]),
        ):
            with self.subTest(current=current, prior=prior[-1]):
                result = classify_funding_quality(current, prior)
                self.assertEqual(result["quality"], "NONFINITE")
                self.assertIsNone(result["decision_funding_signal"])
                self.assertFalse(result["decision_eligible"])

    def test_invalid_inputs_fail_closed_without_coercion(self) -> None:
        for current, prior in (
            (True, [0.0] * 20),
            ("0.0", [0.0] * 20),
            (0.0, [0.0] * 19 + [False]),
            (0.0, [0.0] * 31),
            (0.0, "not-a-window"),
        ):
            with self.subTest(current=current, prior_type=type(prior).__name__):
                result = classify_funding_quality(current, prior)
                self.assertEqual(result["quality"], "INVALID_INPUT")
                self.assertIsNone(result["decision_funding_signal"])
                self.assertFalse(result["decision_eligible"])

    def test_absolute_funding_is_telemetry_only_for_constant_windows(self) -> None:
        ordinary = classify_funding_quality(0.00005, [0.00005] * 30)
        extreme = classify_funding_quality(0.01, [0.01] * 30)
        for result in (ordinary, extreme):
            self.assertEqual(result["quality"], "NO_VARIATION")
            self.assertEqual(result["decision_funding_signal"], 0.0)
            self.assertTrue(result["decision_eligible"])
            self.assertEqual(
                result["absolute_funding_telemetry"]["authority"],
                "TELEMETRY_ONLY",
            )
        self.assertGreater(
            extreme["absolute_funding_telemetry"]["absolute_rate"],
            ordinary["absolute_funding_telemetry"]["absolute_rate"],
        )

    def test_input_sequences_are_not_mutated(self) -> None:
        prior = [0.00001 * (index % 5) for index in range(30)]
        before = list(prior)
        classify_funding_quality(0.00002, prior)
        self.assertEqual(prior, before)


if __name__ == "__main__":
    unittest.main()

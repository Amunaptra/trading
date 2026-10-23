from __future__ import annotations

import unittest

from research_lab.alpha_program_v1.expert_novelty_gate import (
    evaluate_proposal,
    load_registry,
)


class ExpertNoveltyGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = load_registry()

    def test_registry_ids_are_unique_and_evidence_is_explicit(self):
        mechanisms = self.registry["mechanisms"]
        ids = [item["mechanism_id"] for item in mechanisms]
        self.assertEqual(len(ids), len(set(ids)))
        for item in mechanisms:
            self.assertTrue(item["evidence"])
            self.assertFalse(item["reusable_as_new_expert"])

    def test_known_mechanism_cannot_be_renamed_and_retried(self):
        result = evaluate_proposal(
            {"mechanism_id": "directional.breakout_volatility_expansion"},
            self.registry,
        )
        self.assertEqual("REJECTED", result.status)
        self.assertIn("NO_MATERIAL_CHANGE", result.reason)

    def test_falsified_coordinated_intersection_cannot_be_renamed_b5(self):
        result = evaluate_proposal(
            {
                "mechanism_id": "directional.coordinated_participation_continuation",
                "proposed_name": "simple_indicator_benchmark_b5",
            },
            self.registry,
        )
        self.assertEqual("REJECTED", result.status)
        self.assertIn("NO_MATERIAL_CHANGE", result.reason)

    def test_threshold_change_without_operator_adr_is_rejected(self):
        result = evaluate_proposal(
            {
                "mechanism_id": "directional.range_reversion",
                "changed_assumptions": ["different RSI threshold"],
            },
            self.registry,
        )
        self.assertEqual("REJECTED", result.status)
        self.assertEqual(
            "KNOWN_MECHANISM_CHANGE_REQUIRES_OPERATOR_ADR", result.reason
        )

    def test_declared_material_change_never_auto_authorizes_build(self):
        result = evaluate_proposal(
            {
                "mechanism_id": "structural.delta_neutral_funding_carry",
                "changed_assumptions": ["new windows cross frozen hurdle"],
                "operator_adr": "docs/arch/example-new-decision.md",
            },
            self.registry,
        )
        self.assertEqual("OPERATOR_REVIEW_REQUIRED", result.status)
        self.assertNotEqual("APPROVED", result.status)

    def test_unseen_mechanism_requires_review_not_automatic_build(self):
        result = evaluate_proposal(
            {"mechanism_id": "structural.example_unseen_mechanism"},
            self.registry,
        )
        self.assertEqual("OPERATOR_REVIEW_REQUIRED", result.status)
        self.assertIsNone(result.matched_mechanism_id)


if __name__ == "__main__":
    unittest.main()

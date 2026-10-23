from __future__ import annotations

from typing import Any


GENERATION_COHORT_TO_EVALUATOR = {
    "primary": "primary",
    "all_momentum_threshold": "all_momentum_threshold_candidates",
}


def partition_generation_exclusions(
    exclusions: tuple[dict[str, Any], ...],
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Route candidate-generation exclusions without losing diagnostics."""
    scoped: dict[str, list[dict[str, Any]]] = {}
    unscoped: list[dict[str, Any]] = []
    for exclusion in exclusions:
        row = {**exclusion, "exclusion_stage": "candidate_generation"}
        source_cohort = str(exclusion.get("cohort", ""))
        evaluator_cohort = GENERATION_COHORT_TO_EVALUATOR.get(source_cohort)
        if evaluator_cohort is None:
            unscoped.append(row)
            continue
        if evaluator_cohort != source_cohort:
            row["source_cohort"] = source_cohort
            row["cohort"] = evaluator_cohort
        scoped.setdefault(evaluator_cohort, []).append(row)
    return scoped, unscoped

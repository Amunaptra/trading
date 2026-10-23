from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np
import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.metrics_core import (
    block_bootstrap_mean_ci,
)

from . import STAMP


def _quantiles(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {key: None for key in ("p50", "p75", "p90", "p95")}
    array = np.asarray(values, dtype="float64")
    return {
        "p50": float(np.quantile(array, 0.50)),
        "p75": float(np.quantile(array, 0.75)),
        "p90": float(np.quantile(array, 0.90)),
        "p95": float(np.quantile(array, 0.95)),
    }


def _side_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    net = [float(row["cost"]["net_usdt"]) for row in records]
    stress = [float(row["cost_stress_1_5x"]["net_usdt"]) for row in records]
    wins = sum(value for value in net if value > 0)
    losses = -sum(value for value in net if value < 0)
    outcomes = Counter(str(row["outcome"]) for row in records)
    target_bars = [
        float(row["exit_bar"]) for row in records if row["target_first"]
    ]
    return {
        "n": len(records),
        "outcomes": dict(sorted(outcomes.items())),
        "target_rate": outcomes["target_first"] / len(records) if records else None,
        "net_expectancy_usdt": float(np.mean(net)) if net else None,
        "profit_factor": wins / losses if losses else (None if wins == 0 else "INF"),
        "stress_1_5x_expectancy_usdt": float(np.mean(stress)) if stress else None,
        "first_passage_bars": _quantiles(target_bars),
        "mfe_net_usdt": _quantiles(
            [float(row["mfe_net_usdt"]) for row in records]
        ),
        "mae_net_usdt": _quantiles(
            [float(row["mae_net_usdt"]) for row in records]
        ),
    }


def cohort_summary(
    *,
    cohort: str,
    pairs: list[dict[str, Any]],
    exclusions: Counter[str],
    attempted_pairs: int,
    attempted_by_day: dict[str, int],
    capacity: dict[str, int],
    gates: dict[str, float | int],
) -> dict[str, Any]:
    sides = [row[side] for row in pairs for side in ("long", "short")]
    cycles: dict[int, list[dict[str, Any]]] = {}
    for pair in pairs:
        cycles.setdefault(int(pair["decision_time"]), []).append(pair)
    cycle_rows = []
    for decision_time, rows in sorted(cycles.items()):
        successes = sum(bool(row["oracle_pair_success"]) for row in rows)
        cycle_rows.append(
            {
                "decision_time": decision_time,
                "utc_day": pd.Timestamp(
                    decision_time, unit="ms", tz="UTC"
                ).strftime("%Y-%m-%d"),
                "success": float(successes > 0),
                "successful_symbols": successes,
            }
        )
    cycle_rate = (
        float(np.mean([row["success"] for row in cycle_rows]))
        if cycle_rows
        else None
    )
    cycle_ci = block_bootstrap_mean_ci(
        [row["success"] for row in cycle_rows],
        [row["utc_day"] for row in cycle_rows],
    )
    funding_excluded = int(exclusions.get("funding_uncovered", 0)) + int(
        exclusions.get("funding_cadence_unknown", 0)
    )
    funding_rate = funding_excluded / attempted_pairs if attempted_pairs else 1.0
    successes_by_day = Counter(
        str(pair["utc_day"]) for pair in pairs if pair["oracle_pair_success"]
    )
    conservative_values: list[float] = []
    conservative_days: list[str] = []
    for day, attempts in sorted(attempted_by_day.items()):
        successes = int(successes_by_day.get(day, 0))
        conservative_values.extend([1.0] * successes)
        conservative_values.extend([0.0] * (attempts - successes))
        conservative_days.extend([day] * attempts)
    conservative_rate = (
        float(sum(conservative_values) / len(conservative_values))
        if conservative_values
        else None
    )
    conservative_ci = block_bootstrap_mean_ci(
        conservative_values, conservative_days, seed=1701, draws=10_000
    )
    total_exclusion_rate = (
        (attempted_pairs - len(pairs)) / attempted_pairs if attempted_pairs else 1.0
    )
    capacity_ok = (
        capacity["anchors"] >= int(gates["minimum_independent_anchors"])
        and capacity["days"] >= int(gates["minimum_utc_days"])
        and capacity["regimes"] >= int(gates["minimum_regimes"])
    )
    constrained = funding_rate >= float(gates["funding_coverage_constrained_rate"])
    total_constrained = total_exclusion_rate >= float(
        gates["total_exclusion_constrained_rate"]
    )
    if not capacity_ok or constrained or total_constrained:
        verdict = "INSUFFICIENT_CAPACITY"
    elif (
        conservative_rate is not None
        and conservative_rate
        >= float(gates["oracle_pair_conservative_success_rate_minimum"])
        and conservative_ci["low_95"] is not None
        and float(conservative_ci["low_95"])
        >= float(gates["oracle_pair_conservative_success_ci_lower_minimum"])
    ):
        verdict = "MAGNITUDE_PRESENT_SELECTION_UNPROVEN"
    else:
        verdict = "MAGNITUDE_SCARCE"
    return {
        "stamp": STAMP,
        "cohort": cohort,
        "verdict": verdict,
        "capacity": {**capacity, "pass": capacity_ok},
        "attempted_pairs": attempted_pairs,
        "included_pairs": len(pairs),
        "exclusions": dict(sorted(exclusions.items())),
        "funding_exclusion_rate": funding_rate,
        "funding_coverage_constrained": constrained,
        "total_exclusion_rate": total_exclusion_rate,
        "total_exclusion_constrained": total_constrained,
        "side_results": {
            side: _side_summary([row[side] for row in pairs])
            for side in ("long", "short")
        },
        "oracle_pair_success_rate": (
            float(np.mean([row["oracle_pair_success"] for row in pairs]))
            if pairs
            else None
        ),
        "oracle_pair_conservative": {
            "label": "ORACLE_UPPER_BOUND_NOT_EXECUTABLE",
            "success_rate": conservative_rate,
            "utc_day_cluster_95ci": conservative_ci,
            "denominator": attempted_pairs,
            "excluded_pairs_counted_as_failure": attempted_pairs - len(pairs),
        },
        "oracle_cycle": {
            "label": "ORACLE_UPPER_BOUND_NOT_EXECUTABLE_DIAGNOSTIC_ONLY",
            "n": len(cycle_rows),
            "success_rate": cycle_rate,
            "utc_day_cluster_95ci": cycle_ci,
            "successful_symbols_per_anchor": _quantiles(
                [float(row["successful_symbols"]) for row in cycle_rows]
            ),
        },
    }

from __future__ import annotations

from collections import Counter
from typing import Any

from research_lab.validation_harness.trend_continuation_pullback_v1.evaluator import (
    FUNDING_COVERAGE_CONSTRAINED_THRESHOLD,
    _concentration,
    _first_passage,
    _metrics,
    _per_group,
    _quantiles,
)


FOLD_MIN_EVENTS = 80
FOLD_MIN_DAYS = 10
FOLD_MIN_REGIMES = 3
AGGREGATE_MIN_EVENTS = 300
AGGREGATE_MIN_DAYS = 30
AGGREGATE_MIN_SYMBOLS = 100
AGGREGATE_MIN_REGIMES = 3


def _capacity(records: list[dict[str, Any]]) -> dict[str, Any]:
    counts_by_symbol = Counter(str(record["symbol"]) for record in records)
    counts_by_day = Counter(str(record["utc_day"]) for record in records)
    total = len(records) or 1
    return {
        "events": len(records),
        "utc_days": len(counts_by_day),
        "symbols": len(counts_by_symbol),
        "regimes": len({str(record["market_regime"]) for record in records}),
        "max_symbol_share": max(counts_by_symbol.values(), default=0) / total,
        "max_utc_day_share": max(counts_by_day.values(), default=0) / total,
    }


def _funding_coverage(
    records: list[dict[str, Any]],
    exclusions: list[dict[str, Any]],
) -> dict[str, Any]:
    funding = [
        item
        for item in exclusions
        if item.get("reason") in {"funding_uncovered", "funding_cadence_unknown"}
    ]
    denominator = len(records) + len(funding)
    rate = len(funding) / denominator if denominator else 0.0
    return {
        "included": len(records),
        "excluded_count": len(funding),
        "excluded_rate": rate,
        "funding_coverage_constrained": rate
        >= FUNDING_COVERAGE_CONSTRAINED_THRESHOLD,
        "constraint_threshold": FUNDING_COVERAGE_CONSTRAINED_THRESHOLD,
        "excluded_by_reason": dict(Counter(str(item.get("reason")) for item in funding)),
        "excluded_by_symbol": dict(Counter(str(item.get("symbol")) for item in funding)),
        "excluded_by_cadence": dict(
            Counter(str(item.get("cadence_hours")) for item in funding)
        ),
        "excluded_by_utc_day": dict(
            Counter(str(item.get("utc_day")) for item in funding)
        ),
        "excluded_times": funding,
        "no_replacement": True,
    }


def _cohort_report(
    records: list[dict[str, Any]],
    exclusions: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "primary_metrics": _metrics(records, cluster_bootstrap_utc_day=True),
        "capacity": _capacity(records),
        "per_regime": _per_group(
            records,
            "market_regime",
            cluster_bootstrap_utc_day=True,
        ),
        "mfe_r_distribution": _quantiles([float(row["mfe_r"]) for row in records]),
        "mae_r_distribution": _quantiles([float(row["mae_r"]) for row in records]),
        "mfe_giveback_r_distribution": _quantiles(
            [float(row["mfe_giveback_r"]) for row in records]
        ),
        "first_passage_R": _first_passage(records),
        "concentration": _concentration(records),
        "funding_coverage": _funding_coverage(records, exclusions),
        "all_exclusions_by_reason": dict(
            Counter(str(item.get("reason")) for item in exclusions)
        ),
    }


def evaluate_universe_strategy(
    primary: list[dict[str, Any]],
    primary_exclusions: list[dict[str, Any]],
    baselines: dict[str, list[dict[str, Any]]],
    baseline_exclusions: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    fold_reports: dict[str, Any] = {}
    for fold in ("A", "B", "C"):
        rows = [record for record in primary if record["split"] == fold]
        exclusions = [item for item in primary_exclusions if item.get("split") == fold]
        fold_reports[fold] = _cohort_report(rows, exclusions)

    aggregate = _cohort_report(primary, primary_exclusions)
    aggregate_capacity = aggregate["capacity"]
    capacity_checks = {
        "aggregate_minimum_events": aggregate_capacity["events"] >= AGGREGATE_MIN_EVENTS,
        "aggregate_minimum_utc_days": aggregate_capacity["utc_days"] >= AGGREGATE_MIN_DAYS,
        "aggregate_minimum_symbols": aggregate_capacity["symbols"] >= AGGREGATE_MIN_SYMBOLS,
        "aggregate_minimum_regimes": aggregate_capacity["regimes"] >= AGGREGATE_MIN_REGIMES,
        "aggregate_max_symbol_share": aggregate_capacity["max_symbol_share"] <= 0.10,
        "aggregate_max_utc_day_share": aggregate_capacity["max_utc_day_share"] <= 0.10,
    }
    for fold, report in fold_reports.items():
        capacity = report["capacity"]
        capacity_checks[f"fold_{fold}_minimum_events"] = capacity["events"] >= FOLD_MIN_EVENTS
        capacity_checks[f"fold_{fold}_minimum_utc_days"] = capacity["utc_days"] >= FOLD_MIN_DAYS
        capacity_checks[f"fold_{fold}_minimum_regimes"] = capacity["regimes"] >= FOLD_MIN_REGIMES

    aggregate_metrics = aggregate["primary_metrics"]
    fold_metrics = {
        fold: report["primary_metrics"] for fold, report in fold_reports.items()
    }
    pf = aggregate_metrics["profit_factor"]
    economic_checks = {
        "aggregate_gross_expectancy_positive": (
            aggregate_metrics["n"] > 0
            and aggregate_metrics["gross_sum_normalized_usdt"] / aggregate_metrics["n"] > 0.0
        ),
        "aggregate_net_expectancy_positive": (
            aggregate_metrics["net_expectancy_per_1usdt_notional"] is not None
            and aggregate_metrics["net_expectancy_per_1usdt_notional"] > 0.0
        ),
        "every_fold_gross_expectancy_positive": all(
            metrics["n"] > 0
            and metrics["gross_sum_normalized_usdt"] / metrics["n"] > 0.0
            for metrics in fold_metrics.values()
        ),
        "every_fold_net_expectancy_positive": all(
            metrics["net_expectancy_per_1usdt_notional"] is not None
            and metrics["net_expectancy_per_1usdt_notional"] > 0.0
            for metrics in fold_metrics.values()
        ),
        "aggregate_profit_factor_gte_1_15": (
            pf == "INF" or (pf is not None and float(pf) >= 1.15)
        ),
        "aggregate_cluster_ci95_lower_positive": (
            aggregate_metrics["net_expectancy_bootstrap_95ci"]["low_95"] is not None
            and aggregate_metrics["net_expectancy_bootstrap_95ci"]["low_95"] > 0.0
        ),
        "aggregate_cost_stress_nonnegative": (
            aggregate_metrics["cost_stress_1_5x_expectancy"] is not None
            and aggregate_metrics["cost_stress_1_5x_expectancy"] >= 0.0
        ),
        "funding_not_constrained": not aggregate["funding_coverage"][
            "funding_coverage_constrained"
        ],
    }
    capacity_pass = all(capacity_checks.values())
    economic_pass = all(economic_checks.values())
    if not capacity_pass:
        verdict = "INSUFFICIENT_CAPACITY"
    elif economic_pass:
        verdict = "PASS_TO_FORWARD_OBSERVATION"
    else:
        verdict = "FALSIFIED_VALIDATION"

    baseline_reports = {
        "NO_TRADE": {
            "n": 0,
            "net_expectancy_per_1usdt_notional": 0.0,
        }
    }
    for name, records in baselines.items():
        baseline_reports[name] = _cohort_report(
            records,
            baseline_exclusions.get(name, []),
        )
    return {
        "folds": fold_reports,
        "aggregate_validation": aggregate,
        "baselines": baseline_reports,
        "capacity_gate": {"pass": capacity_pass, "checks": capacity_checks},
        "economic_gate": {"pass": economic_pass, "checks": economic_checks},
        "verdict": verdict,
        "contract_resolution": {
            "evaluated_outcome_splits": ["A", "B", "C"],
            "capacity_audit_outcomes": "NOT_EVALUATED_NO_SEALED_AUDIT_WINDOW",
            "forward_oos_after_operator_seal": "REQUIRED_FOR_ANY_PROMOTION_CLAIM",
        },
    }

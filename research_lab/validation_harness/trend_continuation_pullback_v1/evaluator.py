from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from . import HARNESS_VERSION, NOT_PROMOTION_ELIGIBLE
from .dataset_manifest import canonical_json_bytes, canonical_sha256, utc_iso


FUNDING_COVERAGE_CONSTRAINED_THRESHOLD = 0.10


def _quantiles(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"p05": None, "p25": None, "p50": None, "p75": None, "p95": None}
    array = np.asarray(values, dtype="float64")
    return {
        "p05": float(np.quantile(array, 0.05)),
        "p25": float(np.quantile(array, 0.25)),
        "p50": float(np.quantile(array, 0.50)),
        "p75": float(np.quantile(array, 0.75)),
        "p95": float(np.quantile(array, 0.95)),
    }


def _bootstrap_mean_ci(values: list[float], seed: int = 1701) -> dict[str, float | None]:
    if not values:
        return {"low_95": None, "high_95": None}
    array = np.asarray(values, dtype="float64")
    if len(array) == 1:
        return {"low_95": float(array[0]), "high_95": float(array[0])}
    rng = np.random.default_rng(seed)
    means = rng.choice(array, size=(10_000, len(array)), replace=True).mean(axis=1)
    return {
        "low_95": float(np.quantile(means, 0.025)),
        "high_95": float(np.quantile(means, 0.975)),
    }


def _cluster_bootstrap_mean_ci(
    records: list[dict[str, Any]],
    values: list[float],
    *,
    seed: int = 1701,
) -> dict[str, Any]:
    if not records:
        return {"low_95": None, "high_95": None, "cluster_unit": "UTC_day", "cluster_count": 0}
    clustered: dict[str, list[float]] = defaultdict(list)
    for record, value in zip(records, values):
        clustered[utc_iso(int(record.get("decision_time", record["entry_time"])))[:10]].append(value)
    cluster_sums = np.asarray(
        [sum(clustered[key]) for key in sorted(clustered)],
        dtype="float64",
    )
    cluster_counts = np.asarray(
        [len(clustered[key]) for key in sorted(clustered)],
        dtype="float64",
    )
    if len(cluster_sums) == 1:
        mean = float(cluster_sums[0] / cluster_counts[0])
        return {
            "low_95": mean,
            "high_95": mean,
            "cluster_unit": "UTC_day",
            "cluster_count": 1,
        }
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(cluster_sums), size=(10_000, len(cluster_sums)))
    means = cluster_sums[draws].sum(axis=1) / cluster_counts[draws].sum(axis=1)
    return {
        "low_95": float(np.quantile(means, 0.025)),
        "high_95": float(np.quantile(means, 0.975)),
        "cluster_unit": "UTC_day",
        "cluster_count": int(len(cluster_sums)),
    }


def _metrics(
    records: list[dict[str, Any]],
    *,
    cluster_bootstrap_utc_day: bool = False,
) -> dict[str, Any]:
    net = [float(record["cost"]["net_usdt"]) for record in records]
    stress = [float(record["cost_stress_1_5x"]["net_usdt"]) for record in records]
    gross = [float(record["cost"]["directional_pnl_usdt"]) for record in records]
    fees = [float(record["cost"]["fee_total_usdt"]) for record in records]
    funding = [float(record["cost"]["funding_usdt"]) for record in records]
    positive = sum(value > 0 for value in net)
    wins = sum(value for value in net if value > 0)
    losses = -sum(value for value in net if value < 0)
    bootstrap_ci = (
        _cluster_bootstrap_mean_ci(records, net)
        if cluster_bootstrap_utc_day
        else _bootstrap_mean_ci(net)
    )
    return {
        "n": len(records),
        "net_sum_normalized_usdt": float(sum(net)),
        "net_expectancy_per_1usdt_notional": float(np.mean(net)) if net else None,
        "net_expectancy_bootstrap_95ci": bootstrap_ci,
        "gross_sum_normalized_usdt": float(sum(gross)),
        "fee_sum_normalized_usdt": float(sum(fees)),
        "funding_sum_normalized_usdt": float(sum(funding)),
        "win_rate": positive / len(net) if net else None,
        "profit_factor": wins / losses if losses > 0 else (None if not wins else "INF"),
        "cost_stress_1_5x_expectancy": float(np.mean(stress)) if stress else None,
        "exit_reasons": dict(Counter(str(record["exit_reason"]) for record in records)),
    }


def _per_group(
    records: list[dict[str, Any]],
    key: str,
    *,
    cluster_bootstrap_utc_day: bool = False,
) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[str(record[key])].append(record)
    return {
        name: _metrics(group, cluster_bootstrap_utc_day=cluster_bootstrap_utc_day)
        for name, group in sorted(grouped.items())
    }


def _concentration(records: list[dict[str, Any]]) -> dict[str, Any]:
    if not records:
        return {"symbol": {}, "day": {}, "regime": {}}
    total_abs = sum(abs(float(record["cost"]["net_usdt"])) for record in records) or 1.0
    buckets: dict[str, Counter[str]] = {
        "symbol": Counter(),
        "day": Counter(),
        "regime": Counter(),
    }
    for record in records:
        weight = abs(float(record["cost"]["net_usdt"]))
        buckets["symbol"][str(record["symbol"])] += weight
        day = utc_iso(int(record["entry_time"]))[:10]
        buckets["day"][day] += weight
        buckets["regime"][str(record["market_regime"])] += weight
    return {
        name: {
            key: value / total_abs
            for key, value in counter.most_common(20)
        }
        for name, counter in buckets.items()
    }


def _first_passage(records: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for level in ("0.5", "1.0", "2.0", "3.0"):
        bars = [
            int(record["first_passage_bar"][level])
            for record in records
            if record["first_passage_bar"].get(level) is not None
        ]
        out[level] = {
            "reached": len(bars),
            "rate": len(bars) / len(records) if records else None,
            "time_bars": _quantiles([float(value) for value in bars]),
        }
    return out


def _random_selector_diagnostic(
    records: list[dict[str, Any]],
    *,
    cluster_bootstrap_utc_day: bool = False,
) -> dict[str, Any]:
    selected = [
        record
        for record in records
        if int(hashlib.sha256(record["opportunity_id"].encode("utf-8")).hexdigest()[:8], 16) % 2 == 0
    ]
    return {
        "method": "deterministic_sha256_half_sample_within_setup_candidates",
        "limitation": "diagnostic only; no pre-setup opportunity pool exists in this first slice",
        **_metrics(selected, cluster_bootstrap_utc_day=cluster_bootstrap_utc_day),
    }


def evaluate(
    records: list[dict[str, Any]],
    exclusions: list[dict[str, Any]],
    *,
    manifest: dict[str, Any],
    thresholds: dict[str, Any],
    leakage_checks: dict[str, Any],
    code_hashes: dict[str, str],
    operator_seal: dict[str, Any],
    started_at: str,
    harness_version: str = HARNESS_VERSION,
    strategy_id: str | None = None,
    cluster_bootstrap_utc_day: bool = False,
) -> dict[str, Any]:
    split_reports: dict[str, Any] = {}
    for split in ("validation", "capacity_audit_only"):
        cohort = [record for record in records if record["split"] == split]
        split_exclusions = [item for item in exclusions if item.get("split") == split]
        funding_excluded = [
            item
            for item in split_exclusions
            if item.get("reason") in {"funding_uncovered", "funding_cadence_unknown"}
        ]
        funding_denominator = len(cohort) + len(funding_excluded)
        exclusion_rate = len(funding_excluded) / funding_denominator if funding_denominator else 0.0
        split_reports[split] = {
            "primary_metrics": _metrics(
                cohort,
                cluster_bootstrap_utc_day=cluster_bootstrap_utc_day,
            ),
            "per_regime": _per_group(
                cohort,
                "market_regime",
                cluster_bootstrap_utc_day=cluster_bootstrap_utc_day,
            ),
            "mfe_r_distribution": _quantiles([float(record["mfe_r"]) for record in cohort]),
            "mae_r_distribution": _quantiles([float(record["mae_r"]) for record in cohort]),
            "mfe_giveback_r_distribution": _quantiles(
                [float(record["mfe_giveback_r"]) for record in cohort]
            ),
            "first_passage_R": _first_passage(cohort),
            "concentration": _concentration(cohort),
            "baselines": {
                "no_trade": {"n": 0, "net_expectancy": 0.0},
                "all_candidate": _metrics(
                    cohort,
                    cluster_bootstrap_utc_day=cluster_bootstrap_utc_day,
                ),
                "random_selector": _random_selector_diagnostic(
                    cohort,
                    cluster_bootstrap_utc_day=cluster_bootstrap_utc_day,
                ),
            },
            "funding_coverage": {
                "included": len(cohort),
                "excluded_count": len(funding_excluded),
                "excluded_rate": exclusion_rate,
                "funding_coverage_constrained": exclusion_rate
                >= FUNDING_COVERAGE_CONSTRAINED_THRESHOLD,
                "constraint_threshold": FUNDING_COVERAGE_CONSTRAINED_THRESHOLD,
                "excluded_by_reason": dict(
                    Counter(str(item.get("reason")) for item in funding_excluded)
                ),
                "excluded_by_symbol": dict(
                    Counter(str(item.get("symbol")) for item in funding_excluded)
                ),
                "excluded_by_cadence": dict(
                    Counter(str(item.get("cadence_hours")) for item in funding_excluded)
                ),
                "excluded_times": [
                    {
                        "opportunity_id": item.get("opportunity_id"),
                        "symbol": item.get("symbol"),
                        "entry_time": item.get("entry_time"),
                        "cadence_hours": item.get("cadence_hours"),
                        "reason": item.get("reason"),
                    }
                    for item in funding_excluded
                ],
            },
            "all_exclusions_by_reason": dict(
                Counter(str(item.get("reason")) for item in split_exclusions)
            ),
        }

    report = {
        "schema_version": "ValidationOnlySignedReportV1",
        "harness_version": harness_version,
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "promotion_eligibility": NOT_PROMOTION_ELIGIBLE,
        "proves_NOT": ["edge", "promotion", "capital_eligibility"],
        "measurement_notional": {
            "normalized_planned_notional_usdt": 1.0,
            "meaning": "scale-free measurement unit; not capital sizing",
        },
        "started_at": started_at,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "operator_seal": operator_seal,
        "dataset_manifest_sha256": manifest["manifest_payload_sha256"],
        "thresholds_sha256": thresholds["threshold_payload_sha256"],
        "code_hashes": code_hashes,
        "leakage_checks": leakage_checks,
        "splits": split_reports,
        "interpretation": (
            "Validation-only output. Positive or negative expectancy does not authorize "
            "promotion, shadow, V4, capital, or live execution."
        ),
    }
    if strategy_id is not None:
        report["strategy_id"] = strategy_id
    if cluster_bootstrap_utc_day:
        report["independence_unit"] = {
            "promotion_opportunity_count": "fixed_24h_nonoverlap_per_symbol",
            "ci_cluster": "UTC_day",
            "same_timestamp_cross_symbol_dependence": "subsumed_by_UTC_day_cluster",
        }
    report["report_payload_sha256"] = canonical_sha256(report)
    return report


def write_signed_report(report_path: Path, report: dict[str, Any]) -> dict[str, Any]:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    report_path.write_text(payload, encoding="utf-8")
    file_sha = hashlib.sha256(report_path.read_bytes()).hexdigest()
    signature = {
        "schema_version": "ValidationReportIntegritySignatureV1",
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "algorithm": "sha256",
        "report_file": report_path.name,
        "report_file_sha256": file_sha,
        "report_payload_sha256": report["report_payload_sha256"],
        "contract_hashes": report["operator_seal"]["actual_contract_hashes"],
        "code_hashes": report["code_hashes"],
        "signed_at": datetime.now(timezone.utc).isoformat(),
        "signature_scope": "tamper-evident offline measurement artifact; not identity PKI",
    }
    signature["signature_payload_sha256"] = canonical_sha256(signature)
    signature_path = report_path.with_suffix(".sig.json")
    signature_path.write_text(
        json.dumps(signature, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return signature

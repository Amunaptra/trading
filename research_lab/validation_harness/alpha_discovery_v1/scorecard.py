from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import HARNESS_VERSION, NOT_PROMOTION_ELIGIBLE
from .dataset_panel import canonical_sha256
from .metrics_core import concentration, economic_metrics


MIN_TOP1_COUNT = {"15m": 200, "1h": 100, "4h": 40}


def _maximum_share(values: dict[str, float]) -> float:
    return max(values.values(), default=0.0)


def evaluate_hypothesis(
    *,
    family: str,
    timeframe: str,
    ic: dict[str, Any],
    q_value: float,
    fold_ic_means: dict[str, float | None],
    top1_records: list[dict[str, Any]],
    raw_density: dict[str, Any],
    funding_coverage: dict[str, Any],
) -> dict[str, Any]:
    metrics = economic_metrics(top1_records)
    shares = concentration(top1_records)
    positive_folds = sum(
        value is not None and float(value) > 0.0
        for value in fold_ic_means.values()
    )
    regimes = {
        str(record["market_regime"])
        for record in top1_records
        if record.get("market_regime") not in {None, "", "warmup_undefined"}
    }
    days = {str(record["utc_day"]) for record in top1_records}
    gate_a_checks = {
        "mean_ic_gte_0_03": ic.get("mean") is not None
        and float(ic["mean"]) >= 0.03,
        "newey_west_t_gte_3": ic.get("t_stat") is not None
        and float(ic["t_stat"]) >= 3.0,
        "bh_q_lte_0_10": float(q_value) <= 0.10,
        "positive_in_two_of_three_folds": positive_folds >= 2,
        "positive_in_60pct_utc_weeks": (
            ic.get("positive_utc_week_fraction") is not None
            and float(ic["positive_utc_week_fraction"]) >= 0.60
        ),
    }
    gate_b_checks = {
        "minimum_top1_count": len(top1_records) >= MIN_TOP1_COUNT[timeframe],
        "minimum_20_utc_days": len(days) >= 20,
        "minimum_three_regimes": len(regimes) >= 3,
        "symbol_abs_net_share_lte_20pct": (
            _maximum_share(shares["symbol"]) <= 0.20
        ),
        "regime_abs_net_share_lte_60pct": (
            _maximum_share(shares["regime"]) <= 0.60
        ),
        "week_abs_net_share_lte_35pct": (
            _maximum_share(shares["utc_week"]) <= 0.35
        ),
    }
    ci = metrics["net_expectancy_cluster_95ci"]
    profit_factor = metrics["profit_factor"]
    gate_c_checks = {
        "gross_expectancy_positive": (
            metrics["n"] > 0
            and float(metrics["gross_sum_normalized_usdt"]) / metrics["n"] > 0.0
        ),
        "net_expectancy_positive": (
            metrics["net_expectancy_per_1usdt_notional"] is not None
            and float(metrics["net_expectancy_per_1usdt_notional"]) > 0.0
        ),
        "cluster_ci_lower_positive": (
            ci["low_95"] is not None and float(ci["low_95"]) > 0.0
        ),
        "profit_factor_gte_1_15": (
            profit_factor == "INF"
            or (
                profit_factor is not None
                and float(profit_factor) >= 1.15
            )
        ),
        "stress_expectancy_nonnegative": (
            metrics["cost_stress_1_5x_expectancy"] is not None
            and float(metrics["cost_stress_1_5x_expectancy"]) >= 0.0
        ),
        "funding_not_constrained": not bool(
            funding_coverage.get("funding_coverage_constrained", True)
        ),
        "not_carried_by_symbol_week_regime": (
            gate_b_checks["symbol_abs_net_share_lte_20pct"]
            and gate_b_checks["regime_abs_net_share_lte_60pct"]
            and gate_b_checks["week_abs_net_share_lte_35pct"]
        ),
    }
    gate_a = all(gate_a_checks.values())
    gate_b = all(gate_b_checks.values())
    gate_c = all(gate_c_checks.values())
    return {
        "hypothesis_key": f"{family}::{timeframe}",
        "family": family,
        "timeframe": timeframe,
        "ic": {**ic, "bh_q": float(q_value), "fold_means": fold_ic_means},
        "raw_candidate_density": raw_density,
        "top1_metrics": metrics,
        "top1_concentration": shares,
        "capacity": {
            "independent_top1_count": len(top1_records),
            "independent_utc_days": len(days),
            "market_regimes": sorted(regimes),
        },
        "funding_coverage": funding_coverage,
        "gate_A": {"pass": gate_a, "checks": gate_a_checks},
        "gate_B": {"pass": gate_b, "checks": gate_b_checks},
        "gate_C": {"pass": gate_c, "checks": gate_c_checks},
        "verdict": (
            "PASS_TO_FORWARD_OBSERVATION"
            if gate_a and gate_b and gate_c
            else "HARD_STOP_PLATFORM_FLOOR"
        ),
    }


def build_signed_scorecard(
    *,
    scoring_contract_sha256: str,
    dataset_manifest_sha256: str,
    regime_thresholds_sha256: str,
    code_hashes: dict[str, str],
    hypotheses: list[dict[str, Any]],
    exclusions: dict[str, Any],
) -> dict[str, Any]:
    ordered = sorted(hypotheses, key=lambda item: item["hypothesis_key"])
    passing = [
        item["hypothesis_key"]
        for item in ordered
        if item["verdict"] == "PASS_TO_FORWARD_OBSERVATION"
    ]
    recalculation_payload = {
        "schema_version": "AlphaDiscoveryStage1RecalculationPayloadV1",
        "harness_version": HARNESS_VERSION,
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "scoring_contract_sha256": scoring_contract_sha256,
        "dataset_manifest_sha256": dataset_manifest_sha256,
        "regime_thresholds_sha256": regime_thresholds_sha256,
        "code_hashes": code_hashes,
        "hypotheses": ordered,
        "exclusions": exclusions,
        "overall_verdict": (
            "PASS_TO_FORWARD_OBSERVATION"
            if passing
            else "HARD_STOP_PLATFORM_FLOOR"
        ),
        "passing_hypotheses": passing,
    }
    return {
        **recalculation_payload,
        "schema_version": "AlphaDiscoveryStage1SignedScorecardV1",
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "promotion_eligibility": NOT_PROMOTION_ELIGIBLE,
        "proves_NOT": [
            "edge",
            "promotion",
            "capital_eligibility",
            "live_readiness",
        ],
        "recalculation_payload_sha256": canonical_sha256(recalculation_payload),
    }


def write_scorecard(
    output_dir: Path,
    report: dict[str, Any],
    recalculation_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "stage1_scorecard.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    recalc_path = output_dir / "stage1_recalculation_input.jsonl"
    with recalc_path.open("w", encoding="utf-8") as handle:
        for row in sorted(
            recalculation_rows,
            key=lambda item: (
                item["hypothesis_key"],
                item["decision_time"],
                item["symbol"],
            ),
        ):
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
    signature = {
        "schema_version": "AlphaDiscoveryStage1IntegritySignatureV1",
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "report_file_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest(),
        "recalculation_file_sha256": hashlib.sha256(
            recalc_path.read_bytes()
        ).hexdigest(),
        "recalculation_payload_sha256": report[
            "recalculation_payload_sha256"
        ],
        "scoring_contract_sha256": report["scoring_contract_sha256"],
        "signature_scope": "offline tamper evidence; not identity PKI",
    }
    signature["signature_payload_sha256"] = canonical_sha256(signature)
    (output_dir / "stage1_scorecard.sig.json").write_text(
        json.dumps(signature, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return signature

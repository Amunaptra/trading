"""Canonical-protocol correction for B4 before any confirmatory outcome read."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from .spec_b4 import build_spec as build_v1_spec

STRATEGY_ID = "simple_indicator_benchmark_long_range_shock_reversion_b4_v2"
HYPOTHESIS_ID = "HYP-RSR-LONG-0001-V1"
COST_MODEL_V1_SHA256 = "27c971b8dafff3580082eab0a89c1cf5f4bd84f888c266c58167b36e09d81359"
PARENT_LONG_CAMPAIGNS = 148
PARENT_DEVELOPMENT_DAYS = 328
VALIDATION_DAYS = 109
EXPECTED_VALIDATION_CAMPAIGNS = PARENT_LONG_CAMPAIGNS * VALIDATION_DAYS / PARENT_DEVELOPMENT_DAYS
POISSON_P_GE_100 = 1.3733362626432437e-10
POISSON_P_GE_150 = 6.697128116363454e-31


def build_spec() -> dict[str, Any]:
    spec = build_v1_spec()
    spec.pop("spec_payload_sha256")
    spec.update(
        {
            "schema_version": "SimpleIndicatorBenchmarkConfirmatorySpecV2",
            "strategy_id": STRATEGY_ID,
            "hypothesis_id": HYPOTHESIS_ID,
            "status": "B4_PREREGISTERED_CONFIRMATORY_CAPACITY_BLOCKED",
            "supersedes": {
                "strategy_id": "simple_indicator_benchmark_long_range_shock_reversion_b4_v1",
                "hypothesis_id": "HYP-RSR-LONG-0001-V0",
                "reason": "PRE_OUTCOME_CANONICAL_RESEARCH_PROTOCOL_CONFORMANCE_CORRECTION",
                "v1_validation_read": False,
                "v1_holdout_read": False,
                "v1_outcome_observed": False,
            },
        }
    )
    spec["cost_model"] = {
        "primary": "CostModelV1_conservative",
        "contract_path": "docs/arch/contracts/CostModelV1.yaml",
        "contract_sha256": COST_MODEL_V1_SHA256,
        "base": "5bp fee + 3bp spread bound + 5bp slippage bound per side; signed PIT funding",
        "stress": "fee+spread+slippage 1.5x; signed PIT funding",
        "funding_coverage_required": "100% of expected per-symbol PIT schedule",
        "diagnostic_only": ["componentized CostModelV2", "legacy flat 26bp/39bp"],
    }
    spec["portfolio_accounting"] = {
        "capital_model": "ten fixed equal capital slots; one 10% slot per core-10 symbol",
        "idle_cash_redistribution": False,
        "same_symbol_concurrency": 1,
        "daily_equity": "UTC daily marked-to-market with execution costs and funding",
        "purpose": "canonical Sharpe/drawdown/month contribution metrics; not a new entry rule",
    }
    spec["validation_gate"] = {
        "partition": "VALIDATION",
        "single_champion_single_run": True,
        "minimum_completed_episodes": 150,
        "minimum_independent_7day_blocks": 8,
        "mean_net_base_bps": ">= 5.0 (B4 stricter economic hurdle; canonical minimum is >0)",
        "mean_net_stress_bps": ">= 0",
        "block_bootstrap": {
            "method": "whole-market 7-calendar-day blocks anchored at Validation start",
            "resamples": 10000,
            "seed": 1701,
            "confidence": 0.95,
            "lower_bound": "> 0 (B4 post-selection penalty; canonical minimum is 90%)",
        },
        "daily_net_sharpe_sqrt365": ">= 0.50",
        "max_drawdown": "<= 0.20",
        "positive_calendar_month_share": ">= 0.60",
        "maximum_single_symbol_net_pnl_share": "<= 0.25",
        "causality_audit": "PASS",
        "funding_coverage": "PASS",
        "result_if_capacity_missing": "B4_VALIDATION_INCONCLUSIVE_LOW_N",
        "result_if_any_performance_gate_fails": "B4_VALIDATION_FAIL_RETIRED",
        "pass_result": "B4_VALIDATION_PASS",
    }
    spec["holdout_gate_frozen_before_validation"] = {
        "partition": "UNTOUCHED_HOLDOUT",
        "validation_must_pass_independently_first": True,
        "minimum_completed_episodes": 150,
        "minimum_independent_7day_blocks": 8,
        "holdout_mean_net_base_bps": "> 0",
        "validation_plus_holdout_95pct_block_bootstrap_lower": "> 0",
        "holdout_daily_net_sharpe_sqrt365": "> 0",
        "combined_oos_daily_net_sharpe_sqrt365": ">= 0.75",
        "combined_oos_mean_net_stress_bps": ">= 0",
        "combined_oos_max_drawdown": "<= 0.15",
        "maximum_single_symbol_combined_oos_pnl_share": "<= 0.20",
        "maximum_single_month_combined_oos_pnl_share": "<= 0.30",
        "break_even_round_trip_cost": ">= 1.5 * modeled base round-trip cost",
        "result_if_capacity_missing": "B4_HOLDOUT_INCONCLUSIVE_WAIT_FOR_NEW_DATA",
        "failure_result": "B4_HOLDOUT_FAIL_RETIRED",
        "pass_result": "B4_HOLDOUT_PASS_RESEARCH_APPROVED_FOR_DEMO_ONLY",
    }
    spec["required_reporting"] = {
        "completed episodes": True,
        "gross_net_base_net_stress_expectancy_and_block_ci": True,
        "daily_marked_to_market_sharpe_sortino": True,
        "max_drawdown_hit_rate_average_win_loss_payoff_profit_factor": True,
        "daily_monthly_annualized_turnover": True,
        "mfe_mae_time_to_extremes_holding_time": True,
        "break_even_transaction_cost": True,
        "symbol_month_side_fold_contribution": True,
        "parameter_neighborhood": "NOT_APPLICABLE_NO_PARAMETER_TRIAL_ALLOWED; report explicitly",
    }
    spec["preopen_capacity_assessment"] = {
        "source": "sealed B3 Development LONG side decomposition only; no Validation feature or outcome read",
        "parent_long_completed_campaigns": PARENT_LONG_CAMPAIGNS,
        "parent_development_days": PARENT_DEVELOPMENT_DAYS,
        "observed_campaigns_per_day": PARENT_LONG_CAMPAIGNS / PARENT_DEVELOPMENT_DAYS,
        "validation_days": VALIDATION_DAYS,
        "expected_validation_campaigns_if_rate_stable": EXPECTED_VALIDATION_CAMPAIGNS,
        "poisson_reference_probability_ge_100": POISSON_P_GE_100,
        "poisson_reference_probability_ge_150": POISSON_P_GE_150,
        "decision": "DO_NOT_OPEN_CURRENT_VALIDATION_INCONCLUSIVE_NEAR_CERTAIN",
        "validation_read": False,
        "holdout_read": False,
        "next_allowed_paths": [
            "wait for/acquire a separately sealed longer unseen OOS window",
            "retire B4 capacity path and preregister an orthogonal higher-frequency mechanism",
        ],
    }
    spec["partitions"]["validation"]["b4_access"] = "CLOSED_PREOPEN_CAPACITY_BLOCK"
    spec["partitions"]["holdout"]["b4_access"] = "UNTOUCHED_CLOSED"
    spec["failure_policy"]["capacity_preopen"] = (
        "do not consume a one-shot confirmatory partition when parent-rate evidence makes the "
        "minimum episode gate practically unreachable"
    )
    canonical = json.dumps(
        spec, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    spec["spec_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return spec


def main() -> int:
    parser = argparse.ArgumentParser(description="Seal B4 V2 canonical confirmatory protocol correction")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = build_spec()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "spec_payload_sha256": spec["spec_payload_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

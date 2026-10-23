"""Preregistration for the B4 LONG-only RSR confirmatory hypothesis.

B4 is generated post hoc from B3's sealed Development side decomposition.
It therefore has no Development decision path: untouched Validation is its
first possible confirmatory sample, and this module itself opens no partition.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from .partitions import partition_plan
from .spec_b1 import CORE_10_SYMBOLS
from .spec_b3 import (
    ADX_CONTEXT_MAX_EXCLUSIVE,
    ATR_STOP_MULTIPLIER,
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    EXTREME_THRESHOLD,
    HYPOTHESIS_ID as PARENT_HYPOTHESIS_ID,
    LOOKBACK_RETURNS,
    MAX_HOLD_BARS,
    POPULATION_DDOF,
    RSR_METRIC_VERSION,
    STRATEGY_ID as PARENT_STRATEGY_ID,
)

STRATEGY_ID = "simple_indicator_benchmark_long_range_shock_reversion_b4_v1"
HYPOTHESIS_ID = "HYP-RSR-LONG-0001-V0"
PARENT_SPEC_PAYLOAD_SHA256 = "4da5f53e87c55c568896284b4e2a20dfa04ecb142c8884592392a888f0091c00"
PARENT_RESULT_FILE_SHA256 = "0e97a8c4d3bdde1858a0d7c133d797bb7b186802f68f1a703655b6d0c5747ec5"
MINIMUM_COMPLETED_CAMPAIGNS = 100
MINIMUM_SYMBOLS_WITH_FIVE = 6
BOOTSTRAP_CONFIDENCE = 0.95
MAX_POSITIVE_SYMBOL_SHARE = 0.35


def _confirmatory_gate(partition: str) -> dict[str, Any]:
    return {
        "partition": partition,
        "decision_variant": "RSR_LONG_CONFIRMATORY",
        "minimum_completed_campaigns": MINIMUM_COMPLETED_CAMPAIGNS,
        "coverage": f"at least {MINIMUM_SYMBOLS_WITH_FIVE} fixed core-10 symbols each with at least 5 completed campaigns",
        "gross_mean_bps": "> 0",
        "base_mean_bps": ">= 5.0",
        "stress_mean_bps": ">= 0",
        "legacy_26_mean_bps": ">= 0",
        "bootstrap": {
            "method": "whole 7-calendar-day blocks anchored at partition start",
            "resamples": BOOTSTRAP_RESAMPLES,
            "seed": BOOTSTRAP_SEED,
            "confidence": BOOTSTRAP_CONFIDENCE,
            "base_expectancy_ci_lower_bound": "> 0",
        },
        "concentration": {
            "method": "positive BASE contribution share by symbol",
            "maximum_positive_symbol_share": f"<= {MAX_POSITIVE_SYMBOL_SHARE}",
        },
        "all_gates_required": True,
        "low_n_is_inconclusive_not_pass_or_fail": True,
    }


def build_spec() -> dict[str, Any]:
    plan = partition_plan()
    spec: dict[str, Any] = {
        "schema_version": "SimpleIndicatorBenchmarkConfirmatorySpecV1",
        "lab": "simple_indicator_benchmark_lab",
        "strategy_id": STRATEGY_ID,
        "hypothesis_id": HYPOTHESIS_ID,
        "status": "B4_PREREGISTERED_CONFIRMATORY_ONLY",
        "runtime_authority": "NONE",
        "promotion_eligible": False,
        "hypothesis_origin": "POST_HOC_FROM_B3_DEVELOPMENT_SIDE_DECOMPOSITION",
        "parent": {
            "hypothesis_id": PARENT_HYPOTHESIS_ID,
            "strategy_id": PARENT_STRATEGY_ID,
            "result": "B3_RANGE_DEVELOPMENT_FAIL",
            "spec_payload_sha256": PARENT_SPEC_PAYLOAD_SHA256,
            "result_file_sha256": PARENT_RESULT_FILE_SHA256,
            "selected_observation": "LONG_SIDE_POSITIVE_COST_ADJUSTED_EXPECTANCY",
            "development_evidence_role": "HYPOTHESIS_GENERATION_ONLY",
            "cannot_rescue_or_mutate_parent": True,
        },
        "outcome_integrity": {
            "parent_development_outcomes_observed_before_b4_seal": True,
            "b4_validation_outcomes_observed_before_seal": False,
            "b4_holdout_outcomes_observed_before_seal": False,
            "first_confirmatory_partition": "VALIDATION",
            "no_b4_development_pass_or_runner": True,
            "validation_read_at_registration": False,
            "holdout_read_at_registration": False,
        },
        "economic_thesis": (
            "Negative extreme displacement under a pre-shock low-trend state exhibits "
            "short-horizon positive reversal expectancy; liquidation, OI and order-flow "
            "mechanisms are not claimed by this OHLCV test"
        ),
        "inheritance": {
            "mode": "B3_RSR_MECHANICS_EXACTLY_PLUS_LONG_ONLY",
            "only_new_degree_of_freedom": "direction=LONG_ONLY",
            "metric": {
                "feature_id": "rsr.signed_return_sigma_1h_168",
                "metric_version": RSR_METRIC_VERSION,
                "owner": "benchmark:B3_RSR_V0",
                "consumption": "reuse parent transform; B4 is a descendant, not an independent shared-feature consumer",
                "canonical_feature_engine_promotion": False,
            },
            "frozen_values": {
                "lookback_returns": LOOKBACK_RETURNS,
                "population_ddof": POPULATION_DDOF,
                "extreme_threshold": EXTREME_THRESHOLD,
                "event_direction": "negative shock only; metric <= -3.0",
                "adx14_t_minus_1_max_exclusive": ADX_CONTEXT_MAX_EXCLUSIVE,
                "entry": "immediately following 1h bar open",
                "target": "pre-shock close C_(t-1)",
                "atr14_stop_multiplier": ATR_STOP_MULTIPLIER,
                "maximum_held_closed_bars": MAX_HOLD_BARS,
                "same_bar_ordering": "ADVERSE_FIRST",
                "barrier_fill": "exact target/stop barrier",
                "overlap": "one campaign per symbol; ignore new eligible events while open",
                "notional": "1x; leverage excluded",
            },
        },
        "variant": {
            "variant_id": "RSR_LONG_CONFIRMATORY",
            "side": "LONG_ONLY",
            "eligibility": "metric <= -3.0 AND canonical ADX14_(t-1) < 20.0",
        },
        "cost_model": {
            "unchanged_from_b3": True,
            "required_views": [
                "gross",
                "cost_model_v2_base",
                "cost_model_v2_stress",
                "legacy_26bp_round_trip",
                "legacy_39bp_round_trip",
                "break_even_round_trip_bps",
            ],
        },
        "partitions": {
            "development": {
                **plan["development"],
                "b4_role": "PARENT_HYPOTHESIS_GENERATION_ONLY_ALREADY_OBSERVED",
                "b4_access": "PROHIBITED",
            },
            "validation": {
                **plan["validation"],
                "b4_role": "FIRST_CONFIRMATORY_SAMPLE",
                "b4_access": "CLOSED_UNTIL_EXPLICIT_USER_ACTION",
                "read_limit": "ONE_SHOT",
            },
            "holdout": {
                **plan["holdout"],
                "b4_role": "REPLICATION_ONLY_AFTER_VALIDATION_PASS",
                "b4_access": "UNTOUCHED_CLOSED_UNTIL_SEPARATE_USER_ACTION",
                "read_limit": "ONE_SHOT",
            },
            "reused_from": plan["reused_from"],
        },
        "validation_gate": {
            **_confirmatory_gate("VALIDATION"),
            "pass_result": "B4_VALIDATION_PASS",
            "failure_result": "B4_VALIDATION_FAIL_RETIRED",
            "low_n_result": "B4_VALIDATION_INCONCLUSIVE_LOW_N",
            "read_exactly_once": True,
        },
        "holdout_gate_frozen_before_validation": {
            **_confirmatory_gate("HOLDOUT"),
            "pass_result": "B4_HOLDOUT_PASS_RESEARCH_CONFIRMED_NOT_DEPLOYMENT_AUTHORIZED",
            "failure_result": "B4_HOLDOUT_FAIL_RETIRED",
            "low_n_result": "B4_HOLDOUT_INCONCLUSIVE_LOW_N",
            "read_exactly_once": True,
            "validation_must_pass_independently_first": True,
        },
        "immutable_after_seal": [
            "direction",
            "lookback",
            "event threshold",
            "ADX condition",
            "entry",
            "target",
            "ATR multiplier",
            "holding horizon",
            "same-bar ordering",
            "overlap rule",
            "cost model",
            "fixed core-10 universe",
            "Validation and Holdout gates",
        ],
        "failure_policy": {
            "validation_any_gate_fail": "retire B4 and the directional RSR descendant; do not add filters or retune",
            "outcome_affecting_bug_after_validation": "Validation loses confirmatory status; corrected version requires new unseen data",
            "reporting_only_bug": "prove outcome hashes unchanged before continuing",
            "validation_pass": "permits Holdout consideration only; no runtime, execution, capital or deployment authority",
        },
        "excluded": [
            "B4 Development run",
            "threshold or exit tuning",
            "symbol/month/regime exclusion after outcomes",
            "RSI, volume, BTC, OI, liquidation or order-flow filters",
            "Validation access during preregistration",
            "Holdout access before separate authorization",
            "V4, Collector, allocator, service, exchange or capital changes",
        ],
        "universe": {
            "symbols": list(CORE_10_SYMBOLS),
            "label": "FIXED_CURRENT_ARCHIVE_CORE_10_NOT_SURVIVORSHIP_FREE",
        },
    }
    canonical = json.dumps(
        spec, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    spec["spec_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return spec


def main() -> int:
    parser = argparse.ArgumentParser(description="Seal B4 LONG RSR confirmatory specification")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = build_spec()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "spec_payload_sha256": spec["spec_payload_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Frozen preregistration for B3 Range Shock Reversion V0.

This module defines and seals the research-only hypothesis before any
Development outcome is read.  It has no runtime, execution or promotion
authority.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from .partitions import partition_plan
from .spec_b1 import CORE_10_SYMBOLS

STRATEGY_ID = "simple_indicator_benchmark_range_shock_reversion_b3_v1"
HYPOTHESIS_ID = "HYP-RSR-0001-V0"
RSR_METRIC_VERSION = "rsr_signed_return_sigma_1h_168_v1"
LOOKBACK_RETURNS = 168
POPULATION_DDOF = 0
EXTREME_THRESHOLD = 3.0
ADX_PERIOD = 14
ADX_CONTEXT_MAX_EXCLUSIVE = 20.0
ATR_PERIOD = 14
ATR_STOP_MULTIPLIER = 1.5
MAX_HOLD_BARS = 12
MINIMUM_CLOSED_BARS = 170
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 1701


def build_spec() -> dict[str, Any]:
    spec: dict[str, Any] = {
        "schema_version": "SimpleIndicatorBenchmarkSpecV1",
        "lab": "simple_indicator_benchmark_lab",
        "strategy_id": STRATEGY_ID,
        "hypothesis_id": HYPOTHESIS_ID,
        "status": "PREREGISTERED_NOT_YET_MEASURED",
        "runtime_authority": "NONE",
        "promotion_eligible": False,
        "outcomes_observed_before_seal": False,
        "timeframe": "1h_closed",
        "feature_ownership": {
            "canonical_inputs": {
                "owner": "Shared Causal Feature Engine V1",
                "consume_unmodified": [
                    "ret.log.1h.1",
                    "indicator.adx.1h.14",
                    "vol.atr.1h.14",
                    "shock.return_z.1h",
                    "shock.range_ratio.1h",
                    "shock.state",
                ],
                "local_recomputation_prohibited": ["ADX14", "ATR14", "canonical shock.*"],
            },
            "hypothesis_metric": {
                "feature_id": "rsr.signed_return_sigma_1h_168",
                "event_id": "rsr.extreme_event",
                "owner": "benchmark:B3_RSR_V0",
                "scope": "research_only",
                "reusable_shared_feature": False,
                "metric_version": RSR_METRIC_VERSION,
                "source_ret_feature_version_required": True,
                "provenance_required": [
                    "rsr_metric_version",
                    "source_ret_feature_version",
                    "lookback",
                    "ddof",
                    "computed_at",
                    "decision_bar_close",
                ],
                "promotion_rule": (
                    "if two or more independent consumers require this measurement, promote a new "
                    "versioned capability to the Shared Feature Engine; do not reuse rsr.* as canonical"
                ),
            },
        },
        "event_metric": {
            "return": "r_t = ln(C_t / C_(t-1)) on the closed decision bar",
            "reference_window": "r_(t-168) through r_(t-1); current r_t is excluded",
            "lookback_returns": LOOKBACK_RETURNS,
            "dispersion": "population standard deviation of the reference returns",
            "ddof": POPULATION_DDOF,
            "formula": "rsr.signed_return_sigma_1h_168 = r_t / sigma_previous_168",
            "not_a_zscore": True,
            "invalid_if": "sigma_previous_168 <= 1e-12 or any required value is unavailable/stale",
            "extreme_event": "abs(rsr.signed_return_sigma_1h_168) >= 3.0",
            "threshold": EXTREME_THRESHOLD,
            "causality": "future-bar perturbation must produce zero mutation",
        },
        "warmup": {
            "minimum_consecutive_closed_1h_bars": MINIMUM_CLOSED_BARS,
            "canonical_adx14_valid_required": True,
            "canonical_atr14_valid_required": True,
            "missing_or_stale": "eligible=false; no forward-fill or neutral substitution",
        },
        "signal": {
            "long": "rsr.signed_return_sigma_1h_168 <= -3.0",
            "short": "rsr.signed_return_sigma_1h_168 >= +3.0",
            "primary_context": "canonical ADX14_(t-1) < 20.0",
            "context_semantics": (
                "preregistered B3 hypothesis condition only; not a proven global/live router truth"
            ),
            "canonical_shock_veto": False,
            "canonical_shock_overlap_telemetry": [
                "canonical_shock_state_at_event",
                "canonical_shock_return_z",
                "canonical_shock_range_ratio",
            ],
        },
        "entry": {
            "reference": "open of the 1h bar immediately after the closed decision bar",
            "never_signal_bar_close": True,
            "target_reached_before_entry": {
                "long": "entry_price >= C_(t-1)",
                "short": "entry_price <= C_(t-1)",
                "result": "TARGET_REACHED_BEFORE_ENTRY; no campaign",
            },
        },
        "risk": {
            "target": "C_(t-1), the pre-shock close known at decision time",
            "stop": "entry +/- decision-bar canonical ATR14 * 1.5; fixed at entry",
            "atr_stop_multiplier": ATR_STOP_MULTIPLIER,
            "max_hold_closed_bars": MAX_HOLD_BARS,
            "time_exit": "after 12 held closed 1h bars, exit at the immediately following bar open",
        },
        "exits": {
            "position_model": "single full-size exit; no partial take-profits",
            "allowed": ["TARGET", "PROTECTIVE_STOP", "TIME_EXIT", "FORCED_END_OF_DATA_CLOSE"],
            "opposite_signal_exit": False,
            "same_bar_target_vs_stop_rule": "ADVERSE_FIRST; protective stop wins",
            "barrier_fill_rule": (
                "exact target/stop barrier, consistent with B1/B2; no favorable B3-only gap rule; "
                "reported as an OHLC benchmark model limitation"
            ),
            "forced_end_of_data_close": "last available bar close with explicit reason",
        },
        "position": {
            "one_campaign_per_symbol": True,
            "no_overlapping_campaign_same_symbol": True,
            "new_events_ignored_while_campaign_open": True,
            "pyramiding": False,
            "cooldown_bars": 0,
            "cross_symbol_concurrency_allowed": True,
        },
        "variants": [
            {
                "variant_id": "RSR_CONTEXT_PRIMARY",
                "report_label": "B3-RANGE",
                "role": "PRIMARY",
                "eligibility": "extreme event AND canonical ADX14_(t-1) < 20.0",
                "may_issue_development_decision": True,
            },
            {
                "variant_id": "RSR_RAW_DIAGNOSTIC",
                "report_label": "B3-RAW",
                "role": "DIAGNOSTIC_ONLY",
                "eligibility": "extreme event only",
                "may_issue_development_decision": False,
                "prohibitions": [
                    "cannot PASS",
                    "cannot promote or open Validation",
                    "cannot become champion",
                    "cannot replace primary after outcomes",
                ],
            },
        ],
        "development_gate": {
            "decision_variant": "RSR_CONTEXT_PRIMARY",
            "minimum_completed_campaigns": 100,
            "coverage": "at least 6 core-10 symbols each with at least 5 completed campaigns",
            "gross_mean_bps": "> 0",
            "base_mean_bps": ">= 5.0",
            "stress_mean_bps": ">= 0",
            "legacy_26_mean_bps": ">= 0",
            "uncertainty": (
                "10,000-resample 7-calendar-day whole-portfolio block bootstrap, blocks anchored "
                "at Development start, deterministic seed 1701; 90% BASE expectancy CI lower bound > 0"
            ),
            "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
            "bootstrap_seed": BOOTSTRAP_SEED,
            "bootstrap_block_anchor": "Development start_inclusive",
            "concentration": (
                "sum BASE net bps by symbol; clip negative symbol totals to zero; maximum positive "
                "symbol total / sum of positive symbol totals must be <=0.35"
            ),
            "side_rule": "report SIDE_DEPENDENT when applicable; no post-outcome side removal",
            "low_n_result": "B3_RANGE_INCONCLUSIVE_LOW_N; thresholds remain frozen",
            "failure_result": "B3_RANGE_DEVELOPMENT_FAIL; Validation remains closed",
            "pass_result": "B3_RANGE_DEVELOPMENT_PASS",
        },
        "required_reporting": {
            "views": [
                "gross",
                "cost_model_v2_base",
                "cost_model_v2_stress",
                "legacy_26bp_round_trip",
                "legacy_39bp_round_trip",
                "break_even_round_trip_bps",
            ],
            "decomposition": "ALL/LONG/SHORT for both variants",
            "canonical_shock_overlap": True,
        },
        "frozen_engineering_choices_not_published_optima": {
            "event_sigma_multiple": 3.0,
            "adx_context_max_exclusive": 20.0,
            "atr_stop_multiplier": 1.5,
            "max_hold_hours": 12,
        },
        "explicit_non_duplication": (
            "Retired RangeReversionV0 required RANGING+NORMAL, EMA48/ATR extension, RSI recovery "
            "and structural boundaries. B3 is a new discrete extreme-displacement hypothesis with "
            "no RSI/EMA recovery, volatility-state gate or structure gate."
        ),
        "excluded_this_phase": [
            "parameter_grid_search",
            "post_outcome_threshold_change",
            "post_outcome_side_or_symbol_or_month_exclusion",
            "RSI_or_EMA_or_volume_or_structure_confirmation",
            "canonical_shock_as_eligibility_veto",
            "leverage_optimization",
            "other_timeframes",
            "Validation_or_Holdout_access",
        ],
        "notional_normalization": "1x notional; leverage excluded",
        "universe": {
            "symbols": list(CORE_10_SYMBOLS),
            "label": "FIXED_CURRENT_ARCHIVE_CORE_10_NOT_SURVIVORSHIP_FREE",
            "source": "research_lab/alpha_program_v1/acquire_official_funding.py::DEFAULT_SYMBOLS",
        },
        "data_source": {
            "kline_root": "data_lake/raw/binance_um/monthly/klines/<SYMBOL>/1h/<SYMBOL>-1h-<YYYY-MM>.zip",
            "funding_root": "data_lake/raw/binance_um/monthly/fundingRate/<SYMBOL>/<SYMBOL>-fundingRate-<YYYY-MM>.zip",
            "loader": "research_lab/alpha_program_v1/historical_dataset.py",
            "provenance": "official Binance USD-M futures monthly archives",
        },
        "partitions": partition_plan(),
        "cost_views_required": [
            "gross",
            "cost_model_v2_base",
            "cost_model_v2_stress",
            "legacy_26bp_round_trip",
            "legacy_39bp_round_trip",
            "break_even_round_trip_bps",
        ],
    }
    canonical = json.dumps(
        spec, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    spec["spec_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return spec


def main() -> int:
    parser = argparse.ArgumentParser(description="Seal frozen B3 Range Shock Reversion specification")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = build_spec()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "spec_payload_sha256": spec["spec_payload_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

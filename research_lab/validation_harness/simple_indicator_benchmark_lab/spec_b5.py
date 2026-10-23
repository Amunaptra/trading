"""Frozen B5 conditional LONG RSR champion selected from Development only."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from .partitions import partition_plan
from .spec_b1 import CORE_10_SYMBOLS

STRATEGY_ID = "conditional_long_range_shock_reversion_b5_v1"
HYPOTHESIS_ID = "HYP-RSR-CONDITIONAL-LONG-0001-V0"


def build_spec() -> dict[str, Any]:
    spec: dict[str, Any] = {
        "schema_version": "ConditionalLongRsrConfirmatorySpecV1",
        "strategy_id": STRATEGY_ID,
        "hypothesis_id": HYPOTHESIS_ID,
        "status": "FROZEN_BEFORE_VALIDATION",
        "runtime_authority": "NONE",
        "promotion_eligible": False,
        "origin": {
            "post_hoc_development_discovery": True,
            "surface_trials": 144,
            "bounded_conditional_candidates": 8,
            "development_report": "research_lab/reports/long_rsr_conditional_candidates_v1_20260902.json",
            "selected_development_metrics": {
                "campaigns": 50,
                "mean_base_net_bps": 135.19,
                "mean_stress_net_bps": 126.85,
                "positive_months": "9/11",
                "development_fold_means_base_bps": [96.8, 214.1, 99.2],
            },
        },
        "timeframe": "1h_closed",
        "universe": list(CORE_10_SYMBOLS),
        "indicator": {
            "metric": "rsr.signed_return_sigma_1h_168",
            "rule": "metric <= -3.5",
            "lookback_returns": 168,
            "current_return_excluded_from_reference_sigma": True,
        },
        "regime": {
            "mandatory": "canonical ADX14_(t-1) < 20",
            "conditional_branch": "0 <= pre-shock trend.score < 0.75",
        },
        "exhaustion": {
            "conditional_branch": "decision mom.decay_ratio.24_72 >= 2",
            "branch_logic": "regime conditional branch OR exhaustion conditional branch; mandatory ADX remains binding",
        },
        "strategy": {
            "side": "LONG_ONLY",
            "entry": "next closed-1h bar open",
            "target": "pre-shock close",
            "target_reached_before_entry": "no campaign",
        },
        "risk": {
            "stop": "entry - decision ATR14 * 1.0",
            "maximum_hold_closed_1h_bars": 24,
            "same_bar_order": "ADVERSE_FIRST",
            "overlap": "one campaign per symbol",
        },
        "costs": {
            "base": "5bp commission + 1.5bp spread + 2.5bp slippage per side plus signed PIT funding",
            "stress": "5bp commission + 3bp spread + 5bp slippage per side plus adverse-only PIT funding",
        },
        "partitions": partition_plan(),
        "validation": {
            "read": "ONE_SHOT",
            "outcome_labels": {
                "positive": "BASE > 0 and STRESS > 0",
                "mixed": "gross > 0 but BASE <= 0 or STRESS <= 0",
                "negative": "gross <= 0",
            },
            "sample_semantics": "sample count determines evidence grade, not automatic mechanism failure",
            "no_retuning_from_validation": True,
            "holdout_opened_automatically": False,
        },
        "prohibited": [
            "threshold changes after Validation",
            "symbol/month exclusion after outcomes",
            "Validation-based new indicator or regime branch",
            "V4 or exchange authority from this specification",
        ],
    }
    canonical = json.dumps(spec, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    spec["spec_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return spec


def main() -> int:
    parser = argparse.ArgumentParser(description="Seal B5 before Validation")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = build_spec()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "spec_payload_sha256": spec["spec_payload_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

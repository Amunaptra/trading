"""Development-only runner for frozen B3 Range Shock Reversion V0."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import HARNESS_VERSION, NOT_PROMOTION_ELIGIBLE, RUNTIME_AUTHORITY
from .cost_views import build_cost_views, summarize_cost_views
from .dataset import core_10_symbols, load_symbol_development_bars, load_symbol_development_funding
from .engine_b3 import PRIMARY_VARIANT, RAW_VARIANT, VARIANTS, replay_symbol
from .partitions import partition_plan
from .spec_b3 import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    STRATEGY_ID,
    build_spec,
)


def verify_spec_seal(spec_path: Path) -> dict[str, Any]:
    sealed = json.loads(spec_path.read_text(encoding="utf-8"))
    claimed = sealed["spec_payload_sha256"]
    payload = dict(sealed)
    payload.pop("spec_payload_sha256")
    canonical = json.dumps(
        payload, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    actual = hashlib.sha256(canonical).hexdigest()
    if actual != claimed:
        raise RuntimeError(f"B3 spec seal mismatch: file claims {claimed}, recomputed {actual}")
    fresh = build_spec()
    if fresh != sealed:
        raise RuntimeError("sealed B3 spec no longer matches spec_b3.build_spec()")
    return sealed


def _exit_reason_counts(campaigns: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for campaign in campaigns:
        reason = str(campaign["exit_reason"])
        counts[reason] = counts.get(reason, 0) + 1
    return counts


def _side_summaries(campaigns: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "ALL": summarize_cost_views(campaigns),
        "LONG": summarize_cost_views([c for c in campaigns if c["side"] == "LONG"]),
        "SHORT": summarize_cost_views([c for c in campaigns if c["side"] == "SHORT"]),
    }


def run_variant(root: Path, symbol: str, variant: str) -> dict[str, Any]:
    bars = load_symbol_development_bars(root, symbol, with_market_context_features=True)
    funding = load_symbol_development_funding(root, symbol)
    replay = replay_symbol(symbol, bars, variant=variant)
    for campaign in replay["campaigns"]:
        campaign["cost_views"] = build_cost_views(campaign, funding, bars)
    return replay


def _base_net(campaign: dict[str, Any]) -> float:
    return float(campaign["cost_views"]["cost_model_v2_base"]["net_bps"])


def _seven_day_block_bootstrap(campaigns: list[dict[str, Any]]) -> dict[str, Any]:
    if not campaigns:
        return {"low_90": None, "high_90": None, "valid_resamples": 0}
    plan = partition_plan()["development"]
    start_ms = int(pd.Timestamp(plan["start_inclusive"]).timestamp() * 1000)
    end_ms = int(pd.Timestamp(plan["end_exclusive"]).timestamp() * 1000)
    block_ms = 7 * 24 * 60 * 60 * 1000
    block_count = int(math.ceil((end_ms - start_ms) / block_ms))
    blocks: list[list[float]] = [[] for _ in range(block_count)]
    for campaign in campaigns:
        block_index = min(block_count - 1, max(0, (int(campaign["entry_time"]) - start_ms) // block_ms))
        blocks[int(block_index)].append(_base_net(campaign))

    rng = np.random.default_rng(BOOTSTRAP_SEED)
    means: list[float] = []
    for _ in range(BOOTSTRAP_RESAMPLES):
        chosen = rng.integers(0, block_count, size=block_count)
        values = [value for block_index in chosen for value in blocks[int(block_index)]]
        if values:
            means.append(float(np.mean(values)))
    if not means:
        return {"low_90": None, "high_90": None, "valid_resamples": 0}
    return {
        "method": "whole_7_calendar_day_blocks_anchored_at_development_start",
        "resamples": BOOTSTRAP_RESAMPLES,
        "seed": BOOTSTRAP_SEED,
        "block_count": block_count,
        "valid_resamples": len(means),
        "low_90": float(np.quantile(means, 0.05)),
        "high_90": float(np.quantile(means, 0.95)),
    }


def _symbol_concentration(campaigns: list[dict[str, Any]]) -> dict[str, Any]:
    totals: dict[str, float] = {}
    for campaign in campaigns:
        symbol = str(campaign["symbol"])
        totals[symbol] = totals.get(symbol, 0.0) + _base_net(campaign)
    positive = {symbol: max(0.0, total) for symbol, total in totals.items()}
    denominator = sum(positive.values())
    maximum = max(positive.values(), default=0.0)
    share = maximum / denominator if denominator > 0.0 else None
    return {"base_net_bps_by_symbol": totals, "max_positive_symbol_share": share}


def evaluate_primary(campaigns: list[dict[str, Any]], per_symbol: dict[str, Any]) -> dict[str, Any]:
    summary = summarize_cost_views(campaigns)
    count = len(campaigns)
    symbols_with_five = sum(1 for item in per_symbol.values() if item["campaign_count"] >= 5)
    capacity_ok = count >= 100 and symbols_with_five >= 6
    bootstrap = _seven_day_block_bootstrap(campaigns)
    concentration = _symbol_concentration(campaigns)
    long_base = sum(_base_net(c) for c in campaigns if c["side"] == "LONG")
    short_base = sum(_base_net(c) for c in campaigns if c["side"] == "SHORT")
    combined_base = long_base + short_base
    side_dependent = combined_base > 0.0 and (long_base <= 0.0 or short_base <= 0.0)

    gates = {
        "minimum_100_campaigns": count >= 100,
        "six_symbols_with_five_campaigns": symbols_with_five >= 6,
        "gross_mean_positive": summary.get("mean_gross_bps", float("-inf")) > 0.0,
        "base_mean_at_least_5bp": summary.get("mean_cost_model_v2_base_net_bps", float("-inf")) >= 5.0,
        "stress_mean_nonnegative": summary.get("mean_cost_model_v2_stress_net_bps", float("-inf")) >= 0.0,
        "legacy26_mean_nonnegative": summary.get("mean_legacy_26bp_net_bps", float("-inf")) >= 0.0,
        "bootstrap_90_lower_positive": bootstrap.get("low_90") is not None and bootstrap["low_90"] > 0.0,
        "max_positive_symbol_share_lte_35pct": concentration["max_positive_symbol_share"] is not None
        and concentration["max_positive_symbol_share"] <= 0.35,
    }
    if not capacity_ok:
        decision = "B3_RANGE_INCONCLUSIVE_LOW_N"
    elif all(gates.values()):
        decision = "B3_RANGE_DEVELOPMENT_PASS"
    else:
        decision = "B3_RANGE_DEVELOPMENT_FAIL"
    return {
        "decision": decision,
        "gates": gates,
        "symbols_with_at_least_five_campaigns": symbols_with_five,
        "bootstrap": bootstrap,
        "concentration": concentration,
        "side_totals_base_net_bps": {"LONG": long_base, "SHORT": short_base},
        "flags": ["SIDE_DEPENDENT"] if side_dependent else [],
    }


def build_report(root: Path, spec: dict[str, Any]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for variant in VARIANTS:
        all_campaigns: list[dict[str, Any]] = []
        per_symbol: dict[str, Any] = {}
        event_count = target_before_entry = ignored_overlap = no_next_open = canonical_overlap = 0
        for symbol in core_10_symbols():
            replay = run_variant(root, symbol, variant)
            campaigns = replay["campaigns"]
            all_campaigns.extend(campaigns)
            event_count += int(replay["event_count"])
            canonical_overlap += int(replay["canonical_shock_overlap_event_count"])
            target_before_entry += int(replay["target_reached_before_entry"])
            ignored_overlap += int(replay["ignored_overlap"])
            no_next_open += int(replay["no_next_open"])
            per_symbol[symbol] = {
                "campaign_count": len(campaigns),
                "event_count": replay["event_count"],
                "canonical_shock_overlap_event_count": replay["canonical_shock_overlap_event_count"],
                "target_reached_before_entry": replay["target_reached_before_entry"],
                "ignored_overlap": replay["ignored_overlap"],
                "no_next_open": replay["no_next_open"],
                "exit_reason_counts": _exit_reason_counts(campaigns),
                "cost_summaries": _side_summaries(campaigns),
            }
        results[variant] = {
            "role": "PRIMARY" if variant == PRIMARY_VARIANT else "DIAGNOSTIC_ONLY",
            "event_count": event_count,
            "canonical_shock_overlap_event_count": canonical_overlap,
            "target_reached_before_entry": target_before_entry,
            "ignored_overlap": ignored_overlap,
            "no_next_open": no_next_open,
            "per_symbol": per_symbol,
            "exit_reason_counts": _exit_reason_counts(all_campaigns),
            "cost_summaries": _side_summaries(all_campaigns),
            "campaigns": all_campaigns,
        }

    primary_campaigns = results[PRIMARY_VARIANT]["campaigns"]
    evaluation = evaluate_primary(primary_campaigns, results[PRIMARY_VARIANT]["per_symbol"])
    plan = partition_plan()
    report: dict[str, Any] = {
        "schema_version": "SimpleIndicatorBenchmarkB3DevelopmentReportV1",
        "harness_version": HARNESS_VERSION,
        "runtime_authority": RUNTIME_AUTHORITY,
        "status": "DEVELOPMENT_MEASUREMENT_NOT_PROMOTION_ELIGIBLE",
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "strategy_id": STRATEGY_ID,
        "spec_payload_sha256": spec["spec_payload_sha256"],
        "scope": {
            "partition": "DEVELOPMENT_ONLY",
            "start": plan["development"]["start_inclusive"],
            "end_exclusive": plan["development"]["end_exclusive"],
            "symbols": list(core_10_symbols()),
            "validation_read": False,
            "holdout_read": False,
        },
        "primary_evaluation": evaluation,
        "diagnostic_policy": (
            "RSR_RAW_DIAGNOSTIC cannot PASS, promote, replace primary or open Validation"
        ),
        "results": results,
    }
    canonical = json.dumps(
        report, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Development-only B3 Range Shock Reversion runner")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = verify_spec_seal(args.spec)
    report = build_report(args.root, spec)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(args.output),
        "report_payload_sha256": report["report_payload_sha256"],
        "decision": report["primary_evaluation"]["decision"],
        "primary_campaigns": len(report["results"][PRIMARY_VARIANT]["campaigns"]),
        "diagnostic_campaigns": len(report["results"][RAW_VARIANT]["campaigns"]),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

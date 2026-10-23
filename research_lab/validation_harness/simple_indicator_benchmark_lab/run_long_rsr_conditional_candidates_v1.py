"""Bounded Development comparison of causal LONG RSR conditional candidates."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

from .dataset import core_10_symbols, load_symbol_development_bars, load_symbol_development_funding
from .partitions import partition_plan
from .run_long_rsr_context_atlas_v1 import REPRESENTATIVE_TRIALS, _attach_context, _cell_summary
from .run_long_rsr_discovery_surface_v1 import build_cost_views_indexed, replay_trial


Rule = Callable[[dict[str, str]], bool]


def _mild_positive_pretrend(context: dict[str, str]) -> bool:
    return context["pre_trend_score"] == "[0,0.75)"


def _acute_momentum_extension(context: dict[str, str]) -> bool:
    return context["decision_momentum_decay"] == "[2,inf)"


RULES: tuple[tuple[str, str, Rule], ...] = (
    ("PRETREND_ONLY", "0 <= pre-shock trend.score < 0.75", _mild_positive_pretrend),
    ("MOMENTUM_EXTENSION_ONLY", "decision mom.decay_ratio.24_72 >= 2", _acute_momentum_extension),
    (
        "PRETREND_OR_MOMENTUM_EXTENSION",
        "mild positive pretrend OR acute momentum extension",
        lambda context: _mild_positive_pretrend(context) or _acute_momentum_extension(context),
    ),
    (
        "PRETREND_AND_MOMENTUM_EXTENSION",
        "mild positive pretrend AND acute momentum extension",
        lambda context: _mild_positive_pretrend(context) and _acute_momentum_extension(context),
    ),
)


def _expanded_summary(campaigns: list[dict[str, Any]]) -> dict[str, Any]:
    result = _cell_summary(campaigns)
    by_symbol: dict[str, Any] = {}
    for symbol in core_10_symbols():
        selected = [c for c in campaigns if c["symbol"] == symbol]
        by_symbol[symbol] = _cell_summary(selected)
    by_month: dict[str, Any] = {}
    months = sorted({pd.Timestamp(c["entry_time"], unit="ms", tz="UTC").strftime("%Y-%m") for c in campaigns})
    for month in months:
        selected = [
            c for c in campaigns
            if pd.Timestamp(c["entry_time"], unit="ms", tz="UTC").strftime("%Y-%m") == month
        ]
        by_month[month] = _cell_summary(selected)
    positive_totals = [
        max(0.0, float(row["mean_base_net_bps"] or 0.0) * int(row["campaigns"]))
        for row in by_symbol.values()
    ]
    denominator = sum(positive_totals)
    result.update(
        {
            "symbols": by_symbol,
            "months": by_month,
            "positive_months": sum(1 for row in by_month.values() if (row["mean_base_net_bps"] or 0.0) > 0),
            "observed_months": len(by_month),
            "maximum_positive_symbol_contribution_share": max(positive_totals, default=0.0) / denominator if denominator else None,
        }
    )
    return result


def build_report(root: Path) -> dict[str, Any]:
    data: dict[str, tuple[pd.DataFrame, pd.DataFrame]] = {}
    for symbol in core_10_symbols():
        data[symbol] = (
            load_symbol_development_bars(root, symbol, with_market_context_features=True),
            load_symbol_development_funding(root, symbol),
        )
    btc = data["BTCUSDT"][0]
    candidates: list[dict[str, Any]] = []
    for trial in REPRESENTATIVE_TRIALS:
        parent_campaigns: list[dict[str, Any]] = []
        for symbol, (bars, funding) in data.items():
            current = replay_trial(symbol, bars, trial)
            for campaign in current:
                campaign["cost_views"] = build_cost_views_indexed(campaign, funding, bars)
                _attach_context(campaign, bars, btc)
            parent_campaigns.extend(current)
        for rule_id, rule_text, rule in RULES:
            selected = [c for c in parent_campaigns if rule(c["contexts"])]
            candidates.append(
                {
                    "candidate_id": f"{trial.trial_id}__{rule_id.lower()}",
                    "parent_trial": trial.trial_id,
                    "rule_id": rule_id,
                    "rule": rule_text,
                    "metrics": _expanded_summary(selected),
                }
            )

    # Report all candidates. Ordering is descriptive, not a promotion decision.
    candidates.sort(
        key=lambda row: (
            row["metrics"]["positive_folds"],
            row["metrics"]["mean_stress_net_bps"] if row["metrics"]["mean_stress_net_bps"] is not None else -1e99,
            row["metrics"]["campaigns"],
        ),
        reverse=True,
    )
    report: dict[str, Any] = {
        "schema_version": "LongRsrConditionalCandidatesDevelopmentV1",
        "status": "POST_HOC_BOUNDED_DEVELOPMENT_DISCOVERY_NOT_PROMOTION_ELIGIBLE",
        "runtime_authority": "NONE",
        "scope": {
            "partition": partition_plan()["development"],
            "validation_read": False,
            "holdout_read": False,
            "candidate_count": len(candidates),
        },
        "architecture": {
            "indicator": "closed-1h negative standardized-return shock",
            "regime": "pre-shock causal trend score",
            "strategy": "LONG mean reversion toward pre-shock close",
            "exhaustion": "decision-bar 24h/72h normalized momentum decay ratio",
            "risk": "fixed ATR stop plus target/time exit",
        },
        "selection_warning": (
            "rules were chosen after viewing Development context cells; no candidate is confirmed "
            "until exactly one frozen specification is measured on untouched Validation"
        ),
        "candidates": candidates,
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare bounded conditional LONG RSR candidates")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build_report(args.root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "candidates": len(report["candidates"]), "top": report["candidates"][0]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

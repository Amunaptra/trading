"""One-axis-at-a-time causal context atlas for the exploratory LONG RSR family."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .dataset import core_10_symbols, load_symbol_development_bars, load_symbol_development_funding
from .partitions import partition_plan
from .run_long_rsr_discovery_surface_v1 import Trial, build_cost_views_indexed, replay_trial


REPRESENTATIVE_TRIALS = (
    Trial(3.0, 20.0, 1.5, 12),
    Trial(3.5, 20.0, 1.0, 24),
)


@dataclass(frozen=True)
class Axis:
    axis_id: str
    source: str
    column: str
    edges: tuple[float, ...]


AXES = (
    Axis("decision_rsi14", "decision", "indicator.rsi.14", (20.0, 30.0, 40.0, 50.0)),
    Axis("decision_ema_extension_atr", "decision", "trend.distance_ema_atr.48", (-4.0, -3.0, -2.0, -1.0, 0.0)),
    Axis("decision_momentum_slope6", "decision", "mom.slope.6", (-0.10, -0.03, 0.0, 0.03, 0.10)),
    Axis("decision_momentum_accel6", "decision", "mom.accel.6", (-0.20, -0.05, 0.0, 0.05, 0.20)),
    Axis("decision_momentum_decay", "decision", "mom.decay_ratio.24_72", (0.5, 0.8, 1.0, 1.5, 2.0)),
    Axis("decision_room_to_support_atr", "decision", "structure.room_down_atr.168", (0.5, 1.0, 2.0, 4.0, 8.0)),
    Axis("pre_trend_score", "pre", "trend.score", (-1.5, -0.75, 0.0, 0.75, 1.5)),
    Axis("pre_trend_age72", "pre", "trend.age.72", (1.5, 3.5, 6.5, 12.5, 24.5)),
    Axis("pre_trend_efficiency72", "pre", "trend.efficiency.72", (0.10, 0.20, 0.35, 0.50, 0.70)),
    Axis("pre_vol_term_ratio", "pre", "vol.term_ratio.24_168", (0.7, 0.9, 1.1, 1.4, 2.0)),
    Axis("pre_vol_percentile60d", "pre", "vol.percentile.24.60d", (0.10, 0.25, 0.50, 0.75, 0.90)),
    Axis("btc_pre_trend_score", "btc_pre", "trend.score", (-1.5, -0.75, 0.0, 0.75, 1.5)),
    Axis("btc_pre_vol_term_ratio", "btc_pre", "vol.term_ratio.24_168", (0.7, 0.9, 1.1, 1.4, 2.0)),
)


def _label(value: float, edges: tuple[float, ...]) -> str:
    if not np.isfinite(value):
        return "UNAVAILABLE"
    lower = float("-inf")
    for upper in edges:
        if value < upper:
            return f"[{lower:g},{upper:g})"
        lower = upper
    return f"[{lower:g},inf)"


def _fold(entry_time: int) -> int:
    plan = partition_plan()["development"]
    edges = pd.date_range(pd.Timestamp(plan["start_inclusive"]), pd.Timestamp(plan["end_exclusive"]), periods=4)
    boundaries = [int(item.timestamp() * 1000) for item in edges]
    return min(3, max(1, int(np.searchsorted(boundaries, entry_time, side="right"))))


def _mean(values: list[float]) -> float | None:
    return float(np.mean(values)) if values else None


def _cell_summary(campaigns: list[dict[str, Any]]) -> dict[str, Any]:
    base = [float(c["cost_views"]["cost_model_v2_base"]["net_bps"]) for c in campaigns]
    stress = [float(c["cost_views"]["cost_model_v2_stress"]["net_bps"]) for c in campaigns]
    folds = []
    for fold in (1, 2, 3):
        values = [
            float(c["cost_views"]["cost_model_v2_base"]["net_bps"])
            for c in campaigns
            if c["development_fold"] == fold
        ]
        folds.append({"fold": fold, "campaigns": len(values), "mean_base_net_bps": _mean(values)})
    return {
        "campaigns": len(campaigns),
        "mean_base_net_bps": _mean(base),
        "mean_stress_net_bps": _mean(stress),
        "hit_rate_base": float(np.mean(np.asarray(base) > 0)) if base else None,
        "positive_folds": sum(1 for row in folds if row["mean_base_net_bps"] is not None and row["mean_base_net_bps"] > 0),
        "folds": folds,
    }


def _attach_context(
    campaign: dict[str, Any], bars: pd.DataFrame, btc: pd.DataFrame
) -> None:
    decision_index = int(campaign["decision_index"])
    decision = bars.iloc[decision_index]
    pre = bars.iloc[max(0, decision_index - 1)]
    btc_times = btc["close_time"].to_numpy(dtype="int64", copy=False)
    btc_index = int(np.searchsorted(btc_times, int(campaign["decision_time"]), side="right")) - 1
    btc_pre = btc.iloc[max(0, btc_index - 1)]
    sources = {"decision": decision, "pre": pre, "btc_pre": btc_pre}
    campaign["development_fold"] = _fold(int(campaign["entry_time"]))
    campaign["contexts"] = {
        axis.axis_id: _label(float(sources[axis.source].get(axis.column, np.nan)), axis.edges)
        for axis in AXES
    }


def build_report(root: Path) -> dict[str, Any]:
    data: dict[str, tuple[pd.DataFrame, pd.DataFrame]] = {}
    for symbol in core_10_symbols():
        data[symbol] = (
            load_symbol_development_bars(root, symbol, with_market_context_features=True),
            load_symbol_development_funding(root, symbol),
        )
    btc = data["BTCUSDT"][0]
    trials: list[dict[str, Any]] = []
    for trial in REPRESENTATIVE_TRIALS:
        campaigns: list[dict[str, Any]] = []
        for symbol, (bars, funding) in data.items():
            current = replay_trial(symbol, bars, trial)
            for campaign in current:
                campaign["cost_views"] = build_cost_views_indexed(campaign, funding, bars)
                _attach_context(campaign, bars, btc)
            campaigns.extend(current)
        axes: dict[str, Any] = {}
        for axis in AXES:
            labels = sorted({c["contexts"][axis.axis_id] for c in campaigns})
            axes[axis.axis_id] = {
                "source": axis.source,
                "column": axis.column,
                "edges": list(axis.edges),
                "cells": {
                    label: _cell_summary([c for c in campaigns if c["contexts"][axis.axis_id] == label])
                    for label in labels
                },
            }
        trials.append(
            {
                "trial_id": trial.trial_id,
                "parameters": trial.__dict__,
                "overall": _cell_summary(campaigns),
                "axes": axes,
            }
        )
    report: dict[str, Any] = {
        "schema_version": "LongRsrCausalContextAtlasV1",
        "status": "EXPLORATORY_DEVELOPMENT_ONLY_NOT_PROMOTION_ELIGIBLE",
        "runtime_authority": "NONE",
        "scope": {
            "partition": partition_plan()["development"],
            "validation_read": False,
            "holdout_read": False,
            "context_timing": "decision features use closed event bar; pre and btc_pre use t-1 closed bar",
        },
        "method": {
            "conditioning": "ONE_AXIS_AT_A_TIME_NO_CARTESIAN_CELL_SELECTION",
            "all_cells_reported": True,
            "purpose": "identify causal regime dependency for a separately preregistered strategy router",
            "post_hoc_warning": True,
        },
        "trials": trials,
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Development-only LONG RSR causal context atlas")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build_report(args.root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "trials": len(report["trials"]), "sha256": report["report_payload_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

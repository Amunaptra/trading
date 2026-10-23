"""Development-only robustness surface for the B3/B4 LONG RSR mechanism.

This is an exploratory descendant, not a repair of the sealed B3 result and
not a confirmatory read of B4.  Every tested combination is reported.  Low
sample size changes the evidence grade; it does not falsify the mechanism.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .cost_views import (
    COMMISSION_BPS_PER_SIDE,
    SLIPPAGE_BASE_BPS_PER_SIDE,
    SLIPPAGE_STRESS_BPS_PER_SIDE,
    SPREAD_BASE_BPS_PER_SIDE,
    SPREAD_STRESS_BPS_PER_SIDE,
)
from .dataset import core_10_symbols, load_symbol_development_bars, load_symbol_development_funding
from .engine_b3 import compute_rsr_event_frame
from .partitions import partition_plan


SHOCK_THRESHOLDS = (2.0, 2.5, 3.0, 3.5)
ADX_MAXIMA = (20.0, 25.0, 30.0, None)
ATR_STOP_MULTIPLIERS = (1.0, 1.5, 2.0)
MAX_HOLD_BARS = (6, 12, 24)


@dataclass(frozen=True)
class Trial:
    shock_threshold: float
    adx_max_exclusive: float | None
    atr_stop_multiplier: float
    max_hold_bars: int

    @property
    def trial_id(self) -> str:
        adx = "none" if self.adx_max_exclusive is None else f"{self.adx_max_exclusive:g}"
        return (
            f"long_z{self.shock_threshold:g}_adx{adx}_"
            f"atr{self.atr_stop_multiplier:g}_h{self.max_hold_bars}"
        )


def trial_grid() -> tuple[Trial, ...]:
    return tuple(
        Trial(*values)
        for values in itertools.product(
            SHOCK_THRESHOLDS, ADX_MAXIMA, ATR_STOP_MULTIPLIERS, MAX_HOLD_BARS
        )
    )


def _replay_one(
    frame: pd.DataFrame,
    *,
    decision_index: int,
    atr_stop_multiplier: float,
    max_hold_bars: int,
) -> dict[str, Any] | None:
    entry_index = decision_index + 1
    if entry_index >= len(frame) or decision_index < 1:
        return None
    target_price = float(frame.iloc[decision_index - 1]["close"])
    entry = frame.iloc[entry_index]
    entry_price = float(entry["open"])
    if entry_price >= target_price:
        return None
    decision_atr = float(frame.iloc[decision_index]["vol.atr.1h.14"])
    stop_price = entry_price - decision_atr * atr_stop_multiplier
    leg: dict[str, Any] | None = None
    held_bars = 0
    exit_index = entry_index

    for cursor in range(entry_index, len(frame)):
        bar = frame.iloc[cursor]
        held_bars += 1
        stop_touched = float(bar["low"]) <= stop_price
        target_touched = float(bar["high"]) >= target_price
        if stop_touched:
            leg = {
                "exit_reason": "PROTECTIVE_STOP",
                "price": stop_price,
                "fraction": 1.0,
                "exit_time": int(bar["close_time"]),
                "exit_index": cursor,
            }
            exit_index = cursor
            break
        if target_touched:
            leg = {
                "exit_reason": "TARGET",
                "price": target_price,
                "fraction": 1.0,
                "exit_time": int(bar["close_time"]),
                "exit_index": cursor,
            }
            exit_index = cursor
            break
        if held_bars == max_hold_bars:
            next_index = cursor + 1
            if next_index < len(frame):
                next_bar = frame.iloc[next_index]
                leg = {
                    "exit_reason": "TIME_EXIT",
                    "price": float(next_bar["open"]),
                    "fraction": 1.0,
                    "exit_time": int(next_bar["open_time"]),
                    "exit_index": next_index,
                }
                exit_index = next_index
            break

    if leg is None:
        last = frame.iloc[-1]
        leg = {
            "exit_reason": "FORCED_END_OF_DATA_CLOSE",
            "price": float(last["close"]),
            "fraction": 1.0,
            "exit_time": int(last["close_time"]),
            "exit_index": len(frame) - 1,
        }
        exit_index = len(frame) - 1

    gross_fraction = (float(leg["price"]) - entry_price) / entry_price
    return {
        "side": "LONG",
        "decision_index": decision_index,
        "decision_time": int(frame.iloc[decision_index]["close_time"]),
        "decision_atr": decision_atr,
        "target_price": target_price,
        "stop_price": stop_price,
        "entry_index": entry_index,
        "entry_time": int(entry["open_time"]),
        "entry_price": entry_price,
        "exit_index": exit_index,
        "held_closed_bars": held_bars,
        "legs": [leg],
        "exit_reason": leg["exit_reason"],
        "gross_return_fraction": gross_fraction,
        "gross_bps": gross_fraction * 10_000.0,
        "forced_end_of_data": leg["exit_reason"] == "FORCED_END_OF_DATA_CLOSE",
    }


def replay_trial(
    symbol: str,
    feature_frame: pd.DataFrame,
    trial: Trial,
    *,
    decision_start_time_ms: int | None = None,
    decision_end_time_ms: int | None = None,
) -> list[dict[str, Any]]:
    frame = feature_frame.sort_values(["close_time", "open_time"]).reset_index(drop=True).copy()
    events = compute_rsr_event_frame(frame)
    eligible = events["rsr.required_valid"].astype(bool)
    eligible &= events["rsr.signed_return_sigma_1h_168"].le(-trial.shock_threshold)
    if trial.adx_max_exclusive is not None:
        eligible &= events["rsr.adx14_previous"].lt(trial.adx_max_exclusive)
    if decision_start_time_ms is not None:
        eligible &= frame["close_time"].ge(decision_start_time_ms)
    if decision_end_time_ms is not None:
        eligible &= frame["close_time"].lt(decision_end_time_ms)

    campaigns: list[dict[str, Any]] = []
    next_allowed_decision = 1
    eligible_indices = np.flatnonzero(eligible.to_numpy(dtype=bool))
    for raw_index in eligible_indices:
        decision_index = int(raw_index)
        if decision_index < next_allowed_decision or decision_index >= len(frame) - 1:
            continue
        campaign = _replay_one(
            frame,
            decision_index=decision_index,
            atr_stop_multiplier=trial.atr_stop_multiplier,
            max_hold_bars=trial.max_hold_bars,
        )
        if campaign is None:
            continue
        campaign.update(
            {
                "symbol": symbol,
                "trial_id": trial.trial_id,
                "hypothesis_metric": float(events.iloc[decision_index]["rsr.signed_return_sigma_1h_168"]),
                "adx14_previous": float(events.iloc[decision_index]["rsr.adx14_previous"]),
            }
        )
        campaigns.append(campaign)
        if campaign["forced_end_of_data"]:
            break
        next_allowed_decision = max(decision_index + 1, int(campaign["exit_index"]))
    return campaigns


def build_cost_views_indexed(
    campaign: dict[str, Any], funding: pd.DataFrame, bars: pd.DataFrame
) -> dict[str, Any]:
    """Equivalent single-exit cost view without repeated DataFrame scans."""

    entry_time = int(campaign["entry_time"])
    exit_time = int(campaign["legs"][0]["exit_time"])
    entry_price = float(campaign["entry_price"])
    timestamps = funding["timestamp"].to_numpy(dtype="int64", copy=False)
    rates = funding["funding_rate"].to_numpy(dtype="float64", copy=False)
    left = int(np.searchsorted(timestamps, entry_time, side="right"))
    right = int(np.searchsorted(timestamps, exit_time, side="right"))
    base_funding = 0.0
    stress_funding = 0.0
    if right > left:
        close_times = bars["close_time"].to_numpy(dtype="int64", copy=False)
        closes = bars["close"].to_numpy(dtype="float64", copy=False)
        first_open = float(bars.iloc[0]["open"])
        for timestamp, rate in zip(timestamps[left:right], rates[left:right], strict=True):
            price_index = int(np.searchsorted(close_times, timestamp, side="right")) - 1
            mark = first_open if price_index < 0 else float(closes[price_index])
            cashflow_bps = -float(rate) * (mark / entry_price) * 10_000.0
            base_funding += cashflow_bps
            stress_funding += min(cashflow_bps, 0.0)

    base_friction = 2.0 * (
        COMMISSION_BPS_PER_SIDE + SPREAD_BASE_BPS_PER_SIDE + SLIPPAGE_BASE_BPS_PER_SIDE
    )
    stress_friction = 2.0 * (
        COMMISSION_BPS_PER_SIDE + SPREAD_STRESS_BPS_PER_SIDE + SLIPPAGE_STRESS_BPS_PER_SIDE
    )
    gross = float(campaign["gross_bps"])
    return {
        "gross_bps": gross,
        "cost_model_v2_base": {
            "friction_bps": base_friction,
            "funding_cashflow_bps": base_funding,
            "net_bps": gross - base_friction + base_funding,
            "evidence_quality": "ESTIMATED",
        },
        "cost_model_v2_stress": {
            "friction_bps": stress_friction,
            "funding_cashflow_bps": stress_funding,
            "net_bps": gross - stress_friction + stress_funding,
            "evidence_quality": "ESTIMATED",
        },
        "legacy_26bp_round_trip_net_bps": gross - 26.0,
        "legacy_39bp_round_trip_net_bps": gross - 39.0,
        "break_even_round_trip_bps": gross,
    }


def _net(campaign: dict[str, Any], view: str) -> float:
    return float(campaign["cost_views"][view]["net_bps"])


def _evidence_grade(count: int) -> str:
    if count >= 200:
        return "HIGHER"
    if count >= 80:
        return "MODERATE"
    return "LOW"


def summarize(campaigns: list[dict[str, Any]], trial: Trial) -> dict[str, Any]:
    plan = partition_plan()["development"]
    start = pd.Timestamp(plan["start_inclusive"])
    end = pd.Timestamp(plan["end_exclusive"])
    fold_edges = pd.date_range(start, end, periods=4)
    base = np.asarray([_net(c, "cost_model_v2_base") for c in campaigns], dtype=float)
    stress = np.asarray([_net(c, "cost_model_v2_stress") for c in campaigns], dtype=float)
    gross = np.asarray([float(c["gross_bps"]) for c in campaigns], dtype=float)
    folds: list[dict[str, Any]] = []
    for index in range(3):
        left_ms = int(fold_edges[index].timestamp() * 1000)
        right_ms = int(fold_edges[index + 1].timestamp() * 1000)
        values = [
            _net(c, "cost_model_v2_base")
            for c in campaigns
            if left_ms <= int(c["entry_time"]) < right_ms
        ]
        folds.append(
            {
                "fold": index + 1,
                "start": fold_edges[index].isoformat(),
                "end_exclusive": fold_edges[index + 1].isoformat(),
                "campaigns": len(values),
                "mean_base_net_bps": float(np.mean(values)) if values else None,
            }
        )
    symbol_rows: dict[str, Any] = {}
    for symbol in core_10_symbols():
        values = [_net(c, "cost_model_v2_base") for c in campaigns if c["symbol"] == symbol]
        symbol_rows[symbol] = {
            "campaigns": len(values),
            "mean_base_net_bps": float(np.mean(values)) if values else None,
            "total_base_net_bps": float(np.sum(values)) if values else 0.0,
        }
    positive_folds = sum(
        1 for fold in folds if fold["mean_base_net_bps"] is not None and fold["mean_base_net_bps"] > 0
    )
    wins = base[base > 0]
    losses = base[base < 0]
    profit_factor = float(wins.sum() / abs(losses.sum())) if len(losses) else None
    return {
        "trial_id": trial.trial_id,
        "parameters": asdict(trial),
        "campaigns": len(campaigns),
        "evidence_grade": _evidence_grade(len(campaigns)),
        "mean_gross_bps": float(gross.mean()) if len(gross) else None,
        "mean_base_net_bps": float(base.mean()) if len(base) else None,
        "median_base_net_bps": float(np.median(base)) if len(base) else None,
        "mean_stress_net_bps": float(stress.mean()) if len(stress) else None,
        "hit_rate_base": float((base > 0).mean()) if len(base) else None,
        "profit_factor_base": profit_factor,
        "positive_development_folds": positive_folds,
        "folds": folds,
        "symbols": symbol_rows,
        "exit_reason_counts": {
            reason: sum(1 for c in campaigns if c["exit_reason"] == reason)
            for reason in ("TARGET", "PROTECTIVE_STOP", "TIME_EXIT", "FORCED_END_OF_DATA_CLOSE")
        },
    }


def build_report(root: Path) -> dict[str, Any]:
    data: dict[str, tuple[pd.DataFrame, pd.DataFrame]] = {}
    for symbol in core_10_symbols():
        data[symbol] = (
            load_symbol_development_bars(root, symbol, with_market_context_features=True),
            load_symbol_development_funding(root, symbol),
        )

    rows: list[dict[str, Any]] = []
    for trial in trial_grid():
        campaigns: list[dict[str, Any]] = []
        for symbol, (bars, funding) in data.items():
            symbol_campaigns = replay_trial(symbol, bars, trial)
            for campaign in symbol_campaigns:
                campaign["cost_views"] = build_cost_views_indexed(campaign, funding, bars)
            campaigns.extend(symbol_campaigns)
        rows.append(summarize(campaigns, trial))

    # Transparent ordering only; no hidden composite score and no promotion decision.
    def order(row: dict[str, Any]) -> tuple[Any, ...]:
        return (
            row["positive_development_folds"],
            row["mean_stress_net_bps"] if row["mean_stress_net_bps"] is not None else -1e99,
            row["mean_base_net_bps"] if row["mean_base_net_bps"] is not None else -1e99,
            row["campaigns"],
        )

    ranked = sorted(rows, key=order, reverse=True)
    report: dict[str, Any] = {
        "schema_version": "LongRsrDevelopmentDiscoverySurfaceV1",
        "status": "EXPLORATORY_DEVELOPMENT_ONLY_NOT_PROMOTION_ELIGIBLE",
        "runtime_authority": "NONE",
        "parent": {
            "b3": "HYP-RSR-0001-V0",
            "b4": "HYP-RSR-LONG-0001-V1",
            "sealed_parent_results_unchanged": True,
        },
        "scope": {
            "partition": partition_plan()["development"],
            "validation_read": False,
            "holdout_read": False,
            "symbols": list(core_10_symbols()),
            "side": "LONG_ONLY_FROM_POST_HOC_B3_OBSERVATION",
        },
        "grid": {
            "shock_thresholds": list(SHOCK_THRESHOLDS),
            "adx_maxima": [*ADX_MAXIMA],
            "atr_stop_multipliers": list(ATR_STOP_MULTIPLIERS),
            "max_hold_bars": list(MAX_HOLD_BARS),
            "trial_count": len(rows),
            "all_trials_reported": True,
        },
        "interpretation": {
            "low_sample_semantics": "LOWER_EVIDENCE_NOT_MECHANISM_FAILURE",
            "ranking": "lexicographic: positive folds, stress mean, base mean, campaign count",
            "ranking_is_not_a_pass_gate": True,
            "next_step": "inspect stability and preregister exactly one champion before Validation",
        },
        "ranked_trials": ranked,
    }
    canonical = json.dumps(report, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    report["report_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Development-only LONG RSR robustness surface")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build_report(args.root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    top = report["ranked_trials"][0]
    print(json.dumps({"output": str(args.output), "trials": len(report["ranked_trials"]), "top": top}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

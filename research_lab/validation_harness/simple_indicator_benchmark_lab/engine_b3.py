"""Causal campaign engine for frozen B3 Range Shock Reversion V0."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.feature_engine import FEATURE_VERSION

from .spec_b3 import (
    ADX_CONTEXT_MAX_EXCLUSIVE,
    ATR_STOP_MULTIPLIER,
    EXTREME_THRESHOLD,
    LOOKBACK_RETURNS,
    MAX_HOLD_BARS,
    MINIMUM_CLOSED_BARS,
    POPULATION_DDOF,
    RSR_METRIC_VERSION,
)

RAW_VARIANT = "RSR_RAW_DIAGNOSTIC"
PRIMARY_VARIANT = "RSR_CONTEXT_PRIMARY"
VARIANTS = (PRIMARY_VARIANT, RAW_VARIANT)

REQUIRED_COLUMNS = (
    "open_time",
    "close_time",
    "open",
    "high",
    "low",
    "close",
    "ret.log.1h.1",
    "indicator.adx.1h.14",
    "vol.atr.1h.14",
    "shock.return_z.1h",
    "shock.range_ratio.1h",
    "shock.state",
    "data.continuous",
)


def _validate_feature_frame(frame: pd.DataFrame) -> pd.DataFrame:
    missing = [name for name in REQUIRED_COLUMNS if name not in frame.columns]
    if missing:
        raise ValueError(f"B3 requires canonical Feature Engine columns: {missing}")
    result = frame.sort_values(["close_time", "open_time"]).reset_index(drop=True).copy()
    if result["close_time"].duplicated().any():
        raise ValueError("duplicate close_time")
    if len(result) > 1 and not bool((result["close_time"].diff().iloc[1:] > 0).all()):
        raise ValueError("close_time must be strictly increasing")
    return result


def compute_rsr_event_frame(feature_frame: pd.DataFrame) -> pd.DataFrame:
    """Compute only the B3-owned event transform from canonical features.

    The decision-bar return is excluded from its own 168-return population
    dispersion reference. ADX uses t-1, while ATR remains the closed decision
    bar's canonical ATR.
    """

    frame = _validate_feature_frame(feature_frame)
    returns = pd.to_numeric(frame["ret.log.1h.1"], errors="coerce").astype("float64")
    sigma_previous = returns.shift(1).rolling(
        LOOKBACK_RETURNS, min_periods=LOOKBACK_RETURNS
    ).std(ddof=POPULATION_DDOF)
    metric = returns / sigma_previous.mask(sigma_previous <= 1e-12)
    continuity = (
        frame["data.continuous"].fillna(False).astype(bool)
        .rolling(MINIMUM_CLOSED_BARS, min_periods=MINIMUM_CLOSED_BARS)
        .min()
        .eq(1.0)
    )
    atr = pd.to_numeric(frame["vol.atr.1h.14"], errors="coerce").astype("float64")
    adx_previous = pd.to_numeric(frame["indicator.adx.1h.14"], errors="coerce").astype("float64").shift(1)
    required_valid = (
        continuity
        & metric.notna()
        & np.isfinite(metric)
        & atr.notna()
        & (atr > 0.0)
        & adx_previous.notna()
        & np.isfinite(adx_previous)
    )
    extreme = required_valid & metric.abs().ge(EXTREME_THRESHOLD)
    side = pd.Series(0, index=frame.index, dtype="int8")
    side = side.mask(extreme & metric.le(-EXTREME_THRESHOLD), 1)
    side = side.mask(extreme & metric.ge(EXTREME_THRESHOLD), -1)

    return pd.DataFrame(
        {
            "rsr.sigma_previous_168": sigma_previous,
            "rsr.signed_return_sigma_1h_168": metric,
            "rsr.extreme_event": extreme,
            "rsr.required_valid": required_valid,
            "rsr.adx14_previous": adx_previous,
            "rsr.raw_eligible": extreme,
            "rsr.primary_eligible": extreme & adx_previous.notna() & adx_previous.lt(ADX_CONTEXT_MAX_EXCLUSIVE),
            "rsr.side": side,
        },
        index=frame.index,
    )


def _leg_return_fraction(side: int, entry: float, exit_price: float) -> float:
    return (exit_price - entry) / entry if side == 1 else (entry - exit_price) / entry


def _entry_target_already_reached(side: int, entry: float, target: float) -> bool:
    return entry >= target if side == 1 else entry <= target


def replay_campaign(
    frame: pd.DataFrame,
    *,
    decision_index: int,
    side: int,
    decision_atr: float,
    target_price: float,
) -> dict[str, Any] | None:
    """Replay one B3 campaign; return None when target passed before entry."""

    entry_index = decision_index + 1
    if entry_index >= len(frame):
        return None
    entry = frame.iloc[entry_index]
    entry_price = float(entry["open"])
    if _entry_target_already_reached(side, entry_price, target_price):
        return None

    direction = 1.0 if side == 1 else -1.0
    stop_price = entry_price - direction * decision_atr * ATR_STOP_MULTIPLIER
    held_bars = 0
    leg: dict[str, Any] | None = None
    exit_index = entry_index

    for cursor in range(entry_index, len(frame)):
        bar = frame.iloc[cursor]
        held_bars += 1
        high = float(bar["high"])
        low = float(bar["low"])
        stop_touched = low <= stop_price if side == 1 else high >= stop_price
        target_touched = high >= target_price if side == 1 else low <= target_price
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
        if held_bars == MAX_HOLD_BARS:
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

    gross_fraction = _leg_return_fraction(side, entry_price, float(leg["price"]))
    return {
        "side": "LONG" if side == 1 else "SHORT",
        "decision_index": decision_index,
        "decision_time": int(frame.iloc[decision_index]["close_time"]),
        "decision_atr": float(decision_atr),
        "target_price": float(target_price),
        "stop_price": float(stop_price),
        "entry_index": entry_index,
        "entry_time": int(entry["open_time"]),
        "entry_price": entry_price,
        "exit_index": exit_index,
        "held_closed_bars": held_bars,
        "legs": [leg],
        "exit_reason": leg["exit_reason"],
        "gross_return_fraction": float(gross_fraction),
        "gross_bps": float(gross_fraction * 10_000.0),
        "forced_end_of_data": leg["exit_reason"] == "FORCED_END_OF_DATA_CLOSE",
    }


def replay_symbol(symbol: str, feature_frame: pd.DataFrame, *, variant: str) -> dict[str, Any]:
    if variant not in VARIANTS:
        raise ValueError(f"unknown B3 variant: {variant}")
    frame = _validate_feature_frame(feature_frame)
    events = compute_rsr_event_frame(frame)
    eligible_column = "rsr.primary_eligible" if variant == PRIMARY_VARIANT else "rsr.raw_eligible"
    eligible = events[eligible_column].astype(bool)
    campaigns: list[dict[str, Any]] = []
    target_reached_before_entry = 0
    ignored_overlap = 0
    decision_index = 0

    while decision_index < len(frame) - 1:
        if not bool(eligible.iloc[decision_index]):
            decision_index += 1
            continue
        side = int(events.iloc[decision_index]["rsr.side"])
        target_price = float(frame.iloc[decision_index - 1]["close"])
        campaign = replay_campaign(
            frame,
            decision_index=decision_index,
            side=side,
            decision_atr=float(frame.iloc[decision_index]["vol.atr.1h.14"]),
            target_price=target_price,
        )
        if campaign is None:
            target_reached_before_entry += 1
            decision_index += 1
            continue

        campaign.update(
            {
                "symbol": symbol,
                "variant": variant,
                "hypothesis_metric": float(events.iloc[decision_index]["rsr.signed_return_sigma_1h_168"]),
                "adx14_previous": float(events.iloc[decision_index]["rsr.adx14_previous"]),
                "rsr_metric_version": RSR_METRIC_VERSION,
                "source_ret_feature_version": FEATURE_VERSION,
                "lookback": LOOKBACK_RETURNS,
                "ddof": POPULATION_DDOF,
                "computed_at": int(frame.iloc[decision_index]["close_time"]),
                "decision_bar_close": int(frame.iloc[decision_index]["close_time"]),
                "canonical_shock_state_at_event": bool(frame.iloc[decision_index]["shock.state"]),
                "canonical_shock_return_z": float(frame.iloc[decision_index]["shock.return_z.1h"]),
                "canonical_shock_range_ratio": float(frame.iloc[decision_index]["shock.range_ratio.1h"]),
            }
        )
        campaigns.append(campaign)
        ignored_overlap += int(eligible.iloc[decision_index + 1 : campaign["exit_index"]].sum())
        if campaign["forced_end_of_data"]:
            break
        # Exit is known no later than exit-bar close, so that close may form a
        # fresh decision for the following open.
        decision_index = max(decision_index + 1, int(campaign["exit_index"]))

    return {
        "symbol": symbol,
        "variant": variant,
        "campaigns": campaigns,
        "event_count": int(eligible.sum()),
        "canonical_shock_overlap_event_count": int((eligible & frame["shock.state"].astype(bool)).sum()),
        "target_reached_before_entry": target_reached_before_entry,
        "ignored_overlap": ignored_overlap,
        "no_next_open": int(bool(eligible.iloc[-1])) if len(eligible) else 0,
    }

"""Causal Vortex(14) + EMA200 filter campaign engine for B2.

Every rule implemented here is a direct, literal translation of the frozen
numbers in ``spec_b2.py``. This module does not choose or tune anything; it
only replays the pre-registered rule against one symbol's closed 1h bars.

Unlike B1's multi-tier take-profit ladder, B2 is a single full-size
position per campaign: it exits entirely at one fixed ATR-based target, one
fixed ATR-based stop, an opposite-Vortex-cross signal (scheduled to the next
bar's open), or an explicit forced end-of-data close.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.market_context_v0 import classify_market_context

from .spec_b2 import (
    ATR_PERIOD,
    ATR_STOP_MULTIPLIER,
    ATR_TARGET_MULTIPLIER,
    EMA_FILTER_SPAN,
    VORTEX_PERIOD,
    WARMUP_BARS,
)

REQUIRED_BAR_COLUMNS = ("open_time", "close_time", "open", "high", "low", "close")


def compute_vortex_indicators(bars: pd.DataFrame) -> dict[str, pd.Series]:
    """Causal TR/VI+/VI-/EMA200/ATR14 from OHLC bars.

    Uses only bar ``i`` and earlier to compute every value at index ``i``;
    no future bar is read.
    """

    high = bars["high"].reset_index(drop=True).astype("float64")
    low = bars["low"].reset_index(drop=True).astype("float64")
    close = bars["close"].reset_index(drop=True).astype("float64")
    prev_close = close.shift(1)
    prev_high = high.shift(1)
    prev_low = low.shift(1)

    true_range = pd.concat(
        [
            (high - low).abs(),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    vm_plus = (high - prev_low).abs()
    vm_minus = (low - prev_high).abs()

    tr_sum = true_range.rolling(VORTEX_PERIOD, min_periods=VORTEX_PERIOD).sum()
    vi_plus = vm_plus.rolling(VORTEX_PERIOD, min_periods=VORTEX_PERIOD).sum() / tr_sum
    vi_minus = vm_minus.rolling(VORTEX_PERIOD, min_periods=VORTEX_PERIOD).sum() / tr_sum

    ema200 = close.ewm(span=EMA_FILTER_SPAN, adjust=False).mean()
    atr14 = true_range.ewm(alpha=1.0 / ATR_PERIOD, adjust=False, min_periods=ATR_PERIOD).mean()

    return {
        "true_range": true_range,
        "vi_plus": vi_plus,
        "vi_minus": vi_minus,
        "ema200": ema200,
        "atr14": atr14,
    }


def compute_cross_signals(vi_plus: pd.Series, vi_minus: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Causal per-bar Vortex cross booleans, independent of the EMA200 filter.

    ``long_cross``: previous VI+ <= previous VI-, current VI+ > current VI-.
    ``short_cross``: previous VI- <= previous VI+, current VI- > current VI+.
    """

    prev_plus = vi_plus.shift(1)
    prev_minus = vi_minus.shift(1)
    long_cross = (prev_plus <= prev_minus) & (vi_plus > vi_minus)
    short_cross = (prev_minus <= prev_plus) & (vi_minus > vi_plus)
    return long_cross.fillna(False), short_cross.fillna(False)


def _apply_signal_gate(
    long_cross: pd.Series,
    short_cross: pd.Series,
    close: pd.Series,
    ema200: pd.Series,
    warmup_bars: int,
) -> pd.Series:
    """Combine the raw cross booleans with the EMA200 filter and warmup gate.

    Split out from ``compute_vortex_decision_side`` so the gating logic
    (cross AND EMA200 side AND warmup) can be tested directly against
    hand-built cross/close/EMA series, independent of the Vortex/EMA math.
    """

    long_signal = long_cross.fillna(False) & (close > ema200)
    short_signal = short_cross.fillna(False) & (close < ema200)
    side = pd.Series(0, index=close.index, dtype="int8")
    side = side.mask(long_signal.fillna(False), 1)
    side = side.mask(short_signal.fillna(False), -1)
    warmup_ok = np.arange(len(close)) >= (warmup_bars - 1)
    side = side.where(pd.Series(warmup_ok, index=close.index), 0)
    return side


def compute_vortex_decision_side(bars: pd.DataFrame, *, warmup_bars: int = WARMUP_BARS) -> pd.Series:
    """Causal per-bar decision side: +1 LONG signal, -1 SHORT signal, 0 none."""

    close = bars["close"].reset_index(drop=True).astype("float64")
    indicators = compute_vortex_indicators(bars)
    long_cross, short_cross = compute_cross_signals(indicators["vi_plus"], indicators["vi_minus"])
    return _apply_signal_gate(long_cross, short_cross, close, indicators["ema200"], warmup_bars)


def _validate_bars(bars: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in REQUIRED_BAR_COLUMNS if c not in bars.columns]
    if missing:
        raise ValueError(f"bars missing required columns: {missing}")
    frame = bars.sort_values("open_time").reset_index(drop=True)
    if frame["open_time"].duplicated().any():
        raise ValueError("duplicate open_time in bars")
    return frame


def _stop_target_prices(side: int, entry_price: float, decision_atr: float) -> tuple[float, float]:
    direction = 1.0 if side == 1 else -1.0
    stop_price = entry_price - direction * decision_atr * ATR_STOP_MULTIPLIER
    target_price = entry_price + direction * decision_atr * ATR_TARGET_MULTIPLIER
    return stop_price, target_price


def _leg_return_fraction(side: int, entry_price: float, exit_price: float) -> float:
    return (exit_price - entry_price) / entry_price if side == 1 else (entry_price - exit_price) / entry_price


def replay_campaign(
    bars: pd.DataFrame,
    entry_index: int,
    side: int,
    decision_time: int,
    decision_atr: float,
    long_cross: pd.Series,
    short_cross: pd.Series,
) -> dict[str, Any]:
    """Replay one full-size campaign starting at ``entry_index`` (the next-open bar).

    Every bar, in order: if a prior bar scheduled an opposite-cross exit, it
    fires at this bar's open before any intrabar level is evaluated. Else
    ADVERSE_FIRST: the fixed stop is checked before the fixed target. If
    neither barrier closes the campaign on this bar, an opposite-direction
    Vortex cross on this closed bar schedules an exit at the *next* bar's
    open. Stop/target distances are computed once, from ``decision_atr``,
    and never recalculated. Returns an explicit
    ``FORCED_END_OF_DATA_CLOSE`` leg if data runs out first.
    """

    n = len(bars)
    entry_row = bars.iloc[entry_index]
    entry_price = float(entry_row["open"])
    entry_time = int(entry_row["open_time"])
    stop_price, target_price = _stop_target_prices(side, entry_price, decision_atr)

    legs: list[dict[str, Any]] = []
    pending_opposite_exit = False
    cursor = entry_index
    closed = False
    while cursor < n:
        bar = bars.iloc[cursor]
        bar_close_time = int(bar["close_time"])

        if pending_opposite_exit:
            legs.append({
                "exit_reason": "OPPOSITE_CROSS_EXIT",
                "price": float(bar["open"]),
                "fraction": 1.0,
                "exit_time": int(bar["open_time"]),
                "exit_index": cursor,
            })
            closed = True
            break

        high = float(bar["high"])
        low = float(bar["low"])
        stop_touched = (low <= stop_price) if side == 1 else (high >= stop_price)
        target_touched = (high >= target_price) if side == 1 else (low <= target_price)

        if stop_touched:
            legs.append({
                "exit_reason": "PROTECTIVE_STOP",
                "price": stop_price,
                "fraction": 1.0,
                "exit_time": bar_close_time,
                "exit_index": cursor,
            })
            closed = True
            break
        if target_touched:
            legs.append({
                "exit_reason": "TARGET",
                "price": target_price,
                "fraction": 1.0,
                "exit_time": bar_close_time,
                "exit_index": cursor,
            })
            closed = True
            break

        opposite_signal = bool(short_cross.iloc[cursor]) if side == 1 else bool(long_cross.iloc[cursor])
        if opposite_signal:
            pending_opposite_exit = True

        cursor += 1

    if not closed:
        last_bar = bars.iloc[n - 1]
        legs.append({
            "exit_reason": "FORCED_END_OF_DATA_CLOSE",
            "price": float(last_bar["close"]),
            "fraction": 1.0,
            "exit_time": int(last_bar["close_time"]),
            "exit_index": n - 1,
        })
        cursor = n - 1

    gross_return_fraction = sum(
        leg["fraction"] * _leg_return_fraction(side, entry_price, leg["price"]) for leg in legs
    )
    return {
        "side": "LONG" if side == 1 else "SHORT",
        "decision_time": decision_time,
        "decision_atr": float(decision_atr),
        "stop_price": stop_price,
        "target_price": target_price,
        "entry_index": entry_index,
        "entry_time": entry_time,
        "entry_price": entry_price,
        "exit_index": cursor,
        "legs": legs,
        "exit_reason": legs[-1]["exit_reason"],
        "gross_return_fraction": float(gross_return_fraction),
        "gross_bps": float(gross_return_fraction * 10_000.0),
        "forced_end_of_data": legs[-1]["exit_reason"] == "FORCED_END_OF_DATA_CLOSE",
    }


def replay_side_series(
    symbol: str,
    frame: pd.DataFrame,
    side_series: pd.Series,
    atr14: pd.Series,
    long_cross: pd.Series,
    short_cross: pd.Series,
    *,
    variant: str,
) -> list[dict[str, Any]]:
    """Replay non-overlapping campaigns from precomputed per-bar signal state.

    Split out from ``replay_symbol`` so the campaign-sequencing invariant (no
    new campaign starts while one is open) and the opposite-cross exit
    scheduling can be tested directly against hand-built side/cross series,
    independent of the Vortex/EMA/ATR math.
    """

    if variant not in ("RAW", "TREND"):
        raise ValueError(f"unknown variant: {variant}")
    n = len(frame)
    campaigns: list[dict[str, Any]] = []
    index = 0
    while index < n - 1:
        side = int(side_series.iloc[index])
        if side == 0:
            index += 1
            continue
        if variant == "TREND":
            context = classify_market_context(symbol, frame.iloc[index])
            if not context.valid or context.trendiness_state != "TRENDING":
                index += 1
                continue
        decision_time = int(frame.iloc[index]["close_time"])
        decision_atr = float(atr14.iloc[index])
        campaign = replay_campaign(frame, index + 1, side, decision_time, decision_atr, long_cross, short_cross)
        campaign["symbol"] = symbol
        campaign["variant"] = variant
        campaigns.append(campaign)
        index = campaign["exit_index"] + 1
    return campaigns


def replay_symbol(symbol: str, bars: pd.DataFrame, *, variant: str) -> list[dict[str, Any]]:
    """Replay every non-overlapping campaign for one symbol under one variant."""

    frame = _validate_bars(bars)
    indicators = compute_vortex_indicators(frame)
    long_cross, short_cross = compute_cross_signals(indicators["vi_plus"], indicators["vi_minus"])
    close = frame["close"].reset_index(drop=True).astype("float64")
    side_series = _apply_signal_gate(long_cross, short_cross, close, indicators["ema200"], WARMUP_BARS)
    return replay_side_series(
        symbol, frame, side_series, indicators["atr14"], long_cross, short_cross, variant=variant
    )

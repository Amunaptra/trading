"""Causal EMA21/55 crossover campaign engine for B1.

Every rule implemented here is a direct, literal translation of the frozen
numbers in ``spec_b1.py``. This module does not choose or tune anything; it
only replays the pre-registered rule against one symbol's closed 1h bars.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.market_context_v0 import classify_market_context

from .spec_b1 import (
    FAST_SPAN,
    INITIAL_STOP_ADVERSE_PCT,
    SLOW_SPAN,
    TP1_CLOSE_FRACTION,
    TP1_FAVORABLE_PCT,
    TP2_CLOSE_FRACTION,
    TP2_FAVORABLE_PCT,
    TP3_CLOSE_FRACTION,
    TP3_FAVORABLE_PCT,
    WARMUP_BARS,
)

REQUIRED_BAR_COLUMNS = ("open_time", "close_time", "open", "high", "low", "close")

TP_FAVORABLE_PCTS = (TP1_FAVORABLE_PCT, TP2_FAVORABLE_PCT, TP3_FAVORABLE_PCT)
TP_FRACTIONS = (TP1_CLOSE_FRACTION, TP2_CLOSE_FRACTION, TP3_CLOSE_FRACTION)
TP_LABELS = ("TAKE_PROFIT_1", "TAKE_PROFIT_2", "TAKE_PROFIT_3")


def compute_ema_cross_side(close: pd.Series, *, fast: int = FAST_SPAN, slow: int = SLOW_SPAN, warmup_bars: int = WARMUP_BARS) -> pd.Series:
    """Causal per-bar side: +1 LONG signal, -1 SHORT signal, 0 none.

    Uses only ``close[0..i]`` to decide bar ``i``; no future bar is read.
    """

    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    prev_fast = ema_fast.shift(1)
    prev_slow = ema_slow.shift(1)
    long_signal = (prev_fast <= prev_slow) & (ema_fast > ema_slow)
    short_signal = (prev_fast >= prev_slow) & (ema_fast < ema_slow)
    side = pd.Series(0, index=close.index, dtype="int8")
    side = side.mask(long_signal.fillna(False), 1)
    side = side.mask(short_signal.fillna(False), -1)
    warmup_ok = np.arange(len(close)) >= (warmup_bars - 1)
    side = side.where(pd.Series(warmup_ok, index=close.index), 0)
    return side


def _validate_bars(bars: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in REQUIRED_BAR_COLUMNS if c not in bars.columns]
    if missing:
        raise ValueError(f"bars missing required columns: {missing}")
    frame = bars.sort_values("open_time").reset_index(drop=True)
    if frame["open_time"].duplicated().any():
        raise ValueError("duplicate open_time in bars")
    return frame


def _tp_stop_prices(side: int, entry_price: float) -> tuple[list[float], float]:
    direction = 1.0 if side == 1 else -1.0
    tp_prices = [entry_price * (1.0 + direction * pct / 100.0) for pct in TP_FAVORABLE_PCTS]
    stop_price = entry_price * (1.0 - direction * INITIAL_STOP_ADVERSE_PCT / 100.0)
    return tp_prices, stop_price


def _leg_return_fraction(side: int, entry_price: float, exit_price: float) -> float:
    return (exit_price - entry_price) / entry_price if side == 1 else (entry_price - exit_price) / entry_price


def replay_campaign(bars: pd.DataFrame, entry_index: int, side: int, decision_time: int) -> dict[str, Any]:
    """Replay one campaign starting at ``entry_index`` (the entry bar, i.e. next-open bar).

    Implements, in order, every bar: ADVERSE_FIRST stop check, then sequential
    same-direction TP fills, then a break-even stop activation that only takes
    effect starting the following bar. Returns the closed campaign including
    an explicit ``FORCED_END_OF_DATA_CLOSE`` leg if data runs out first.
    """

    n = len(bars)
    entry_row = bars.iloc[entry_index]
    entry_price = float(entry_row["open"])
    entry_time = int(entry_row["open_time"])
    tp_prices, initial_stop = _tp_stop_prices(side, entry_price)

    filled = [False, False, False]
    remaining_fraction = 1.0
    stop_price = initial_stop
    break_even_active = False
    break_even_pending = False
    legs: list[dict[str, Any]] = []

    cursor = entry_index
    closed = False
    while cursor < n:
        bar = bars.iloc[cursor]
        if break_even_pending:
            stop_price = entry_price
            break_even_active = True
            break_even_pending = False

        high = float(bar["high"])
        low = float(bar["low"])
        bar_close_time = int(bar["close_time"])

        stop_touched = (low <= stop_price) if side == 1 else (high >= stop_price)
        if stop_touched:
            reason = "BREAK_EVEN_STOP" if break_even_active else "PROTECTIVE_STOP"
            legs.append({
                "exit_reason": reason,
                "price": stop_price,
                "fraction": remaining_fraction,
                "exit_time": bar_close_time,
                "exit_index": cursor,
            })
            remaining_fraction = 0.0
            closed = True
            break

        tp1_filled_this_bar = False
        for level in range(3):
            if filled[level]:
                continue
            level_price = tp_prices[level]
            reached = (high >= level_price) if side == 1 else (low <= level_price)
            if not reached:
                break
            filled[level] = True
            fraction = TP_FRACTIONS[level]
            legs.append({
                "exit_reason": TP_LABELS[level],
                "price": level_price,
                "fraction": fraction,
                "exit_time": bar_close_time,
                "exit_index": cursor,
            })
            remaining_fraction -= fraction
            if level == 0:
                tp1_filled_this_bar = True

        if tp1_filled_this_bar and not break_even_active:
            break_even_pending = True
        if filled[2]:
            closed = True
            break
        cursor += 1

    if not closed:
        last_bar = bars.iloc[n - 1]
        legs.append({
            "exit_reason": "FORCED_END_OF_DATA_CLOSE",
            "price": float(last_bar["close"]),
            "fraction": remaining_fraction,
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
        "entry_index": entry_index,
        "entry_time": entry_time,
        "entry_price": entry_price,
        "exit_index": cursor,
        "legs": legs,
        "gross_return_fraction": float(gross_return_fraction),
        "gross_bps": float(gross_return_fraction * 10_000.0),
        "forced_end_of_data": legs[-1]["exit_reason"] == "FORCED_END_OF_DATA_CLOSE",
        "tp_fills": sum(1 for leg in legs if leg["exit_reason"].startswith("TAKE_PROFIT")),
    }


def replay_side_series(symbol: str, frame: pd.DataFrame, side_series: pd.Series, *, variant: str) -> list[dict[str, Any]]:
    """Replay non-overlapping campaigns from a precomputed per-bar side series.

    Split out from ``replay_symbol`` so the campaign-sequencing invariant (no
    new campaign starts while one is open) can be tested directly against a
    hand-built side series, independent of EMA math.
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
        campaign = replay_campaign(frame, index + 1, side, decision_time)
        campaign["symbol"] = symbol
        campaign["variant"] = variant
        campaigns.append(campaign)
        index = campaign["exit_index"] + 1
    return campaigns


def replay_symbol(symbol: str, bars: pd.DataFrame, *, variant: str) -> list[dict[str, Any]]:
    """Replay every non-overlapping campaign for one symbol under one variant."""

    frame = _validate_bars(bars)
    close = frame["close"].reset_index(drop=True)
    side_series = compute_ema_cross_side(close)
    return replay_side_series(symbol, frame, side_series, variant=variant)

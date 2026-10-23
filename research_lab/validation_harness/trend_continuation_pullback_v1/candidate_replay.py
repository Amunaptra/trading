from __future__ import annotations

import hashlib
from typing import Any

import numpy as np
import pandas as pd

from .dataset_manifest import has_regular_bars, split_for_time
from .regime_labeler import asof_regime


ONE_HOUR_MS = 3_600_000
FOUR_HOUR_MS = 4 * ONE_HOUR_MS
ATR_PERIOD = 14
EXPANSION_BARS = 6
MAX_PULLBACK_BARS = 8
OUTCOME_BARS = 24
MIN_MEMBERSHIP_BARS = 2160


def prepare_1h(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.sort_values("open_time").drop_duplicates("open_time").reset_index(drop=True).copy()
    previous_close = out["close"].shift(1)
    true_range = pd.concat(
        [
            out["high"] - out["low"],
            (out["high"] - previous_close).abs(),
            (out["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    out["true_range"] = true_range
    out["atr14"] = true_range.ewm(alpha=1.0 / ATR_PERIOD, adjust=False, min_periods=ATR_PERIOD).mean()
    return out


def prepare_direction_4h(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.sort_values("open_time").drop_duplicates("open_time").reset_index(drop=True).copy()
    out["ema50"] = out["close"].ewm(span=50, adjust=False, min_periods=50).mean()
    out["ema_slope_6"] = (out["ema50"] - out["ema50"].shift(6)) / 6.0
    regular = np.zeros(len(out), dtype=bool)
    opens = out["open_time"].to_numpy(dtype="int64")
    for index in range(55, len(out)):
        regular[index] = has_regular_bars(opens[index - 55 : index + 1], FOUR_HOUR_MS)
    out["context_gap_free"] = regular
    return out


def _asof_direction(context: pd.DataFrame, decision_time_ms: int) -> tuple[str | None, int]:
    close_times = context["close_time"].to_numpy(dtype="int64")
    index = int(np.searchsorted(close_times, decision_time_ms, side="right") - 1)
    if index < 55:
        return None, index
    row = context.iloc[index]
    if not bool(row["context_gap_free"]) or pd.isna(row["ema_slope_6"]):
        return None, index
    if row["close"] > row["ema50"] and row["ema_slope_6"] > 0:
        return "long", index
    if row["close"] < row["ema50"] and row["ema_slope_6"] < 0:
        return "short", index
    return "neutral", index


def _opportunity_id(symbol: str, side: str, decision_time: int) -> str:
    raw = f"trend_continuation_pullback_v1|{symbol}|{side}|{decision_time}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _directional_expansion(window: pd.DataFrame, side: str) -> tuple[bool, float, float]:
    if side == "long":
        start = float(window.iloc[0]["low"])
        peak = float(window["high"].max())
        amplitude = peak - start
        big_bar = (
            (window["true_range"] >= 1.5 * window["atr14"])
            & (window["close"] >= window["low"] + 0.75 * (window["high"] - window["low"]))
        ).any()
        return bool(amplitude >= 1.5 * float(window.iloc[-1]["atr14"]) and big_bar), start, peak
    start = float(window.iloc[0]["high"])
    trough = float(window["low"].min())
    amplitude = start - trough
    big_bar = (
        (window["true_range"] >= 1.5 * window["atr14"])
        & (window["close"] <= window["low"] + 0.25 * (window["high"] - window["low"]))
    ).any()
    return bool(amplitude >= 1.5 * float(window.iloc[-1]["atr14"]) and big_bar), start, trough


def _replay_outcome(
    one_hour: pd.DataFrame,
    entry_index: int,
    side: str,
    entry_price: float,
    stop_price: float,
    risk_r: float,
) -> tuple[dict[str, Any] | None, str | None]:
    if entry_index + OUTCOME_BARS > len(one_hour):
        return None, "outcome_unobservable"
    path = one_hour.iloc[entry_index : entry_index + OUTCOME_BARS]
    expected = entry_price + 2.0 * risk_r if side == "long" else entry_price - 2.0 * risk_r
    opens = path["open_time"].to_numpy(dtype="int64")
    if len(path) != OUTCOME_BARS or not has_regular_bars(opens, ONE_HOUR_MS):
        return None, "outcome_unobservable"

    first_passage: dict[str, int | None] = {str(level): None for level in (0.5, 1.0, 2.0, 3.0)}
    exit_reason = "horizon_timeout"
    exit_ref = float(path.iloc[-1]["close"])
    exit_time = int(path.iloc[-1]["close_time"])
    exit_bar_offset = OUTCOME_BARS
    for offset, (_, bar) in enumerate(path.iterrows(), start=1):
        if side == "long":
            stop_hit = float(bar["low"]) <= stop_price
            target_hit = float(bar["high"]) >= expected
            for level in (0.5, 1.0, 2.0, 3.0):
                key = str(level)
                if first_passage[key] is None and float(bar["high"]) >= entry_price + level * risk_r:
                    first_passage[key] = offset
        else:
            stop_hit = float(bar["high"]) >= stop_price
            target_hit = float(bar["low"]) <= expected
            for level in (0.5, 1.0, 2.0, 3.0):
                key = str(level)
                if first_passage[key] is None and float(bar["low"]) <= entry_price - level * risk_r:
                    first_passage[key] = offset
        if stop_hit:
            exit_reason = "stop"
            exit_ref = stop_price
            exit_time = int(bar["close_time"])
            exit_bar_offset = offset
            break
        if target_hit:
            exit_reason = "target_2R"
            exit_ref = expected
            exit_time = int(bar["close_time"])
            exit_bar_offset = offset
            break

    observed_path = path.iloc[:exit_bar_offset].copy()
    if exit_reason == "stop":
        exit_open = float(observed_path.iloc[-1]["open"])
        if side == "long":
            observed_path.loc[observed_path.index[-1], "high"] = max(exit_open, stop_price)
            observed_path.loc[observed_path.index[-1], "low"] = stop_price
        else:
            observed_path.loc[observed_path.index[-1], "low"] = min(exit_open, stop_price)
            observed_path.loc[observed_path.index[-1], "high"] = stop_price
    elif exit_reason == "target_2R":
        if side == "long":
            observed_path.loc[observed_path.index[-1], "high"] = expected
        else:
            observed_path.loc[observed_path.index[-1], "low"] = expected
    if side == "long":
        mfe_r = max(0.0, (float(observed_path["high"].max()) - entry_price) / risk_r)
        mae_r = min(0.0, (float(observed_path["low"].min()) - entry_price) / risk_r)
    else:
        mfe_r = max(0.0, (entry_price - float(observed_path["low"].min())) / risk_r)
        mae_r = min(0.0, (entry_price - float(observed_path["high"].max())) / risk_r)
    if exit_reason == "target_2R":
        realized_r = 2.0
    elif exit_reason == "stop":
        realized_r = -1.0
    elif side == "long":
        realized_r = (exit_ref - entry_price) / risk_r
    else:
        realized_r = (entry_price - exit_ref) / risk_r
    return {
        "target_2r": expected,
        "exit_reason": exit_reason,
        "exit_ref_price": exit_ref,
        "exit_time": exit_time,
        "exit_bar_offset": exit_bar_offset,
        "mfe_r": float(mfe_r),
        "mae_r": float(mae_r),
        "mfe_giveback_r": float(max(0.0, mfe_r - realized_r)),
        "first_passage_bar": first_passage,
        "outcome_path_start": int(path.iloc[0]["open_time"]),
        "outcome_path_end": int(observed_path.iloc[-1]["close_time"]),
        "fixed_horizon_path_end": int(path.iloc[-1]["close_time"]),
    }, None


def generate_symbol_replays(
    symbol: str,
    one_hour_raw: pd.DataFrame,
    four_hour_raw: pd.DataFrame,
    market_regimes: pd.DataFrame,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    one_hour = prepare_1h(one_hour_raw)
    four_hour = prepare_direction_4h(four_hour_raw)
    if one_hour.empty or four_hour.empty:
        return [], []
    opens = one_hour["open_time"].to_numpy(dtype="int64")
    records: dict[tuple[str, str, int], dict[str, Any]] = {}
    exclusions: list[dict[str, Any]] = []

    for expansion_end in range(max(ATR_PERIOD - 1, EXPANSION_BARS - 1), len(one_hour) - 1):
        expansion_start_index = expansion_end - EXPANSION_BARS + 1
        expansion = one_hour.iloc[expansion_start_index : expansion_end + 1]
        if expansion["atr14"].isna().any():
            continue
        for side in ("long", "short"):
            expansion_ok, structure_start, extreme = _directional_expansion(expansion, side)
            if not expansion_ok:
                continue
            denominator = abs(extreme - structure_start)
            if denominator <= 0:
                continue
            pullback_low = float("inf")
            pullback_high = float("-inf")
            max_trigger = min(len(one_hour) - 2, expansion_end + MAX_PULLBACK_BARS)
            for trigger_index in range(expansion_end + 1, max_trigger + 1):
                bar = one_hour.iloc[trigger_index]
                pullback_low = min(pullback_low, float(bar["low"]))
                pullback_high = max(pullback_high, float(bar["high"]))
                if side == "long":
                    retrace = (extreme - pullback_low) / denominator
                    invalid = bool((one_hour.iloc[expansion_end + 1 : trigger_index + 1]["close"] < structure_start).any())
                    reclaim = float(bar["close"]) > extreme
                else:
                    retrace = (pullback_high - extreme) / denominator
                    invalid = bool((one_hour.iloc[expansion_end + 1 : trigger_index + 1]["close"] > structure_start).any())
                    reclaim = float(bar["close"]) < extreme
                if invalid or retrace > 0.62:
                    break
                if retrace < 0.30 or not reclaim:
                    continue

                decision_time = int(bar["close_time"])
                entry_index = trigger_index + 1
                entry_time = int(one_hour.iloc[entry_index]["open_time"])
                split = split_for_time(entry_time)
                if split is None or trigger_index + 1 < MIN_MEMBERSHIP_BARS:
                    break
                if entry_time != int(bar["open_time"]) + ONE_HOUR_MS:
                    exclusions.append(
                        {
                            "symbol": symbol,
                            "side": side,
                            "split": split,
                            "decision_time": decision_time,
                            "entry_time": entry_time,
                            "reason": "data_gap",
                        }
                    )
                    break
                feature_start = max(0, expansion_start_index - ATR_PERIOD)
                if not has_regular_bars(opens[feature_start : trigger_index + 1], ONE_HOUR_MS):
                    exclusions.append(
                        {
                            "symbol": symbol,
                            "side": side,
                            "split": split,
                            "decision_time": decision_time,
                            "entry_time": entry_time,
                            "reason": "data_gap",
                        }
                    )
                    break
                context_side, context_index = _asof_direction(four_hour, decision_time)
                if context_side != side:
                    break
                regime = asof_regime(market_regimes, decision_time)
                if regime == "warmup_undefined":
                    exclusions.append(
                        {
                            "symbol": symbol,
                            "side": side,
                            "split": split,
                            "decision_time": decision_time,
                            "entry_time": entry_time,
                            "reason": "regime_warmup_undefined",
                        }
                    )
                    break
                entry_price = float(one_hour.iloc[entry_index]["open"])
                atr = float(bar["atr14"])
                if side == "long":
                    stop_price = min(pullback_low, entry_price - atr) - 0.1 * atr
                    risk_r = entry_price - stop_price
                else:
                    stop_price = max(pullback_high, entry_price + atr) + 0.1 * atr
                    risk_r = stop_price - entry_price
                if not np.isfinite(risk_r) or risk_r <= 0:
                    break
                outcome, outcome_error = _replay_outcome(
                    one_hour,
                    entry_index,
                    side,
                    entry_price,
                    stop_price,
                    risk_r,
                )
                if outcome_error:
                    exclusions.append(
                        {
                            "symbol": symbol,
                            "side": side,
                            "split": split,
                            "decision_time": decision_time,
                            "entry_time": entry_time,
                            "reason": outcome_error,
                        }
                    )
                    break
                key = (symbol, side, decision_time)
                records.setdefault(
                    key,
                    {
                        "opportunity_id": _opportunity_id(symbol, side, decision_time),
                        "strategy_id": "trend_continuation_pullback_v1",
                        "symbol": symbol,
                        "side": side,
                        "split": split,
                        "decision_time": decision_time,
                        "entry_time": entry_time,
                        "entry_ref_price": entry_price,
                        "stop_price": float(stop_price),
                        "risk_r_price": float(risk_r),
                        "atr14": atr,
                        "expansion_start_index": int(expansion_start_index),
                        "expansion_end_time": int(one_hour.iloc[expansion_end]["close_time"]),
                        "pullback_bars": int(trigger_index - expansion_end),
                        "pullback_retrace": float(retrace),
                        "membership_closed_1h_bars": int(trigger_index + 1),
                        "direction_context_4h_index": int(context_index),
                        "market_regime": regime,
                        **(outcome or {}),
                    },
                )
                break
    return list(records.values()), exclusions

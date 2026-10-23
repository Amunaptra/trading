from __future__ import annotations

from typing import Any

import pandas as pd

from research_lab.validation_harness.trend_continuation_pullback_v1.dataset_manifest import (
    has_regular_bars,
)

ONE_HOUR_MS = 3_600_000
OUTCOME_BARS = 24


def replay_outcome(
    one_hour: pd.DataFrame,
    entry_index: int,
    side: str,
    entry_price: float,
    stop_price: float,
    risk_r: float,
) -> tuple[dict[str, Any] | None, str | None]:
    """Strategy-agnostic 1h outcome replay (first-passage / MFE-MAE / exit).

    Byte-faithful extraction of trend_continuation_pullback_v1.candidate_replay._replay_outcome
    so any strategy's (entry_index, side, entry_price, stop, risk_r) can be measured identically.
    """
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

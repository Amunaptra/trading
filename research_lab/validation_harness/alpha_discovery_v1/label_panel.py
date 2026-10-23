from __future__ import annotations

import hashlib
from typing import Any

import numpy as np
import pandas as pd

from . import TIMEFRAMES


ATR_PERIOD = 14
STOP_ATR_MULTIPLIER = 1.5


def prepare_bars(frame: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    contract = TIMEFRAMES[timeframe]
    bars = (
        frame.sort_values(["open_time", "close_time"])
        .drop_duplicates("open_time", keep="last")
        .reset_index(drop=True)
        .copy()
    )
    previous_close = bars["close"].shift(1)
    true_range = pd.concat(
        [
            bars["high"] - bars["low"],
            (bars["high"] - previous_close).abs(),
            (bars["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    bars["atr14"] = true_range.rolling(
        ATR_PERIOD,
        min_periods=ATR_PERIOD,
    ).mean()
    if len(bars) > 1:
        deltas = np.diff(bars["open_time"].to_numpy(dtype="int64"))
        bars["previous_bar_gap"] = np.r_[False, deltas != contract.bar_ms]
    else:
        bars["previous_bar_gap"] = False
    return bars


def _opportunity_id(
    symbol: str,
    timeframe: str,
    side: str,
    decision_time: int,
) -> str:
    raw = f"alpha_discovery_v1|{symbol}|{timeframe}|{side}|{decision_time}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _path_diagnostics(
    path: pd.DataFrame,
    side: str,
    entry_price: float,
    stop_price: float,
    risk_price: float,
) -> dict[str, Any]:
    highs = path["high"].to_numpy(dtype="float64")
    lows = path["low"].to_numpy(dtype="float64")
    if side == "long":
        favorable = (highs - entry_price) / risk_price
        adverse = (entry_price - lows) / risk_price
    else:
        favorable = (entry_price - lows) / risk_price
        adverse = (highs - entry_price) / risk_price
    stop_index: int | None = None
    for index, row in path.reset_index(drop=True).iterrows():
        stop_hit = (
            float(row["low"]) <= stop_price
            if side == "long"
            else float(row["high"]) >= stop_price
        )
        if stop_hit:
            stop_index = index
            break
    favorable_observed = (
        favorable
        if stop_index is None
        else favorable[:stop_index]
    )
    adverse_observed = (
        adverse
        if stop_index is None
        else adverse[: stop_index + 1]
    )
    first_passage: dict[str, int | None] = {}
    for level in (0.5, 1.0, 2.0):
        reached = np.flatnonzero(favorable_observed >= level)
        first_passage[str(level)] = int(reached[0] + 1) if len(reached) else None
    return {
        "mfe_r": (
            float(np.max(favorable_observed))
            if len(favorable_observed)
            else 0.0
        ),
        "mae_r": float(np.max(adverse_observed)),
        "first_passage_bar": first_passage,
        "overlay_stop_hit": stop_index is not None,
        "overlay_stop_bar": stop_index + 1 if stop_index is not None else None,
        "overlay_exit_ref_price": (
            float(stop_price)
            if stop_index is not None
            else float(path.iloc[-1]["close"])
        ),
        "same_bar_rule": "stop_first",
    }


def generate_raw_replays(
    symbol: str,
    timeframe: str,
    raw_bars: pd.DataFrame,
    membership_start_ms: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    contract = TIMEFRAMES[timeframe]
    bars = prepare_bars(raw_bars, timeframe)
    replays: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    last_decision_index = len(bars) - contract.holding_bars - 1
    for index in range(max(0, ATR_PERIOD - 1), max(0, last_decision_index + 1)):
        row = bars.iloc[index]
        decision_time = int(row["close_time"])
        if decision_time < membership_start_ms:
            continue
        entry_index = index + 1
        exit_index = index + contract.holding_bars
        path = bars.iloc[entry_index : exit_index + 1]
        expected = np.arange(
            int(bars.iloc[entry_index]["open_time"]),
            int(bars.iloc[entry_index]["open_time"])
            + contract.holding_bars * contract.bar_ms,
            contract.bar_ms,
            dtype="int64",
        )
        actual = path["open_time"].to_numpy(dtype="int64")
        if len(path) != contract.holding_bars or not np.array_equal(expected, actual):
            exclusions.append(
                {
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "decision_time": decision_time,
                    "reason": "outcome_path_gap",
                }
            )
            continue
        entry_time = int(path.iloc[0]["open_time"])
        if entry_time <= decision_time:
            raise RuntimeError("entry_open_time must be strictly after decision_time")
        exit_time = int(path.iloc[-1]["close_time"])
        entry_price = float(path.iloc[0]["open"])
        exit_price = float(path.iloc[-1]["close"])
        atr = float(row["atr14"])
        if not np.isfinite(atr) or atr <= 0:
            exclusions.append(
                {
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "decision_time": decision_time,
                    "reason": "atr_unavailable",
                }
            )
            continue
        risk_price = STOP_ATR_MULTIPLIER * atr
        for side in ("long", "short"):
            stop_price = (
                entry_price - risk_price
                if side == "long"
                else entry_price + risk_price
            )
            replays.append(
                {
                    "opportunity_id": _opportunity_id(
                        symbol,
                        timeframe,
                        side,
                        decision_time,
                    ),
                    "strategy_id": "alpha_discovery_v1",
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "side": side,
                    "decision_time": decision_time,
                    "entry_time": entry_time,
                    "exit_time": exit_time,
                    "entry_ref_price": entry_price,
                    "exit_ref_price": exit_price,
                    "holding_bars": contract.holding_bars,
                    "holding_ms": contract.holding_ms,
                    "atr14": atr,
                    "stop_atr_multiplier": STOP_ATR_MULTIPLIER,
                    "stop_price": stop_price,
                    **_path_diagnostics(
                        path,
                        side,
                        entry_price,
                        stop_price,
                        risk_price,
                    ),
                }
            )
    return replays, exclusions


def build_forward_label_panel(
    symbol: str,
    timeframe: str,
    raw_bars: pd.DataFrame,
    membership_start_ms: int,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    contract = TIMEFRAMES[timeframe]
    bars = prepare_bars(raw_bars, timeframe)
    if bars.empty:
        return pd.DataFrame(), []
    labels = pd.DataFrame(
        {
            "symbol": symbol,
            "timeframe": timeframe,
            "decision_time": bars["close_time"].astype("int64"),
            "entry_time": bars["open_time"].shift(-1),
            "entry_ref_price": bars["open"].shift(-1),
            "exit_time": bars["close_time"].shift(-contract.holding_bars),
            "exit_ref_price": bars["close"].shift(-contract.holding_bars),
            "atr14_label": bars["atr14"],
        }
    )
    path_complete = pd.Series(True, index=bars.index)
    for offset in range(1, contract.holding_bars + 1):
        expected = bars["open_time"] + offset * contract.bar_ms
        path_complete &= bars["open_time"].shift(-offset).eq(expected)
    labels["path_complete"] = path_complete
    labels["forward_log_return_4"] = np.log(
        labels["exit_ref_price"] / labels["entry_ref_price"]
    )
    eligible = (
        labels["decision_time"].ge(int(membership_start_ms))
        & labels["path_complete"]
        & labels["atr14_label"].gt(0.0)
        & labels[
            [
                "entry_time",
                "entry_ref_price",
                "exit_time",
                "exit_ref_price",
                "forward_log_return_4",
            ]
        ].notna().all(axis=1)
    )
    exclusions = [
        {
            "symbol": symbol,
            "timeframe": timeframe,
            "decision_time": int(row["decision_time"]),
            "reason": "outcome_path_gap",
        }
        for _, row in labels[
            labels["decision_time"].ge(int(membership_start_ms))
            & labels["exit_time"].notna()
            & ~labels["path_complete"]
        ].iterrows()
    ]
    output = labels[eligible].copy()
    output["entry_time"] = output["entry_time"].astype("int64")
    output["exit_time"] = output["exit_time"].astype("int64")
    if not output.empty and not bool(
        (output["entry_time"] > output["decision_time"]).all()
    ):
        raise RuntimeError("entry_time must be strictly after decision_time")
    return output.reset_index(drop=True), exclusions

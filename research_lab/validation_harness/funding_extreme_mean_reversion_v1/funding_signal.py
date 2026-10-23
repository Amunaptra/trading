from __future__ import annotations

import hashlib
from typing import Any

import numpy as np
import pandas as pd

from research_lab.validation_harness.trend_continuation_pullback_v1.candidate_replay import (
    ONE_HOUR_MS,
    _replay_outcome,
    prepare_1h,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.regime_labeler import (
    asof_regime,
)

from . import STRATEGY_ID
from .dataset_manifest import has_regular_bars, split_for_time


ATR_PERIOD = 14
FUNDING_HISTORY_EVENTS = 30
MIN_FUNDING_HISTORY_EVENTS = 20
MIN_MEMBERSHIP_BARS = 2160
THETA_FROZEN = 2.7143000032
STOP_ATR_BASE = 1.0
STOP_ATR_BUFFER = 0.1
INDEPENDENCE_WINDOW_MS = 24 * ONE_HOUR_MS


def _opportunity_id(symbol: str, side: str, decision_time: int) -> str:
    raw = f"{STRATEGY_ID}|{symbol}|{side}|{decision_time}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def funding_zscore(
    prior_rates: np.ndarray,
    current_rate: float,
) -> tuple[float | None, float | None, float | None]:
    if len(prior_rates) < MIN_FUNDING_HISTORY_EVENTS:
        return None, None, None
    history = np.asarray(prior_rates[-FUNDING_HISTORY_EVENTS:], dtype="float64")
    mean = float(np.mean(history))
    std = float(np.std(history, ddof=0))
    if not np.isfinite(std) or std <= 0:
        return None, mean, std
    return float((current_rate - mean) / std), mean, std


def _next_entry_index(one_hour: pd.DataFrame, decision_time: int) -> int:
    opens = one_hour["open_time"].to_numpy(dtype="int64")
    return int(np.searchsorted(opens, decision_time, side="right"))


def select_fixed_24h_nonoverlap(
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    selected: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    last_selected_by_split: dict[str, int] = {}
    for row in sorted(rows, key=lambda value: int(value["decision_time"])):
        split = str(row["split"])
        decision_time = int(row["decision_time"])
        last_selected = last_selected_by_split.get(split)
        if last_selected is not None and decision_time < last_selected + INDEPENDENCE_WINDOW_MS:
            exclusions.append(
                {
                    "opportunity_id": row["opportunity_id"],
                    "symbol": row["symbol"],
                    "side": row["side"],
                    "split": split,
                    "decision_time": decision_time,
                    "entry_time": row["entry_time"],
                    "funding_zscore": row["funding_zscore"],
                    "reason": "fixed_24h_overlap",
                }
            )
            continue
        last_selected_by_split[split] = decision_time
        selected.append(row)
    return selected, exclusions


def generate_symbol_replays(
    symbol: str,
    one_hour_raw: pd.DataFrame,
    funding_raw: pd.DataFrame,
    market_regimes: pd.DataFrame,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    one_hour = prepare_1h(one_hour_raw)
    funding = (
        funding_raw.sort_values("timestamp")
        .drop_duplicates(["symbol", "timestamp"], keep="last")
        .reset_index(drop=True)
    )
    if one_hour.empty or funding.empty:
        return [], []

    opens = one_hour["open_time"].to_numpy(dtype="int64")
    closes = one_hour["close_time"].to_numpy(dtype="int64")
    records: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []

    for funding_index, event in funding.iterrows():
        decision_time = int(event["timestamp"])
        current_rate = float(event["funding_rate"])
        prior = funding.iloc[max(0, funding_index - FUNDING_HISTORY_EVENTS) : funding_index]
        zscore, trailing_mean, trailing_std = funding_zscore(
            prior["funding_rate"].to_numpy(dtype="float64"),
            current_rate,
        )
        if zscore is None:
            entry_index = _next_entry_index(one_hour, decision_time)
            if entry_index < len(one_hour):
                entry_time = int(one_hour.iloc[entry_index]["open_time"])
                split = split_for_time(entry_time)
                if split is not None:
                    exclusions.append(
                        {
                            "symbol": symbol,
                            "split": split,
                            "decision_time": decision_time,
                            "entry_time": entry_time,
                            "funding_history_count": int(len(prior)),
                            "reason": (
                                "funding_history_insufficient"
                                if len(prior) < MIN_FUNDING_HISTORY_EVENTS
                                else "funding_trailing_std_zero"
                            ),
                        }
                    )
            continue
        if abs(zscore) < THETA_FROZEN:
            continue
        side = "short" if zscore >= THETA_FROZEN else "long"
        entry_index = _next_entry_index(one_hour, decision_time)
        if entry_index >= len(one_hour):
            continue
        entry_time = int(one_hour.iloc[entry_index]["open_time"])
        split = split_for_time(entry_time)
        if split is None:
            continue

        membership_count = int(np.searchsorted(closes, decision_time, side="right"))
        if membership_count < MIN_MEMBERSHIP_BARS:
            exclusions.append(
                {
                    "symbol": symbol,
                    "side": side,
                    "split": split,
                    "decision_time": decision_time,
                    "entry_time": entry_time,
                    "funding_zscore": zscore,
                    "reason": "membership_history_insufficient",
                }
            )
            continue

        asof_index = membership_count - 1
        if asof_index < ATR_PERIOD - 1:
            continue
        feature_start = asof_index - ATR_PERIOD + 1
        if (
            entry_time <= decision_time
            or not has_regular_bars(opens[feature_start : asof_index + 1], ONE_HOUR_MS)
        ):
            exclusions.append(
                {
                    "symbol": symbol,
                    "side": side,
                    "split": split,
                    "decision_time": decision_time,
                    "entry_time": entry_time,
                    "funding_zscore": zscore,
                    "reason": "data_gap",
                }
            )
            continue
        atr = float(one_hour.iloc[asof_index]["atr14"])
        if not np.isfinite(atr) or atr <= 0:
            exclusions.append(
                {
                    "symbol": symbol,
                    "side": side,
                    "split": split,
                    "decision_time": decision_time,
                    "entry_time": entry_time,
                    "funding_zscore": zscore,
                    "reason": "atr_unavailable",
                }
            )
            continue

        regime = asof_regime(market_regimes, decision_time)
        if regime == "warmup_undefined":
            exclusions.append(
                {
                    "symbol": symbol,
                    "side": side,
                    "split": split,
                    "decision_time": decision_time,
                    "entry_time": entry_time,
                    "funding_zscore": zscore,
                    "reason": "regime_warmup_undefined",
                }
            )
            continue

        entry_price = float(one_hour.iloc[entry_index]["open"])
        stop_distance = (STOP_ATR_BASE + STOP_ATR_BUFFER) * atr
        stop_price = (
            entry_price - stop_distance if side == "long" else entry_price + stop_distance
        )
        outcome, outcome_error = _replay_outcome(
            one_hour,
            entry_index,
            side,
            entry_price,
            stop_price,
            stop_distance,
        )
        if outcome_error:
            exclusions.append(
                {
                    "symbol": symbol,
                    "side": side,
                    "split": split,
                    "decision_time": decision_time,
                    "entry_time": entry_time,
                    "funding_zscore": zscore,
                    "reason": outcome_error,
                }
            )
            continue

        records.append(
            {
                "opportunity_id": _opportunity_id(symbol, side, decision_time),
                "strategy_id": STRATEGY_ID,
                "symbol": symbol,
                "side": side,
                "split": split,
                "decision_time": decision_time,
                "entry_time": entry_time,
                "entry_ref_price": entry_price,
                "stop_price": float(stop_price),
                "risk_r_price": float(stop_distance),
                "atr14": atr,
                "stop_atr_base": STOP_ATR_BASE,
                "stop_atr_buffer": STOP_ATR_BUFFER,
                "funding_rate": current_rate,
                "funding_zscore": zscore,
                "funding_trailing_mean": trailing_mean,
                "funding_trailing_std_ddof0": trailing_std,
                "funding_history_count": int(len(prior)),
                "theta_frozen": THETA_FROZEN,
                "membership_closed_1h_bars": membership_count,
                "market_regime": regime,
                **(outcome or {}),
            }
        )
    return records, exclusions

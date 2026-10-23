from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Any

import numpy as np
import pandas as pd

from research_lab.validation_harness.trend_continuation_pullback_v1.candidate_replay import (
    ONE_HOUR_MS,
    _replay_outcome,
    prepare_1h,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.dataset_manifest import (
    has_regular_bars,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.regime_labeler import (
    asof_regime,
)

from . import STRATEGY_ID
from .dataset_manifest import split_for_time


OI_CADENCE_MS = 15 * 60 * 1000
MAX_ASOF_AGE_MS = 30 * 60 * 1000
OI_CHANGE_BARS = 6
TRAILING_EVENTS = 30
MIN_TRAILING_EVENTS = 20
MIN_MEMBERSHIP_BARS = 2160
THETA_FROZEN = 2.6848500828
STOP_ATR_BASE = 1.0
STOP_ATR_BUFFER = 0.1
INDEPENDENCE_WINDOW_MS = 24 * ONE_HOUR_MS


def _opportunity_id(symbol: str, side: str, decision_time: int) -> str:
    raw = f"{STRATEGY_ID}|{symbol}|{side}|{decision_time}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def compute_oi_features(one_hour_raw: pd.DataFrame, oi_raw: pd.DataFrame) -> pd.DataFrame:
    one_hour = prepare_1h(one_hour_raw)
    oi = (
        oi_raw.sort_values("timestamp")
        .drop_duplicates("timestamp", keep="last")
        .reset_index(drop=True)
    )
    if one_hour.empty:
        return one_hour
    if oi.empty:
        out = one_hour.copy()
        for name in ("oi", "oi_timestamp", "oi_asof_age_ms", "doi", "price_return_6h", "oi_zscore"):
            out[name] = np.nan
        out["oi_covered"] = False
        return out

    decision_times = one_hour["close_time"].to_numpy(dtype="int64")
    oi_times = oi["timestamp"].to_numpy(dtype="int64")
    oi_values = oi["open_interest"].to_numpy(dtype="float64")
    indices = np.searchsorted(oi_times, decision_times, side="right") - 1
    present = indices >= 0
    aligned_values = np.full(len(one_hour), np.nan, dtype="float64")
    aligned_times = np.full(len(one_hour), -1, dtype="int64")
    aligned_values[present] = oi_values[indices[present]]
    aligned_times[present] = oi_times[indices[present]]
    ages = decision_times - aligned_times

    out = one_hour.copy()
    out["oi"] = aligned_values
    out["oi_timestamp"] = aligned_times
    out["oi_asof_age_ms"] = ages
    out["oi_covered"] = (
        present & (ages >= 0) & (ages <= MAX_ASOF_AGE_MS)
    )
    out["doi"] = np.log(out["oi"] / out["oi"].shift(OI_CHANGE_BARS))
    out["price_return_6h"] = np.log(
        out["close"] / out["close"].shift(OI_CHANGE_BARS)
    )
    prior = out["doi"].shift(1)
    mean = prior.rolling(
        TRAILING_EVENTS, min_periods=MIN_TRAILING_EVENTS
    ).mean()
    std = prior.rolling(
        TRAILING_EVENTS, min_periods=MIN_TRAILING_EVENTS
    ).std(ddof=0)
    out["oi_trailing_mean"] = mean
    out["oi_trailing_std_ddof0"] = std
    out["oi_zscore"] = (out["doi"] - mean) / std
    return out


def frozen_theta_from_train(values: list[float]) -> float:
    if not values:
        raise RuntimeError("OI theta train pool is empty")
    return round(
        float(np.quantile(np.asarray(values, dtype="float64"), 0.95, method="linear")),
        10,
    )


def frozen_fade_side(price_return_6h: float) -> str | None:
    if not np.isfinite(price_return_6h) or price_return_6h == 0.0:
        return None
    return "short" if price_return_6h > 0 else "long"


def select_fixed_24h_nonoverlap(
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    selected: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    last_by_split: dict[str, int] = {}
    for row in sorted(rows, key=lambda item: int(item["decision_time"])):
        split = str(row["split"])
        decision_time = int(row["decision_time"])
        previous = last_by_split.get(split)
        if previous is not None and decision_time < previous + INDEPENDENCE_WINDOW_MS:
            exclusions.append(
                {
                    "opportunity_id": row["opportunity_id"],
                    "symbol": row["symbol"],
                    "side": row["side"],
                    "split": split,
                    "decision_time": decision_time,
                    "entry_time": row.get("entry_time"),
                    "oi_zscore": row["oi_zscore"],
                    "reason": "fixed_24h_overlap",
                }
            )
            continue
        last_by_split[split] = decision_time
        selected.append(row)
    return selected, exclusions


def generate_symbol_replays(
    symbol: str,
    one_hour_raw: pd.DataFrame,
    oi_raw: pd.DataFrame,
    market_regimes: pd.DataFrame,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[float],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    features = compute_oi_features(one_hour_raw, oi_raw)
    if features.empty:
        return [], [], [], [], []

    opens = features["open_time"].to_numpy(dtype="int64")
    train_abs_z: list[float] = []
    replays: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    capacity_events: list[dict[str, Any]] = []
    diagnostic: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"count": 0, "first_decision_time": 0, "last_decision_time": 0}
    )

    def count(split: str, reason: str, decision_time: int) -> None:
        item = diagnostic[(split, reason)]
        item["count"] += 1
        if not item["first_decision_time"]:
            item["first_decision_time"] = decision_time
        item["last_decision_time"] = decision_time

    required_window = OI_CHANGE_BARS + TRAILING_EVENTS
    for index, row in features.iterrows():
        decision_time = int(row["close_time"])
        split = split_for_time(decision_time)
        if split is None:
            continue
        count(split, "decision_points", decision_time)
        if index + 1 < MIN_MEMBERSHIP_BARS:
            count(split, "membership_history_insufficient", decision_time)
            continue
        if index < required_window:
            count(split, "oi_history_insufficient", decision_time)
            continue
        window = features.iloc[index - required_window : index + 1]
        if (
            len(window) != required_window + 1
            or not has_regular_bars(
                opens[index - required_window : index + 1], ONE_HOUR_MS
            )
            or not bool(window["oi_covered"].all())
        ):
            count(split, "oi_data_gap", decision_time)
            continue
        zscore = float(row["oi_zscore"])
        price_return = float(row["price_return_6h"])
        if not np.isfinite(zscore):
            count(split, "oi_history_insufficient", decision_time)
            continue
        regime = asof_regime(market_regimes, decision_time)
        if regime == "warmup_undefined":
            count(split, "regime_warmup_undefined", decision_time)
            continue
        atr = float(row["atr14"])
        if not np.isfinite(atr) or atr <= 0:
            count(split, "atr_unavailable", decision_time)
            continue
        count(split, "eligible_z_observations", decision_time)
        side = frozen_fade_side(price_return)
        if side is None:
            count(split, "price_flat_direction_undefined", decision_time)
            continue
        if split == "train":
            train_abs_z.append(abs(zscore))
        if abs(zscore) < THETA_FROZEN:
            continue

        opportunity_id = _opportunity_id(symbol, side, decision_time)
        capacity_event = {
            "opportunity_id": opportunity_id,
            "strategy_id": STRATEGY_ID,
            "symbol": symbol,
            "side": side,
            "split": split,
            "decision_time": decision_time,
            "oi_zscore": zscore,
            "market_regime": regime,
        }
        capacity_events.append(capacity_event)
        count(split, "raw_extreme_events", decision_time)
        if split == "train":
            continue

        entry_index = int(np.searchsorted(opens, decision_time, side="right"))
        if entry_index >= len(features):
            count(split, "outcome_unobservable", decision_time)
            exclusions.append({**capacity_event, "reason": "outcome_unobservable"})
            continue
        entry_time = int(features.iloc[entry_index]["open_time"])
        if entry_time <= decision_time:
            count(split, "entry_not_strictly_after_decision", decision_time)
            exclusions.append(
                {
                    **capacity_event,
                    "entry_time": entry_time,
                    "reason": "entry_not_strictly_after_decision",
                }
            )
            continue
        entry_price = float(features.iloc[entry_index]["open"])
        risk_r = (STOP_ATR_BASE + STOP_ATR_BUFFER) * atr
        stop_price = entry_price - risk_r if side == "long" else entry_price + risk_r
        outcome, outcome_error = _replay_outcome(
            features,
            entry_index,
            side,
            entry_price,
            stop_price,
            risk_r,
        )
        if outcome_error:
            count(split, outcome_error, decision_time)
            exclusions.append(
                {
                    **capacity_event,
                    "entry_time": entry_time,
                    "reason": outcome_error,
                }
            )
            continue
        replays.append(
            {
                **capacity_event,
                "entry_time": entry_time,
                "entry_ref_price": entry_price,
                "stop_price": float(stop_price),
                "risk_r_price": float(risk_r),
                "atr14": atr,
                "stop_atr_base": STOP_ATR_BASE,
                "stop_atr_buffer": STOP_ATR_BUFFER,
                "oi_change_6h": float(row["doi"]),
                "oi_zscore": zscore,
                "oi_trailing_mean": float(row["oi_trailing_mean"]),
                "oi_trailing_std_ddof0": float(row["oi_trailing_std_ddof0"]),
                "price_return_6h": price_return,
                "oi_asof_timestamp": int(row["oi_timestamp"]),
                "oi_asof_age_ms": int(row["oi_asof_age_ms"]),
                "theta_frozen": THETA_FROZEN,
                "membership_closed_1h_bars": index + 1,
                **(outcome or {}),
            }
        )

    diagnostic_rows = [
        {
            "symbol": symbol,
            "split": split,
            "reason": reason,
            **values,
        }
        for (split, reason), values in sorted(diagnostic.items())
    ]
    return replays, exclusions, train_abs_z, capacity_events, diagnostic_rows

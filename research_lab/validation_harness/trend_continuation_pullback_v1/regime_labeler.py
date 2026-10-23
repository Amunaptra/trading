from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import NOT_PROMOTION_ELIGIBLE
from .dataset_manifest import TRAIN_END_MS, TRAIN_START_MS, canonical_sha256


EMA_SPAN = 50
SLOPE_LOOKBACK = 6
VOL_WINDOW = 30
WARMUP_BARS = 56


def compute_regime_features(btc_4h: pd.DataFrame) -> pd.DataFrame:
    frame = btc_4h.sort_values("open_time").drop_duplicates("open_time").reset_index(drop=True).copy()
    close = frame["close"].astype("float64")
    frame["ema50"] = close.ewm(span=EMA_SPAN, adjust=False, min_periods=EMA_SPAN).mean()
    frame["slope"] = (frame["ema50"] - frame["ema50"].shift(SLOPE_LOOKBACK)) / frame[
        "ema50"
    ].shift(SLOPE_LOOKBACK)
    log_return = np.log(close / close.shift(1))
    frame["rv30"] = log_return.rolling(VOL_WINDOW, min_periods=VOL_WINDOW).std(ddof=0)
    frame.loc[frame.index < WARMUP_BARS - 1, ["slope", "rv30"]] = np.nan
    return frame


def fit_train_thresholds(features: pd.DataFrame, code_bundle_sha256: str, git_commit: str) -> dict[str, Any]:
    train = features[
        (features["close_time"] >= TRAIN_START_MS)
        & (features["close_time"] < TRAIN_END_MS)
        & features["slope"].notna()
        & features["rv30"].notna()
    ]
    if train.empty:
        raise RuntimeError("MarketRegimeV1 train window has no defined bars")
    abs_slope = np.abs(train["slope"].to_numpy(dtype="float64"))
    rv = train["rv30"].to_numpy(dtype="float64")
    theta = round(float(np.quantile(abs_slope, 0.60, method="linear")), 10)
    low = round(float(np.quantile(rv, 1.0 / 3.0, method="linear")), 10)
    high = round(float(np.quantile(rv, 2.0 / 3.0, method="linear")), 10)
    artifact = {
        "schema_version": "MarketRegimeV1Thresholds",
        "stamp": NOT_PROMOTION_ELIGIBLE,
        "theta_up": theta,
        "theta_down": theta,
        "train_tercile_33": low,
        "train_tercile_67": high,
        "train_window": ["2026-02-11T00:00:00Z", "2026-05-20T00:00:00Z"],
        "n_defined_bars": int(len(train)),
        "produced_from_code_commit": git_commit,
        "code_bundle_sha256": code_bundle_sha256,
        "serialization": "json.dumps(sort_keys=True,separators=(',',':'))",
    }
    artifact["threshold_payload_sha256"] = canonical_sha256(artifact)
    return artifact


def apply_regime_labels(features: pd.DataFrame, thresholds: dict[str, Any]) -> pd.DataFrame:
    frame = features.copy()
    theta = float(thresholds["theta_up"])
    low = float(thresholds["train_tercile_33"])
    high = float(thresholds["train_tercile_67"])
    trend = np.full(len(frame), "range", dtype=object)
    trend[(frame["slope"] >= theta) & (frame["close"] > frame["ema50"])] = "up"
    trend[(frame["slope"] <= -theta) & (frame["close"] < frame["ema50"])] = "down"
    vol = np.full(len(frame), "normal", dtype=object)
    vol[frame["rv30"] <= low] = "low"
    vol[frame["rv30"] > high] = "high"
    defined = (
        (frame.index >= WARMUP_BARS - 1)
        & frame["slope"].notna()
        & frame["rv30"].notna()
    )
    frame["regime_label"] = "warmup_undefined"
    frame.loc[defined, "regime_label"] = (
        pd.Series(trend, index=frame.index)[defined]
        + "_"
        + pd.Series(vol, index=frame.index)[defined]
    )
    return frame


def asof_regime(regimes: pd.DataFrame, decision_time_ms: int) -> str:
    close_times = regimes["close_time"].to_numpy(dtype="int64")
    index = int(np.searchsorted(close_times, decision_time_ms, side="right") - 1)
    if index < 0:
        return "warmup_undefined"
    return str(regimes.iloc[index]["regime_label"])


def write_thresholds(path: Path, thresholds: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(thresholds, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


from __future__ import annotations

import math
from typing import Iterable

import numpy as np
import pandas as pd

from .models import FeatureSnapshot, FeatureValue, canonical_sha256


FEATURE_REGISTRY_VERSION = "FeatureEngineContractV1"
FEATURE_VERSION = "1.0.0"
_HORIZONS = {"1h": (24, 72, 168), "4h": (6, 18, 42)}
_COMPUTED_HORIZONS = {"1h": (1, 12, 24, 48, 72, 96, 168, 240), "4h": (3, 6, 12, 18, 42, 60)}
_EXPECTED_STEP_MS = {"1h": 3_600_000, "4h": 14_400_000}


def _require_bars(bars: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    if timeframe not in _HORIZONS:
        raise ValueError(f"unsupported timeframe: {timeframe}")
    required = {"open_time", "close_time", "open", "high", "low", "close"}
    missing = sorted(required.difference(bars.columns))
    if missing:
        raise ValueError(f"missing kline columns: {missing}")
    frame = bars.copy()
    for column in ("open_time", "close_time"):
        frame[column] = pd.to_numeric(frame[column], errors="raise").astype("int64")
    for column in ("open", "high", "low", "close"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("float64")
    frame = frame.sort_values(["close_time", "open_time"]).reset_index(drop=True)
    if frame["close_time"].duplicated().any():
        raise ValueError("duplicate close_time")
    if len(frame) > 1 and not bool((frame["close_time"].diff().iloc[1:] > 0).all()):
        raise ValueError("close_time must be strictly increasing")
    if bool((frame[["open", "high", "low", "close"]] <= 0).any().any()):
        raise ValueError("OHLC must be positive")
    return frame


def _ols_slope(window: np.ndarray) -> float:
    x = np.arange(len(window), dtype="float64")
    centered = x - x.mean()
    denominator = float(np.dot(centered, centered))
    return float(np.dot(centered, window - window.mean()) / denominator) if denominator > 0 else float("nan")


def _signed_run_age(values: pd.Series) -> pd.Series:
    signs = np.sign(values.to_numpy(dtype="float64"))
    result = np.full(len(signs), np.nan, dtype="float64")
    age = 0
    previous = float("nan")
    for index, sign in enumerate(signs):
        if not math.isfinite(sign) or sign == 0:
            age = 0
            previous = sign
            continue
        age = age + 1 if sign == previous else 1
        result[index] = age
        previous = sign
    return pd.Series(result, index=values.index)


def _rsi_wilder(close: pd.Series, length: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    ratio = gain / loss.replace(0.0, np.nan)
    rsi = 100.0 - 100.0 / (1.0 + ratio)
    rsi = rsi.mask((loss == 0.0) & (gain > 0.0), 100.0)
    rsi = rsi.mask((loss == 0.0) & (gain == 0.0), 50.0)
    return rsi


def build_causal_features(bars: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Build closed-bar features using only the current and earlier rows.

    The caller owns the closed-bar watermark.  This function never forward-fills
    missing observations and marks continuity explicitly.
    """
    frame = _require_bars(bars, timeframe)
    close = frame["close"]
    log_return_1 = np.log(close / close.shift(1))
    frame["ret.log.1"] = log_return_1

    previous_close = close.shift(1)
    tr = pd.concat(
        [
            frame["high"] - frame["low"],
            (frame["high"] - previous_close).abs(),
            (frame["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    frame["vol.tr"] = tr
    frame["vol.atr.14"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    frame["vol.natr.14"] = frame["vol.atr.14"] / close

    up_move = frame["high"].diff()
    down_move = -frame["low"].diff()
    plus_dm = pd.Series(np.where((up_move > down_move) & (up_move > 0.0), up_move, 0.0), index=frame.index)
    minus_dm = pd.Series(np.where((down_move > up_move) & (down_move > 0.0), down_move, 0.0), index=frame.index)
    plus_dm_wilder = plus_dm.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    minus_dm_wilder = minus_dm.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    frame["indicator.plus_di.14"] = 100.0 * plus_dm_wilder / frame["vol.atr.14"].replace(0.0, np.nan)
    frame["indicator.minus_di.14"] = 100.0 * minus_dm_wilder / frame["vol.atr.14"].replace(0.0, np.nan)
    di_sum = frame["indicator.plus_di.14"] + frame["indicator.minus_di.14"]
    dx = 100.0 * (
        frame["indicator.plus_di.14"] - frame["indicator.minus_di.14"]
    ).abs() / di_sum.replace(0.0, np.nan)
    frame["indicator.adx.14"] = dx.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    frame["context.direction_score.dmi.14"] = (
        frame["indicator.plus_di.14"] - frame["indicator.minus_di.14"]
    ) / di_sum.replace(0.0, np.nan)

    for horizon in _COMPUTED_HORIZONS[timeframe]:
        ret = np.log(close / close.shift(horizon))
        denominator = log_return_1.pow(2).rolling(horizon, min_periods=horizon).sum().pow(0.5)
        frame[f"ret.log.{horizon}"] = ret
        frame[f"mom.norm.{horizon}"] = (ret / denominator.replace(0.0, np.nan)).clip(-3.0, 3.0)

    score_columns = [f"mom.norm.{h}" for h in _HORIZONS[timeframe]]
    frame["trend.score"] = frame[score_columns].mean(axis=1, skipna=False).clip(-3.0, 3.0)

    if timeframe == "1h":
        rv24 = log_return_1.pow(2).rolling(24, min_periods=24).sum().pow(0.5)
        rv168 = log_return_1.pow(2).rolling(168, min_periods=168).sum().pow(0.5)
        sigma24 = rv24 / math.sqrt(24)
        sigma168 = rv168 / math.sqrt(168)
        frame["vol.rv.24"] = rv24
        frame["vol.rv.168"] = rv168
        frame["vol.sigma.24"] = sigma24
        frame["vol.sigma.168"] = sigma168
        frame["vol.term_ratio.24_168"] = sigma24 / sigma168.replace(0.0, np.nan)
        frame["vol.percentile.24.60d"] = sigma24.rolling(1441, min_periods=1441).apply(
            lambda values: float(np.mean(values[:-1] <= values[-1])), raw=True
        )

        absolute_delta = close.diff().abs()
        for horizon in (24, 72):
            displacement = (close - close.shift(horizon)).abs()
            path = absolute_delta.rolling(horizon, min_periods=horizon).sum()
            frame[f"trend.efficiency.{horizon}"] = displacement / path.replace(0.0, np.nan)
        frame["trend.persistence.24"] = np.sign(log_return_1).rolling(24, min_periods=24).sum() / 24.0
        frame["trend.age.72"] = _signed_run_age(frame["ret.log.72"])
        frame["trend.ema.48"] = close.ewm(span=48, adjust=False, min_periods=48).mean()
        frame["trend.distance_ema_atr.48"] = (close - frame["trend.ema.48"]) / frame["vol.atr.14"].replace(0.0, np.nan)

        frame["mom.level"] = frame["mom.norm.72"]
        frame["mom.slope.6"] = frame["mom.norm.24"].rolling(6, min_periods=6).apply(_ols_slope, raw=True)
        frame["mom.accel.6"] = frame["mom.slope.6"] - frame["mom.slope.6"].shift(6)
        frame["mom.decay_ratio.24_72"] = frame["mom.norm.24"].abs() / (frame["mom.norm.72"].abs() + 1e-12)

        frame["indicator.rsi.14"] = _rsi_wilder(close, 14)
        frame["structure.resistance.168"] = frame["high"].shift(1).rolling(168, min_periods=168).max()
        frame["structure.support.168"] = frame["low"].shift(1).rolling(168, min_periods=168).min()
        frame["structure.room_up_atr.168"] = (
            frame["structure.resistance.168"] - close
        ) / frame["vol.atr.14"].replace(0.0, np.nan)
        frame["structure.room_down_atr.168"] = (
            close - frame["structure.support.168"]
        ) / frame["vol.atr.14"].replace(0.0, np.nan)

        if "quote_volume" in frame.columns:
            quote_volume = pd.to_numeric(frame["quote_volume"], errors="coerce").astype("float64")
            frame["volume.quote"] = quote_volume
            frame["volume.quote_24h"] = quote_volume.rolling(24, min_periods=24).sum()
            frame["volume.rvol.20"] = quote_volume / quote_volume.shift(1).rolling(20, min_periods=20).median().replace(0.0, np.nan)
            amihud = log_return_1.abs() / quote_volume.replace(0.0, np.nan)
            frame["liquidity.amihud.168"] = amihud.shift(1).rolling(168, min_periods=168).median()
        else:
            for column in ("volume.quote", "volume.quote_24h", "volume.rvol.20", "liquidity.amihud.168"):
                frame[column] = np.nan
    else:
        sigma24 = log_return_1.pow(2).rolling(24, min_periods=24).sum().pow(0.5) / math.sqrt(24)

    frame["shock.return_z"] = log_return_1.abs() / sigma24.shift(1).replace(0.0, np.nan)
    frame["shock.range_ratio"] = tr / tr.shift(1).rolling(168, min_periods=168).median()
    frame["shock.state"] = (frame["shock.return_z"] >= 4.0) | (frame["shock.range_ratio"] >= 4.0)

    # Canonical contract names are emitted alongside the original short names
    # so the retired Trend V0 replay remains bit-compatible with its consumers.
    canonical_values = {
        f"vol.atr.{timeframe}.14": frame["vol.atr.14"],
        f"vol.natr.{timeframe}.14": frame["vol.natr.14"],
        f"indicator.plus_di.{timeframe}.14": frame["indicator.plus_di.14"],
        f"indicator.minus_di.{timeframe}.14": frame["indicator.minus_di.14"],
        f"indicator.adx.{timeframe}.14": frame["indicator.adx.14"],
        f"context.direction_score.{timeframe}.dmi14": frame["context.direction_score.dmi.14"],
        f"shock.return_z.{timeframe}": frame["shock.return_z"],
        f"shock.range_ratio.{timeframe}": frame["shock.range_ratio"],
    }
    for horizon in _COMPUTED_HORIZONS[timeframe]:
        canonical_values[f"ret.log.{timeframe}.{horizon}"] = frame[f"ret.log.{horizon}"]
        canonical_values[f"mom.norm.{timeframe}.{horizon}"] = frame[f"mom.norm.{horizon}"]
    if timeframe == "1h":
        aliases = {
            "vol.rv.1h.24": "vol.rv.24",
            "vol.rv.1h.168": "vol.rv.168",
            "vol.sigma.1h.24": "vol.sigma.24",
            "vol.sigma.1h.168": "vol.sigma.168",
            "vol.term_ratio.1h.24_168": "vol.term_ratio.24_168",
            "vol.percentile.1h.24.60d": "vol.percentile.24.60d",
            "trend.efficiency.1h.24": "trend.efficiency.24",
            "trend.efficiency.1h.72": "trend.efficiency.72",
            "trend.persistence.1h.24": "trend.persistence.24",
            "trend.age.1h.72": "trend.age.72",
            "trend.ema.1h.48": "trend.ema.48",
            "trend.distance_ema_atr.1h.48": "trend.distance_ema_atr.48",
            "mom.level.1h": "mom.level",
            "mom.slope.1h.6": "mom.slope.6",
            "mom.accel.1h.6": "mom.accel.6",
            "mom.decay_ratio.1h.24_72": "mom.decay_ratio.24_72",
            "volume.quote.1h": "volume.quote",
            "volume.quote_24h.1h": "volume.quote_24h",
            "volume.rvol.1h.20": "volume.rvol.20",
            "structure.resistance.1h.168": "structure.resistance.168",
            "structure.support.1h.168": "structure.support.168",
            "structure.room_up_atr.1h.168": "structure.room_up_atr.168",
            "structure.room_down_atr.1h.168": "structure.room_down_atr.168",
            "liquidity.amihud.1h.168": "liquidity.amihud.168",
        }
        canonical_values.update({canonical: frame[short] for canonical, short in aliases.items()})

    frame = pd.concat([frame, pd.DataFrame(canonical_values, index=frame.index)], axis=1).copy()
    expected = _EXPECTED_STEP_MS[timeframe]
    frame["data.continuous"] = frame["open_time"].diff().fillna(expected).eq(expected)
    frame["core.valid"] = (
        frame["trend.score"].notna()
        & frame["vol.atr.14"].notna()
        & frame["data.continuous"].rolling(max(_HORIZONS[timeframe]), min_periods=max(_HORIZONS[timeframe])).min().eq(1)
    )
    return frame


def align_completed_4h(one_hour: pd.DataFrame, four_hour: pd.DataFrame) -> pd.DataFrame:
    """Attach the last 4h feature whose close_time is known at each 1h close."""
    left = one_hour.sort_values("close_time").copy()
    right = four_hour.sort_values("close_time").copy()
    right = right.rename(columns={c: f"4h.{c}" for c in right.columns if c != "close_time"})
    right = right.rename(columns={"close_time": "source_4h_close"})
    merged = pd.merge_asof(
        left,
        right,
        left_on="close_time",
        right_on="source_4h_close",
        direction="backward",
        allow_exact_matches=True,
    )
    invalid = merged["source_4h_close"].notna() & (merged["source_4h_close"] > merged["close_time"])
    if bool(invalid.any()):
        raise AssertionError("future 4h bar aligned to 1h decision")
    return merged


def build_feature_snapshot(
    symbol: str,
    timeframe: str,
    row: pd.Series,
    feature_ids: Iterable[str],
    *,
    computed_at: int,
) -> FeatureSnapshot:
    close_time = int(row["close_time"])
    values: dict[str, FeatureValue] = {}
    for feature_id in feature_ids:
        raw = row.get(feature_id)
        valid = raw is not None and not bool(pd.isna(raw))
        values[feature_id] = FeatureValue(
            feature_id=feature_id,
            feature_version=FEATURE_VERSION,
            symbol=symbol,
            owner_timeframe=timeframe,
            source_bar_close_time=close_time,
            knowledge_time=close_time,
            computed_at=int(computed_at),
            value=(float(raw) if valid and not isinstance(raw, (bool, np.bool_)) else bool(raw) if valid else None),
            unit="dimensionless" if feature_id.startswith(("mom.", "trend.score", "shock.")) else "price",
            warmup_complete=valid,
            stale=False,
            valid=valid,
            quality_code="OK" if valid else "UNAVAILABLE_WARMUP",
            provenance="closed_binance_um_kline",
        )
    payload = {
        "symbol": symbol,
        "decision_time": close_time,
        "registry": FEATURE_REGISTRY_VERSION,
        "features": {key: value.__dict__ for key, value in sorted(values.items())},
    }
    snapshot_id = f"fs_{canonical_sha256(payload)[:24]}"
    return FeatureSnapshot(
        schema_version="FeatureSnapshotV1",
        snapshot_id=snapshot_id,
        symbol=symbol,
        decision_time=close_time,
        as_of_event_time=close_time,
        watermark=close_time,
        feature_registry_version=FEATURE_REGISTRY_VERSION,
        valid=all(item.valid for item in values.values()),
        features=values,
    )

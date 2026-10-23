"""Causal 1h/4h regime and structure evidence for the CPC successor.

The builder accepts only already-closed 1h candles visible at decision time.
It has no IO. Four-hour candles are derived from complete UTC-aligned groups
of four 1h candles, so an unfinished 4h candle can never enter the result.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

from research_lab.alpha_program_v1.feature_engine import build_causal_features
from research_lab.alpha_program_v1.market_context_v0 import classify_market_context


STRUCTURE_VERSION = "CPCSuccessorCausalStructureV1.0.0"
HOUR_MS = 3_600_000
FOUR_HOUR_MS = 4 * HOUR_MS
MINIMUM_1H_BARS = 1_600
STOP_ATR_MULTIPLE = 1.25


class StructureError(ValueError):
    pass


def _finite(value: Any, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise StructureError(f"{name}_missing") from exc
    if not math.isfinite(number):
        raise StructureError(f"{name}_invalid")
    return number


def _validated_1h(rows: Sequence[Mapping[str, Any]], decision_time: int) -> pd.DataFrame:
    if len(rows) < MINIMUM_1H_BARS:
        raise StructureError("insufficient_1h_history")
    normalized: list[dict[str, Any]] = []
    for raw in rows:
        if not isinstance(raw, Mapping):
            raise StructureError("bar_not_object")
        open_time = int(raw.get("open_time"))
        close_time = int(raw.get("close_time"))
        if open_time % HOUR_MS or close_time != open_time + HOUR_MS - 1:
            raise StructureError("bar_boundary_invalid")
        if close_time > decision_time:
            raise StructureError("future_bar_leakage")
        row = {
            "open_time": open_time,
            "close_time": close_time,
            "open": _finite(raw.get("open"), "open"),
            "high": _finite(raw.get("high"), "high"),
            "low": _finite(raw.get("low"), "low"),
            "close": _finite(raw.get("close"), "close"),
            "quote_volume": _finite(raw.get("quote_volume"), "quote_volume"),
        }
        if min(row[name] for name in ("open", "high", "low", "close")) <= 0:
            raise StructureError("nonpositive_ohlc")
        if row["low"] > min(row["open"], row["close"]) or row["high"] < max(row["open"], row["close"]):
            raise StructureError("ohlc_geometry_invalid")
        if row["quote_volume"] < 0:
            raise StructureError("quote_volume_negative")
        normalized.append(row)
    frame = pd.DataFrame(normalized).sort_values("close_time").reset_index(drop=True)
    if frame["close_time"].duplicated().any():
        raise StructureError("duplicate_close_time")
    if not bool(frame["open_time"].diff().iloc[1:].eq(HOUR_MS).tail(MINIMUM_1H_BARS - 1).all()):
        raise StructureError("one_hour_history_not_contiguous")
    if int(frame.iloc[-1]["close_time"]) != decision_time:
        raise StructureError("decision_bar_missing")
    return frame


def _closed_4h(one_hour: pd.DataFrame) -> pd.DataFrame:
    # The canonical entry reader supplies exactly a contiguous 1,600-hour
    # window. Avoid hundreds of temporary pandas groups per symbol while
    # retaining exactly the same complete UTC buckets and four-term sums.
    starts = one_hour['open_time'].to_numpy(dtype='int64')
    if len(starts) and bool(np.all(np.diff(starts) == HOUR_MS)):
        offset = int((-starts[0] // HOUR_MS) % 4)
        count = (len(starts)-offset)//4
        if count < 360:
            raise StructureError('insufficient_closed_4h_history')
        chunk = one_hour.iloc[offset:offset+count*4]
        columns = {key: chunk[key].to_numpy().reshape(count, 4) for key in
                   ('open_time','close_time','open','high','low','close','quote_volume')}
        return pd.DataFrame(dict(open_time=columns['open_time'][:,0],
            close_time=columns['close_time'][:,-1], open=columns['open'][:,0],
            high=columns['high'].max(axis=1), low=columns['low'].min(axis=1),
            close=columns['close'][:,-1], quote_volume=columns['quote_volume'].sum(axis=1)))
    frame = one_hour.copy()
    frame["bucket"] = (frame["open_time"] // FOUR_HOUR_MS).astype("int64")
    rows: list[dict[str, Any]] = []
    for _, group in frame.groupby("bucket", sort=True):
        group = group.sort_values("open_time")
        if len(group) != 4:
            continue
        starts = group["open_time"].astype("int64").tolist()
        if starts[0] % FOUR_HOUR_MS or any(
            right - left != HOUR_MS for left, right in zip(starts, starts[1:])
        ):
            continue
        rows.append({
            "open_time": starts[0],
            "close_time": int(group.iloc[-1]["close_time"]),
            "open": float(group.iloc[0]["open"]),
            "high": float(group["high"].max()),
            "low": float(group["low"].min()),
            "close": float(group.iloc[-1]["close"]),
            "quote_volume": float(group["quote_volume"].sum()),
        })
    # 360 complete 4h bars are 60 days and comfortably exceed the feature
    # engine's longest 4h horizon (60 bars). A 1h decision boundary need not
    # coincide with the end of a 4h bucket, so 1,600 1h bars can legitimately
    # yield 399 rather than 400 complete 4h bars.
    if len(rows) < 360:
        raise StructureError("insufficient_closed_4h_history")
    return pd.DataFrame(rows)


def _ema_impulse_age(close: pd.Series, side_sign: int) -> int:
    ema = close.ewm(span=20, adjust=False, min_periods=20).mean()
    age = 0
    for index in range(len(close) - 1, 19, -1):
        price_aligned = side_sign * (float(close.iloc[index]) - float(ema.iloc[index])) > 0
        slope_aligned = side_sign * (float(ema.iloc[index]) - float(ema.iloc[index - 1])) > 0
        if not (price_aligned and slope_aligned):
            break
        age += 1
    return age


def _confirmed_barrier(frame: pd.DataFrame, side_sign: int, current: float) -> tuple[str, float | None, int | None]:
    # A pivot is usable only after two right-hand bars have closed.
    start = max(2, len(frame) - 720)
    end = len(frame) - 2
    barriers: list[tuple[float, int]] = []
    for index in range(start, end):
        if side_sign > 0:
            value = float(frame.iloc[index]["high"])
            if value > current and value >= float(frame.iloc[index - 2:index + 3]["high"].max()):
                barriers.append((value, int(frame.iloc[index]["close_time"])))
        else:
            value = float(frame.iloc[index]["low"])
            if value < current and value <= float(frame.iloc[index - 2:index + 3]["low"].min()):
                barriers.append((value, int(frame.iloc[index]["close_time"])))
    if not barriers:
        return "NO_OBSERVED_BARRIER", None, None
    value, close_time = min(barriers, key=lambda item: abs(item[0] - current))
    return "OBSERVED_CONFIRMED_PIVOT", value, close_time


def _slope(values: Sequence[float]) -> float:
    array = np.asarray(values, dtype="float64")
    x = np.arange(len(array), dtype="float64")
    x -= x.mean()
    denominator = float(np.dot(x, x))
    return float(np.dot(x, array - array.mean()) / denominator) if denominator else 0.0


def _divergence(one_features: pd.DataFrame) -> str:
    window = one_features.tail(12)
    price_slope = _slope(window["close"].tolist())
    rsi_slope = _slope(window["indicator.rsi.14"].tolist())
    if price_slope > 0 and rsi_slope < 0:
        return "BEARISH"
    if price_slope < 0 and rsi_slope > 0:
        return "BULLISH"
    return "NONE"


def _build_causal_structure(
    *, symbol: str, side: str, decision_time: int, closed_1h_bars: Sequence[Mapping[str, Any]],
    _prepared=None
) -> dict[str, Any]:
    """Build successor regime/structure evidence or an explicit unavailable row."""
    try:
        normalized_symbol = str(symbol).strip().upper()
        normalized_side = str(side).strip().lower()
        if not normalized_symbol.endswith("USDT"):
            raise StructureError("symbol_invalid")
        if normalized_side not in {"long", "short"}:
            raise StructureError("side_invalid")
        side_sign = 1 if normalized_side == "long" else -1
        if _prepared is None:
            one = _validated_1h(closed_1h_bars, int(decision_time))
            four = _closed_4h(one)
            one_features = build_causal_features(one, "1h")
            four_features = build_causal_features(four, "4h")
        else:
            one, one_features, four_features = _prepared
        current = one_features.iloc[-1]
        known_four = four_features[four_features["close_time"] <= decision_time]
        if known_four.empty:
            raise StructureError("closed_4h_unavailable")
        current_four = known_four.iloc[-1]
        context = classify_market_context(normalized_symbol, current)
        if not context.valid:
            raise StructureError("market_context_invalid:" + ",".join(context.quality_codes))

        adx = _finite(current["indicator.adx.1h.14"], "adx14")
        dmi = _finite(current["context.direction_score.1h.dmi14"], "dmi14")
        dmi_four = _finite(current_four["context.direction_score.4h.dmi14"], "dmi14_4h")
        direction = "UP" if dmi >= 0.20 else "DOWN" if dmi <= -0.20 else "NEUTRAL"
        trend_strength = float(np.clip((adx - 20.0) / 20.0, 0.0, 1.0))
        direction_strength = float(np.clip(abs(dmi) / 0.50, 0.0, 1.0))
        aligned_4h = 1.0 if side_sign * dmi_four >= 0.20 else 0.0
        regime_confidence = 0.40 * trend_strength + 0.35 * direction_strength + 0.25 * aligned_4h

        close = one["close"].astype("float64")
        impulse_age = _ema_impulse_age(close, side_sign)
        atr_pre = _finite(current["vol.atr.1h.14"], "atr14")
        risk_distance = STOP_ATR_MULTIPLE * atr_pre
        if risk_distance <= 0:
            raise StructureError("risk_distance_invalid")
        start_index = max(0, len(close) - impulse_age - 1)
        impulse_start = float(close.iloc[start_index])
        current_close = float(close.iloc[-1])
        extension_r = max(0.0, side_sign * (current_close - impulse_start) / risk_distance)

        barrier_state, barrier_price, barrier_close_time = _confirmed_barrier(one, side_sign, current_close)
        remaining_r = (
            side_sign * (barrier_price - current_close) / risk_distance
            if barrier_price is not None else None
        )

        acceleration = side_sign * _finite(current["mom.accel.1h.6"], "momentum_acceleration")
        decay_ratio = _finite(current["mom.decay_ratio.1h.24_72"], "momentum_decay_ratio")
        result = {
            "schema_version": "CPCSuccessorCausalStructureV1",
            "builder_version": STRUCTURE_VERSION,
            "symbol": normalized_symbol,
            "side": normalized_side,
            "decision_time": int(decision_time),
            "source_1h_close": int(current["close_time"]),
            "signal_reference": current_close,
            "source_4h_close": int(current_four["close_time"]),
            "closed_bar_only": True,
            "status": "EVIDENCE_READY" if remaining_r is not None else "EVIDENCE_PARTIAL",
            "quality_codes": ["OK"] if remaining_r is not None else ["NO_OBSERVED_BARRIER"],
            "regime": {
                "state": context.trendiness_state,
                "direction": direction,
                "confidence": regime_confidence,
                "adx14_1h": adx,
                "dmi14_1h": dmi,
                "dmi14_4h": dmi_four,
                "confidence_components": {
                    "trend_strength": trend_strength,
                    "direction_strength": direction_strength,
                    "side_aligned_4h": aligned_4h,
                },
            },
            "movement": {
                "impulse_age_bars": impulse_age,
                "impulse_start_price": impulse_start,
                "pre_entry_extension_r": extension_r,
                "risk_distance": risk_distance,
                "risk_atr_multiple": STOP_ATR_MULTIPLE,
                "barrier_state": barrier_state,
                "barrier_price": barrier_price,
                "barrier_close_time": barrier_close_time,
                "remaining_target_space_r": remaining_r,
            },
            "momentum": {
                "directional_acceleration": acceleration,
                "decay_ratio": decay_ratio,
                "divergence": _divergence(one_features),
            },
            "liquidity_context": {
                "quote_volume_24h": float(one["quote_volume"].iloc[-24:].sum()),
                "source": "sum_last_24_closed_1h_quote_volume",
            },
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
        }
        return result
    except (StructureError, ValueError, TypeError, KeyError, IndexError) as exc:
        return {
            "schema_version": "CPCSuccessorCausalStructureV1",
            "builder_version": STRUCTURE_VERSION,
            "symbol": str(symbol).strip().upper(),
            "side": str(side).strip().lower(),
            "decision_time": decision_time,
            "status": "UNAVAILABLE",
            "quality_codes": [str(exc)],
            "closed_bar_only": False,
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
        }


def build_causal_structure(*, symbol, side, decision_time, closed_1h_bars):
    return _build_causal_structure(symbol=symbol, side=side, decision_time=decision_time,
                                   closed_1h_bars=closed_1h_bars)


def build_causal_structures(*, symbol, decision_time, closed_1h_bars):
    """Same directional evidence; local side-independent features built once."""
    try:
        one = _validated_1h(closed_1h_bars, int(decision_time))
        prepared = (one, build_causal_features(one, '1h'),
                    build_causal_features(_closed_4h(one), '4h'))
    except (StructureError, ValueError, TypeError, KeyError, IndexError):
        prepared = None
    return {side: _build_causal_structure(symbol=symbol, side=side,
                                         decision_time=decision_time,
                                         closed_1h_bars=closed_1h_bars, _prepared=prepared)
            for side in ('long', 'short')}

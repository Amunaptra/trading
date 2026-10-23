"""Closed-5m retracement and recovery evidence for successor setups."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


TIMING_VERSION = "CPCSuccessorTimingEvidenceV1.0.0"
FIVE_MINUTES_MS = 300_000
MAX_TIMING_BARS = 12


class TimingError(ValueError):
    pass


def _number(value: Any, name: str, *, positive: bool = False) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TimingError(f"{name}_missing") from exc
    if not math.isfinite(result) or (positive and result <= 0):
        raise TimingError(f"{name}_invalid")
    return result


def _closed_bars(
    rows: Sequence[Mapping[str, Any]], *, decision_time: int, as_of_ms: int
) -> list[dict[str, float | int]]:
    visible: list[dict[str, float | int]] = []
    for raw in rows:
        if not isinstance(raw, Mapping):
            raise TimingError("five_minute_bar_not_object")
        open_time = int(raw.get("open_time"))
        close_time = int(raw.get("close_time"))
        if open_time % FIVE_MINUTES_MS or close_time != open_time + FIVE_MINUTES_MS - 1:
            raise TimingError("five_minute_boundary_invalid")
        if close_time <= decision_time:
            continue
        if close_time > as_of_ms:
            continue
        row = {
            "open_time": open_time,
            "close_time": close_time,
            "open": _number(raw.get("open"), "open", positive=True),
            "high": _number(raw.get("high"), "high", positive=True),
            "low": _number(raw.get("low"), "low", positive=True),
            "close": _number(raw.get("close"), "close", positive=True),
        }
        if row["low"] > min(row["open"], row["close"]) or row["high"] < max(row["open"], row["close"]):
            raise TimingError("five_minute_ohlc_invalid")
        visible.append(row)
    visible.sort(key=lambda row: int(row["close_time"]))
    if len({row["close_time"] for row in visible}) != len(visible):
        raise TimingError("duplicate_five_minute_close")
    visible = visible[:MAX_TIMING_BARS]
    if visible:
        expected_first_open = decision_time + 1
        if int(visible[0]["open_time"]) != expected_first_open:
            raise TimingError("first_post_decision_5m_missing")
        if any(
            int(right["open_time"]) - int(left["open_time"]) != FIVE_MINUTES_MS
            for left, right in zip(visible, visible[1:])
        ):
            raise TimingError("five_minute_history_not_contiguous")
    return visible


def build_timing_evidence(
    *,
    symbol: str,
    side: str,
    decision_time: int,
    as_of_ms: int,
    signal_reference: Any,
    risk_distance: Any,
    closed_5m_bars: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Measure post-decision retracement/recovery without future 5m bars."""
    try:
        normalized_symbol = str(symbol).strip().upper()
        normalized_side = str(side).strip().lower()
        if not normalized_symbol.endswith("USDT"):
            raise TimingError("symbol_invalid")
        if normalized_side not in {"long", "short"}:
            raise TimingError("side_invalid")
        if int(as_of_ms) < int(decision_time):
            raise TimingError("asof_before_decision")
        reference = _number(signal_reference, "signal_reference", positive=True)
        risk = _number(risk_distance, "risk_distance", positive=True)
        sign = 1 if normalized_side == "long" else -1
        bars = _closed_bars(
            closed_5m_bars, decision_time=int(decision_time), as_of_ms=int(as_of_ms)
        )

        if not bars:
            if int(as_of_ms) >= int(decision_time) + FIVE_MINUTES_MS:
                raise TimingError('first_post_decision_5m_missing')
            return {
                "schema_version": "CPCSuccessorTimingEvidenceV1",
                "timing_version": TIMING_VERSION,
                "symbol": normalized_symbol,
                "side": normalized_side,
                "decision_time": int(decision_time),
                "as_of_ms": int(as_of_ms),
                "status": "FRESH_NO_CLOSED_5M",
                "closed_5m_count": 0,
                "retracement_depth_r": 0.0,
                "recovery_quality": 1.0,
                "recovery_proven": False,
                "latest_close": None,
                "runtime_authority": "NONE",
                "execution_authority": "NONE",
            }

        directional_lows = [sign * (float(row["low"]) if sign > 0 else float(row["high"])) for row in bars]
        directional_reference = sign * reference
        adverse_directional = min(directional_lows)
        retracement_depth = max(0.0, directional_reference - adverse_directional) / risk
        latest_close = float(bars[-1]["close"])
        latest_directional = sign * latest_close
        recovery_denominator = max(directional_reference - adverse_directional, 0.0)
        if recovery_denominator <= 0:
            recovery_quality = 1.0 if latest_directional >= directional_reference else 0.0
        else:
            recovery_quality = (latest_directional - adverse_directional) / recovery_denominator
            recovery_quality = min(1.0, max(0.0, recovery_quality))
        return {
            "schema_version": "CPCSuccessorTimingEvidenceV1",
            "timing_version": TIMING_VERSION,
            "symbol": normalized_symbol,
            "side": normalized_side,
            "decision_time": int(decision_time),
            "as_of_ms": int(as_of_ms),
            "status": "CLOSED_5M_EVIDENCE",
            "closed_5m_count": len(bars),
            "first_5m_close": int(bars[0]["close_time"]),
            "last_5m_close": int(bars[-1]["close_time"]),
            "signal_reference": reference,
            "risk_distance": risk,
            "adverse_extreme": sign * adverse_directional,
            "retracement_depth_r": retracement_depth,
            "recovery_quality": recovery_quality,
            "recovery_proven": latest_directional >= directional_reference,
            "latest_close": latest_close,
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
        }
    except (TimingError, ValueError, TypeError, KeyError) as exc:
        return {
            "schema_version": "CPCSuccessorTimingEvidenceV1",
            "timing_version": TIMING_VERSION,
            "symbol": str(symbol).strip().upper(),
            "side": str(side).strip().lower(),
            "decision_time": decision_time,
            "as_of_ms": as_of_ms,
            "status": "UNAVAILABLE",
            "quality_codes": [str(exc)],
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
        }

"""Causal CPC Portfolio V2 correlation evidence materializer.

The caller owns storage reads.  This pure module validates completed 1h bars
at the snapshot cutoffs and emits only the bounded candidate-pair matrix.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from typing import Any

from .cpc_feature_snapshot import HOUR, _bars


VERSION = "CPCPortfolioCorrelationEvidenceV1"


def _pair_key(left: str, right: str) -> str:
    return "|".join(sorted((left, right)))


def _pearson(left: Sequence[float], right: Sequence[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        return None
    left_mean = sum(left) / len(left)
    right_mean = sum(right) / len(right)
    covariance = sum((a - left_mean) * (b - right_mean)
                     for a, b in zip(left, right))
    left_scale = sum((value - left_mean) ** 2 for value in left)
    right_scale = sum((value - right_mean) ** 2 for value in right)
    denominator = math.sqrt(left_scale * right_scale)
    if denominator <= 0:
        return None
    value = covariance / denominator
    return max(-1.0, min(1.0, value)) if math.isfinite(value) else None


def build_correlation_evidence(
    bars_by_symbol: Mapping[str, Sequence[Mapping[str, Any]]], *,
    candidate_symbols: Sequence[str], snapshot_id: str, decision_time: int,
    as_of_ms: int, lookback_hours: int = 720,
) -> dict[str, Any]:
    """Build complete pair evidence for the supplied candidate pool.

    Exactly ``lookback_hours + 1`` contiguous closes ending at decision_time
    are needed for each symbol.  Future-event and after-as-of observations are
    ignored by the same bar validator used by the feature snapshot.
    """
    symbols = sorted(set(candidate_symbols))
    if (not isinstance(snapshot_id, str) or not snapshot_id
            or type(decision_time) is not int or decision_time < 0
            or type(as_of_ms) is not int or as_of_ms < decision_time
            or type(lookback_hours) is not int or lookback_hours < 2
            or any(not isinstance(symbol, str) or not symbol
                   or symbol != symbol.strip().upper() for symbol in candidate_symbols)
            or len(symbols) != len(candidate_symbols)):
        raise ValueError("invalid_correlation_request")
    returns: dict[str, list[float]] = {}
    unavailable: dict[str, str] = {}
    required = lookback_hours + 1
    for symbol in symbols:
        candles, conflicts = _bars(
            bars_by_symbol.get(symbol, ()), symbol, decision_time, as_of_ms)
        tail = candles[-required:]
        relevant_conflicts = [event for event in conflicts
                              if tail and event >= tail[0]["close_time"]]
        if (len(tail) != required or relevant_conflicts
                or tail[-1]["close_time"] != decision_time
                or any(tail[index]["close_time"] - tail[index - 1]["close_time"] != HOUR
                       for index in range(1, len(tail)))):
            unavailable[symbol] = "insufficient_contiguous_completed_bars"
            continue
        values = [math.log(tail[index]["close"] / tail[index - 1]["close"])
                  for index in range(1, len(tail))]
        if len(values) != lookback_hours or any(not math.isfinite(value) for value in values):
            unavailable[symbol] = "invalid_return_series"
            continue
        returns[symbol] = values
    pairs: dict[str, float] = {}
    unavailable_pairs: dict[str, str] = {}
    for index, left in enumerate(symbols):
        for right in symbols[index + 1:]:
            key = _pair_key(left, right)
            if left not in returns or right not in returns:
                unavailable_pairs[key] = "symbol_evidence_unavailable"
                continue
            value = _pearson(returns[left], returns[right])
            if value is None:
                unavailable_pairs[key] = "undefined_correlation"
            else:
                pairs[key] = value
    body = {
        "schema_version": VERSION,
        "snapshot_id": snapshot_id,
        "decision_time": decision_time,
        "as_of_ms": as_of_ms,
        "lookback_hours": lookback_hours,
        "symbols": symbols,
        "pairs": pairs,
        "unavailable_symbols": unavailable,
        "unavailable_pairs": unavailable_pairs,
    }
    body["evidence_id"] = hashlib.sha256(json.dumps(
        body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    return body

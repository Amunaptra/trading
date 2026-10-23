"""Pure CPC entry-quality forward telemetry projector.

This module is intentionally detached from candidate eligibility, allocation,
execution and exchange code.  It consumes an already-bounded evidence bundle
and returns observations with ``runtime_authority=NONE``.  Decision-time
features reject evidence that was not visible at the candidate ``as_of_ms``;
the first closed 5m bar is explicitly labelled post-decision confirmation.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from statistics import mean, median
from typing import Any

SCHEMA_VERSION = "CPCEntryQualityForwardTelemetryV1"
INPUT_SCHEMA_VERSION = "CPCEntryQualityTelemetryInputV1"
RUNTIME_AUTHORITY = "NONE"
MAX_CANDIDATES = 64
MAX_FEATURE_ROWS = 1024
MAX_BARS = 64
MAX_RAW_BAR_ROWS = MAX_BARS * 8
MAX_ACTIVE_POSITIONS = 32
MAX_CLOSED_TRADES = 512
HOUR_MS = 3_600_000
FIVE_MINUTES_MS = 300_000


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def content_hash(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _number(value: Any) -> float | None:
    if type(value) not in (str, int, float):
        return None
    try:
        exact = Decimal(str(value))
        number = float(exact)
    except (InvalidOperation, OverflowError, ValueError):
        return None
    if not math.isfinite(number) or (exact != 0 and number == 0):
        return None
    return number


def _time(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _metric(value: Any, quality: str, *, source_ref: str,
            details: Mapping[str, Any] | None = None) -> dict[str, Any]:
    result = {"value": value, "quality": quality, "source_ref": source_ref}
    if details:
        result["details"] = dict(details)
    return result


def _quality_metric(value: float | None, *, source_ref: str,
                    insufficient: bool = False, details: Mapping[str, Any] | None = None
                    ) -> dict[str, Any]:
    if value is not None:
        return _metric(value, "OK", source_ref=source_ref, details=details)
    return _metric(None, "INSUFFICIENT_HISTORY" if insufficient else "MISSING",
                   source_ref=source_ref, details=details)


def _closed_bars(raw_rows: Any, *, symbol: str, timeframe_ms: int,
                 event_cutoff_ms: int, knowledge_cutoff_ms: int) -> tuple[list[dict[str, Any]], int]:
    if not isinstance(raw_rows, Sequence) or isinstance(raw_rows, (str, bytes)) \
            or len(raw_rows) > MAX_RAW_BAR_ROWS:
        return [], 0
    chosen: dict[int, dict[str, Any]] = {}
    rejected = 0
    for raw in raw_rows:
        if not isinstance(raw, Mapping):
            rejected += 1
            continue
        opened = _time(raw.get("open_time"))
        closed = _time(raw.get("close_time"))
        received = _time(raw.get("received_at_ms"))
        values = {name: _number(raw.get(name)) for name in ("open", "high", "low", "close")}
        valid = (
            raw.get("symbol") == symbol and raw.get("closed") is True
            and opened is not None and closed == opened + timeframe_ms - 1
            and received is not None and received >= closed
            and closed <= event_cutoff_ms and received <= knowledge_cutoff_ms
            and all(value is not None and value > 0 for value in values.values())
            and values["low"] <= min(values["open"], values["close"])
            and values["high"] >= max(values["open"], values["close"])
        )
        if not valid:
            rejected += 1
            continue
        row = dict(values, open_time=opened, close_time=closed, received_at_ms=received)
        previous = chosen.get(opened)
        if previous is None or received < previous["received_at_ms"]:
            # Earliest observation visible at the cutoff prevents a later
            # settlement revision from silently replacing first knowledge.
            chosen[opened] = row
    # SharedPublicStore.recent() is bounded by unique event keys but deliberately
    # returns every conflicting/revised source row for those keys.  Bound the
    # normalized event series, not the raw revision count; otherwise 64 hourly
    # events with harmless revisions can be misclassified as zero history.
    ordered = [chosen[key] for key in sorted(chosen)]
    return ordered[-MAX_BARS:], rejected


def _ema(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    value = mean(values[:period])
    alpha = 2.0 / (period + 1.0)
    for item in values[period:]:
        value = alpha * item + (1.0 - alpha) * value
    return value


def _atr(bars: list[dict[str, Any]], period: int = 14) -> float | None:
    if len(bars) < period + 1:
        return None
    true_ranges = [
        max(
            bars[index]["high"] - bars[index]["low"],
            abs(bars[index]["high"] - bars[index - 1]["close"]),
            abs(bars[index]["low"] - bars[index - 1]["close"]),
        )
        for index in range(1, len(bars))
    ]
    return mean(true_ranges[-period:])


def _rsi(closes: list[float], period: int = 14) -> float | None:
    if len(closes) < period + 1:
        return None
    changes = [right - left for left, right in zip(closes, closes[1:])][-period:]
    gains = mean([max(change, 0.0) for change in changes])
    losses = mean([max(-change, 0.0) for change in changes])
    if losses == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + gains / losses)


def _log_return(closes: list[float], horizon: int) -> float | None:
    return math.log(closes[-1] / closes[-1 - horizon]) if len(closes) > horizon else None


def _trend_age(closes: list[float], side: str) -> int | None:
    if len(closes) < 2:
        return None
    age = 0
    direction = 1 if side == "long" else -1
    for left, right in reversed(list(zip(closes, closes[1:]))):
        if direction * (right - left) <= 0:
            break
        age += 1
    return age


def _decision_metrics(bars: list[dict[str, Any]], *, side: str,
                      source_ref: str, rejected: int) -> dict[str, Any]:
    closes = [row["close"] for row in bars]
    details = {"visible_closed_bars": len(bars), "rejected_rows": rejected}
    ema20, atr14, rsi14 = _ema(closes, 20), _atr(bars), _rsi(closes)
    extension = ((closes[-1] - ema20) / atr14 if closes and ema20 is not None
                 and atr14 not in (None, 0) else None)
    if side == "short" and extension is not None:
        extension = -extension
    last = bars[-1] if bars else None
    close_location = None
    rejection = None
    if last is not None and last["high"] > last["low"]:
        raw_location = (last["close"] - last["low"]) / (last["high"] - last["low"])
        close_location = raw_location if side == "long" else 1.0 - raw_location
        rejection = 1.0 - close_location
    current_return = _log_return(closes, 1)
    prior_returns = [math.log(closes[index] / closes[index - 1])
                     for index in range(max(1, len(closes) - 4), len(closes) - 1)]
    acceleration = (current_return - mean(prior_returns)
                    if current_return is not None and len(prior_returns) == 3 else None)
    if side == "short" and acceleration is not None:
        acceleration = -acceleration
    return {
        "rsi14": _quality_metric(rsi14, source_ref=source_ref,
                                 insufficient=len(bars) < 15, details=details),
        "ema20": _quality_metric(ema20, source_ref=source_ref,
                                 insufficient=len(bars) < 20, details=details),
        "atr14": _quality_metric(atr14, source_ref=source_ref,
                                 insufficient=len(bars) < 15, details=details),
        "directional_ema20_atr_extension": _quality_metric(
            extension, source_ref=source_ref, insufficient=len(bars) < 20, details=details),
        "return_4": _quality_metric(_log_return(closes, 4), source_ref=source_ref,
                                    insufficient=len(bars) < 5, details=details),
        "return_12": _quality_metric(_log_return(closes, 12), source_ref=source_ref,
                                     insufficient=len(bars) < 13, details=details),
        "trend_age_directional_closes": _quality_metric(
            _trend_age(closes, side), source_ref=source_ref,
            insufficient=len(bars) < 2, details=details),
        "decision_candle_directional_close_location": _quality_metric(
            close_location, source_ref=source_ref, insufficient=not bars, details=details),
        "decision_candle_directional_rejection": _quality_metric(
            rejection, source_ref=source_ref, insufficient=not bars, details=details),
        "directional_momentum_acceleration_1h_vs_prior3": _quality_metric(
            acceleration, source_ref=source_ref, insufficient=len(bars) < 5, details=details),
    }


def _first_closed_5m(raw: Any, *, symbol: str, decision_time: int,
                     telemetry_as_of_ms: int, side: str, source_ref: str) -> dict[str, Any]:
    expected_open = decision_time + 1
    expected_close = expected_open + FIVE_MINUTES_MS - 1
    if raw is None:
        quality = "PENDING" if telemetry_as_of_ms <= expected_close else "MISSING"
        return _metric(None, quality, source_ref=source_ref,
                       details={"expected_open_time": expected_open,
                                "expected_close_time": expected_close,
                                "causal_phase": "POST_DECISION_CONFIRMATION"})
    bars, rejected = _closed_bars(
        [raw], symbol=symbol, timeframe_ms=FIVE_MINUTES_MS,
        event_cutoff_ms=expected_close, knowledge_cutoff_ms=telemetry_as_of_ms,
    )
    if not bars or bars[0]["open_time"] != expected_open:
        return _metric(None, "INVALID", source_ref=source_ref,
                       details={"rejected_rows": rejected,
                                "causal_phase": "POST_DECISION_CONFIRMATION"})
    bar = bars[0]
    direction = 1.0 if side == "long" else -1.0
    payload = {
        "open_time": bar["open_time"], "close_time": bar["close_time"],
        "directional_return": direction * math.log(bar["close"] / bar["open"]),
        "closed_in_candidate_direction": direction * (bar["close"] - bar["open"]) > 0,
    }
    return _metric(payload, "OK", source_ref=source_ref,
                   details={"causal_phase": "POST_DECISION_CONFIRMATION"})


def _universe_breadth(rows: Any, *, source_ref: str) -> dict[str, Any]:
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)) \
            or len(rows) > MAX_FEATURE_ROWS:
        return _metric(None, "MISSING", source_ref=source_ref)
    values = [_number(row.get("return_12")) for row in rows if isinstance(row, Mapping)]
    defined = [value for value in values if value is not None]
    if not defined:
        return _metric(None, "MISSING", source_ref=source_ref,
                       details={"defined": 0, "total": len(rows)})
    quality = "OK" if len(defined) == len(rows) else "PARTIAL_COVERAGE"
    return _metric({
        "positive_fraction": sum(value > 0 for value in defined) / len(defined),
        "median_return_12": median(defined),
        "defined_count": len(defined), "total_count": len(rows),
    }, quality, source_ref=source_ref)


def _beta(symbol_bars: list[dict[str, Any]], btc_bars: list[dict[str, Any]], *,
          source_ref: str) -> dict[str, Any]:
    symbol_close = {row["close_time"]: row["close"] for row in symbol_bars}
    btc_close = {row["close_time"]: row["close"] for row in btc_bars}
    events = sorted(set(symbol_close) & set(btc_close))
    pairs = []
    for left, right in zip(events, events[1:]):
        if right - left != HOUR_MS:
            continue
        pairs.append((math.log(symbol_close[right] / symbol_close[left]),
                      math.log(btc_close[right] / btc_close[left])))
    if len(pairs) < 12:
        return _metric(None, "INSUFFICIENT_HISTORY", source_ref=source_ref,
                       details={"aligned_returns": len(pairs)})
    xs, ys = [row[1] for row in pairs], [row[0] for row in pairs]
    xmean, ymean = mean(xs), mean(ys)
    variance = sum((value - xmean) ** 2 for value in xs)
    if variance == 0:
        return _metric(None, "NO_VARIATION", source_ref=source_ref,
                       details={"aligned_returns": len(pairs)})
    beta = sum((x - xmean) * (y - ymean) for x, y in zip(xs, ys)) / variance
    return _metric(beta, "OK", source_ref=source_ref,
                   details={"aligned_returns": len(pairs)})


def _same_side_risk(positions: Any, *, side: str, beta_metric: Mapping[str, Any],
                    source_ref: str) -> dict[str, Any]:
    if not isinstance(positions, Sequence) or isinstance(positions, (str, bytes)) \
            or len(positions) > MAX_ACTIVE_POSITIONS:
        return _metric(None, "MISSING", source_ref=source_ref)
    risks = []
    for row in positions:
        if not isinstance(row, Mapping) or row.get("side") != side:
            continue
        risk = _number(row.get("risk_usdt"))
        if risk is None or risk < 0:
            return _metric(None, "INVALID", source_ref=source_ref)
        risks.append(risk)
    beta = _number(beta_metric.get("value"))
    return _metric({
        "same_side_open_count": len(risks),
        "same_side_open_risk_usdt": sum(risks),
        "candidate_btc_beta": beta,
        "same_side_market_beta_risk_proxy": (sum(risks) * abs(beta)
                                               if beta is not None else None),
    }, "OK" if beta is not None else "PARTIAL_COVERAGE", source_ref=source_ref)


def _stop_streak(rows: Any, *, side: str, decision_time: int,
                 source_ref: str) -> dict[str, Any]:
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)) \
            or len(rows) > MAX_CLOSED_TRADES:
        return _metric(None, "MISSING", source_ref=source_ref)
    eligible = []
    for row in rows:
        if not isinstance(row, Mapping) or row.get("side") != side:
            continue
        closed_at = _time(row.get("closed_at_ms"))
        if closed_at is None or closed_at > decision_time:
            continue
        eligible.append((closed_at, row))
    streak = 0
    for _, row in sorted(eligible, key=lambda item: item[0], reverse=True):
        if row.get("outcome") != "stop":
            break
        streak += 1
    return _metric(streak, "OK", source_ref=source_ref,
                   details={"visible_same_side_closes": len(eligible)})


def project_candidate(entry: Mapping[str, Any], *, source_snapshot: Mapping[str, Any],
                      telemetry_as_of_ms: int, source_bundle_sha256: str) -> dict[str, Any]:
    candidate = entry.get("candidate") if isinstance(entry, Mapping) else None
    artifact = entry.get("artifact") if isinstance(entry, Mapping) else None
    if not isinstance(candidate, Mapping) or not isinstance(artifact, Mapping):
        raise ValueError("candidate_or_artifact_missing")
    candidate_id, symbol, side = (candidate.get("candidate_id"), candidate.get("symbol"),
                                  candidate.get("side"))
    decision_time, as_of_ms = _time(candidate.get("decision_time")), _time(candidate.get("as_of_ms"))
    if (not isinstance(candidate_id, str) or not candidate_id or not isinstance(symbol, str)
            or symbol != symbol.strip().upper() or side not in {"long", "short"}
            or decision_time is None or as_of_ms is None or as_of_ms < decision_time
            or telemetry_as_of_ms < as_of_ms):
        raise ValueError("candidate_identity_or_cutoff_invalid")
    if candidate.get("snapshot_id") != source_snapshot.get("snapshot_id"):
        raise ValueError("candidate_snapshot_mismatch")

    refs = entry.get("source_refs") if isinstance(entry.get("source_refs"), Mapping) else {}
    decision_ref = str(refs.get("decision_bars_1h") or "missing:decision_bars_1h")
    btc_ref = str(refs.get("btc_bars_1h") or "missing:btc_bars_1h")
    bars, rejected = _closed_bars(
        entry.get("decision_bars_1h"), symbol=symbol, timeframe_ms=HOUR_MS,
        event_cutoff_ms=decision_time, knowledge_cutoff_ms=as_of_ms,
    )
    btc_bars, btc_rejected = _closed_bars(
        entry.get("btc_bars_1h"), symbol="BTCUSDT", timeframe_ms=HOUR_MS,
        event_cutoff_ms=decision_time, knowledge_cutoff_ms=as_of_ms,
    )
    metrics = _decision_metrics(bars, side=side, source_ref=decision_ref, rejected=rejected)
    btc_return = _log_return([row["close"] for row in btc_bars], 12)
    metrics["btc_return_12"] = _quality_metric(
        btc_return, source_ref=btc_ref, insufficient=len(btc_bars) < 13,
        details={"visible_closed_bars": len(btc_bars), "rejected_rows": btc_rejected})
    metrics["universe_breadth_12h"] = _universe_breadth(
        source_snapshot.get("rows"), source_ref=str(source_snapshot.get("snapshot_id")))
    gate = artifact.get("entry_quality_gate")
    if isinstance(gate, Mapping):
        route_value = {"route": gate.get("route"),
                       "signal_extension_r": _number(gate.get("signal_extension_r"))}
        route_quality = "OK" if isinstance(route_value["route"], str) \
            and route_value["signal_extension_r"] is not None else "PARTIAL_COVERAGE"
    else:
        route_value, route_quality = None, "MISSING"
    metrics["entry_route"] = _metric(
        route_value, route_quality,
        source_ref=str(refs.get("artifact") or content_hash(artifact)))
    metrics["first_closed_5m"] = _first_closed_5m(
        entry.get("first_closed_5m"), symbol=symbol, decision_time=decision_time,
        telemetry_as_of_ms=telemetry_as_of_ms, side=side,
        source_ref=str(refs.get("first_closed_5m") or "missing:first_closed_5m"))
    beta = _beta(bars, btc_bars, source_ref=f"{decision_ref}+{btc_ref}")
    metrics["candidate_btc_beta"] = beta
    metrics["same_side_open_risk_beta_proxy"] = _same_side_risk(
        entry.get("active_positions"), side=side, beta_metric=beta,
        source_ref=str(refs.get("active_positions") or "missing:active_positions"))
    metrics["consecutive_same_side_closed_stops"] = _stop_streak(
        entry.get("closed_trades"), side=side, decision_time=decision_time,
        source_ref=str(refs.get("closed_trades") or "missing:closed_trades"))

    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "research_only": True,
        "telemetry_only": True,
        "runtime_authority": RUNTIME_AUTHORITY,
        "execution_authority": "NONE",
        "eligible_for_execution": False,
        "may_change_candidate_eligibility": False,
        "may_change_allocation": False,
        "may_supply_execution_input": False,
        "candidate_id": candidate_id,
        "snapshot_id": candidate.get("snapshot_id"),
        "symbol": symbol,
        "side": side,
        "decision_time": decision_time,
        "candidate_as_of_ms": as_of_ms,
        "telemetry_as_of_ms": telemetry_as_of_ms,
        "source_bundle_sha256": source_bundle_sha256,
        "source_snapshot_sha256": content_hash(source_snapshot),
        "artifact_sha256": content_hash(artifact),
        "metrics": metrics,
        "quality_semantics": {
            "OK": "available under the stated causal cutoff",
            "PENDING": "post-decision evidence cannot exist yet",
            "MISSING": "expected source evidence is absent",
            "INSUFFICIENT_HISTORY": "source exists but required history is short",
            "PARTIAL_COVERAGE": "descriptive value is incomplete and cannot authorize a gate",
            "NO_VARIATION": "calculation denominator has no variation",
            "INVALID": "source shape or causal identity is invalid",
        },
    }
    payload["observation_id"] = content_hash(payload)
    return payload


def project_bundle(bundle: Mapping[str, Any], *, source_bundle_sha256: str) -> list[dict[str, Any]]:
    if not isinstance(bundle, Mapping) or bundle.get("schema_version") != INPUT_SCHEMA_VERSION:
        raise ValueError("unsupported_input_bundle")
    telemetry_as_of_ms = _time(bundle.get("telemetry_as_of_ms"))
    snapshot, candidates = bundle.get("source_snapshot"), bundle.get("candidates")
    if (telemetry_as_of_ms is None or not isinstance(snapshot, Mapping)
            or snapshot.get("version") != "CPCFeatureSnapshotV1"
            or not isinstance(snapshot.get("rows"), list)
            or len(snapshot["rows"]) > MAX_FEATURE_ROWS
            or not isinstance(candidates, list) or len(candidates) > MAX_CANDIDATES):
        raise ValueError("input_bundle_out_of_bounds")
    observations = [
        project_candidate(entry, source_snapshot=(
                              entry.get("source_snapshot")
                              if isinstance(entry, Mapping)
                              and isinstance(entry.get("source_snapshot"), Mapping)
                              else snapshot),
                          telemetry_as_of_ms=telemetry_as_of_ms,
                          source_bundle_sha256=source_bundle_sha256)
        for entry in candidates
    ]
    identities = [row["candidate_id"] for row in observations]
    if len(set(identities)) != len(identities):
        raise ValueError("duplicate_candidate")
    return sorted(observations, key=lambda row: (row["decision_time"], row["candidate_id"]))

"""Measurement-only post-event telemetry after a completed liquidation bin.

This module produces numeric measurements -- post-event liquidation-flow
telemetry, completed-price reclaim fields at 5m/15m/1h/4h, momentum-lifecycle
telemetry, extension/ATR, room-to-structure, and a regime reference -- for
each recently completed 15-minute liquidation bin.  All indicator/regime
values are read from ``FeatureEngineContractV1``
(``feature_engine.build_causal_features``) and ``MarketContextV0``
(``market_context_v0.classify_market_context``); this module implements no
second indicator or regime engine.  The 5m/15m fields are raw, source-
referenced OHLC pass-through (not a second indicator engine).

Because the stabilization/OI-destruction/tail thresholds referenced by
``LiquidationStabilizationForwardMeasurementContractV1`` are not yet
preregistered, ``classification_state`` never reports ``STABILIZED``,
``CONTINUING``, or ``EXPIRED``.  It is ``UNAVAILABLE`` whenever required
price or post-event flow evidence is missing, and otherwise
``UNCALIBRATED``.  When *both* price and flow evidence are missing at once,
``missing_required_measurements`` lists every missing side (``["PRICE",
"FLOW"]``) with a combined ``classification_reason``; a single-cause
precedence never hides simultaneous missing evidence.  Required price
evidence includes completed 1h, 4h, 5m, and 15m bars reaching past the
event bin's close and both the 1h and 4h rows' own ``core.valid``; missing
5m/15m evidence fails price closed rather than reporting an UNCALIBRATED
state built on an incomplete evidence set.  There is no invented expiry
deadline: the ``expiry`` telemetry field reports a plain elapsed-time
measurement plus an explicit ``EXPIRY_POLICY_NOT_PREREGISTERED`` state,
since no expiry policy has been separately preregistered and approved.
Post-event flow telemetry is bounded to ``POST_EVENT_TELEMETRY_MAX_BINS``
future bins for report size; when that bound truncates the real range,
``series_truncated_by_bound`` is set and ``series_complete_through_as_of``
is never claimed true -- ``series_complete_through_ms`` states exactly how
far the confirmed gapless run reaches.  ``knowledge_time`` is the
measurement's evaluation instant (``as_of_ms``), a safe upper bound that
covers flow plus every 5m/15m/1h/4h price source used -- not the latest 1h
close, which can be older than the 5m/15m evidence also included in the
payload.  The real 1h source timestamp is exposed separately as
``source_1h_close`` (and 4h/short-horizon source timestamps remain
explicit on their own fields), so nothing in the payload is ever dated
later than ``knowledge_time``, and ``knowledge_time`` never exceeds
``as_of_ms``.  Every measurement carries a deterministic
``measurement_hash`` over its evidence context (event-bin quality, flow
evidence, price source timestamps/quality, expiry state), excluding the
hash field itself.  Numeric measurements are kept separate from
classification so a future, separately sealed policy can consume the
numbers without this module pre-judging them.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Iterable

from .chain_source_reader import load_verified_rows
from .feature_engine import build_causal_features
from .liquidation_bin_aggregator_v1 import (
    BIN_STEP_MS,
    DEFAULT_SYMBOLS,
    aggregate_bin,
    build_bins_with_tail_rank,
)
from .liquidation_stabilization_forward_capture import (
    DEFAULT_COVERAGE_ROOT,
    DEFAULT_LIQUIDATION_ROOT,
)
from .market_context_v0 import classify_market_context
from .models import canonical_sha256
from .shared_feature_materializer import (
    DEFAULT_KLINE_ROOT,
    atomic_write_json,
    load_closed_kline_jsonl,
    now_ms,
)


SCHEMA_VERSION = "StabilizationReclaimMeasurementV1"
RUNTIME_AUTHORITY = "NONE"
DEFAULT_OUTPUT = Path("research_lab/reports/stabilization_measurements_latest.json")
DEFAULT_OUTPUT_BINS = 32
SHORT_HORIZON_TIMEFRAMES = ("5m", "15m")
# Bounded report-size window for post-event flow telemetry (how many future
# completed 15m bins are considered), not a classification/stabilization
# threshold. It does not decide stabilized/continuing/expired.
POST_EVENT_TELEMETRY_MAX_BINS = 96


def _finite(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def measure_post_event_flow(
    events: list[dict[str, Any]],
    coverage_rows: list[dict[str, Any]],
    symbol: str,
    bin_row: dict[str, Any],
    *,
    as_of_ms: int,
    liquidation_chain_ok: bool,
    max_post_bins: int = POST_EVENT_TELEMETRY_MAX_BINS,
) -> dict[str, Any]:
    """Measure only actually-completed FUTURE bins after the event bin.

    This never compares the event bin to its own past (that cannot measure
    post-event stabilization). It walks forward from the event bin,
    strictly bounded by ``as_of_ms`` (no bin not yet completed is used), and
    stops at the first uncovered/unavailable post-event bin: a gap in the
    post-event series fails that series closed rather than silently
    splicing across it or reporting a value as if the series were complete.
    """
    base_quality_codes = list(bin_row.get("quality_codes") or [])
    if bin_row["coverage_status"] != "COVERED":
        return {
            "valid": False,
            "event_bin_sell_notional": None,
            "event_bin_buy_notional": None,
            "post_bins_full_expected_count": 0,
            "post_bins_expected_count": 0,
            "post_bins_observed_count": 0,
            "series_truncated_by_bound": False,
            "series_complete_through_as_of": False,
            "series_complete_through_ms": None,
            "cumulative_sell_notional": None,
            "cumulative_buy_notional": None,
            "cumulative_sell_to_event_ratio": None,
            "cumulative_buy_to_sell_ratio": None,
            "quality_codes": base_quality_codes or ["UNAVAILABLE_EVENT_BIN_COVERAGE"],
        }
    event_sell = bin_row["sell_notional"]
    event_buy = bin_row["buy_notional"]
    last_completed_start = ((int(as_of_ms) // BIN_STEP_MS) - 1) * BIN_STEP_MS
    if last_completed_start < bin_row["bin_end_ms"]:
        full_expected_starts: list[int] = []
    else:
        full_expected_starts = list(range(bin_row["bin_end_ms"], last_completed_start + BIN_STEP_MS, BIN_STEP_MS))
    # The bound below is a bounded-report-size window, not a stabilization
    # threshold: it limits how many future bins are inspected per call, not
    # what counts as stabilized/continuing. Truncation must remain visible
    # rather than silently reported as "complete through as_of".
    truncated_by_bound = len(full_expected_starts) > max_post_bins
    expected_starts = full_expected_starts[:max_post_bins]

    observed_rows: list[dict[str, Any]] = []
    for start in expected_starts:
        row = aggregate_bin(events, coverage_rows, symbol, bin_start_ms=start, liquidation_chain_ok=liquidation_chain_ok)
        if row["coverage_status"] != "COVERED":
            break  # Do not skip past a gap; the series stops there.
        observed_rows.append(row)

    # "Complete" means gapless across everything actually inspected (which
    # may itself be a bounded prefix of the full range through as_of_ms).
    bounded_complete = bool(expected_starts) and len(observed_rows) == len(expected_starts)
    # "Complete through as_of" is a stronger, exact claim: it is only true
    # when the inspected range was NOT truncated by the report-size bound,
    # i.e. we actually walked all the way through to as_of_ms with no gap.
    complete_through_as_of = bounded_complete and not truncated_by_bound
    series_complete_through_ms = (
        bin_row["bin_end_ms"] + len(observed_rows) * BIN_STEP_MS if observed_rows else bin_row["bin_end_ms"]
    )
    cumulative_sell = sum(row["sell_notional"] for row in observed_rows) if observed_rows else None
    cumulative_buy = sum(row["buy_notional"] for row in observed_rows) if observed_rows else None
    sell_ratio = (
        cumulative_sell / event_sell if cumulative_sell is not None and event_sell and event_sell > 0 else None
    )
    buy_sell_ratio = (
        cumulative_buy / cumulative_sell
        if cumulative_buy is not None and cumulative_sell and cumulative_sell > 0
        else None
    )
    if not expected_starts:
        codes = ["UNAVAILABLE_NO_COMPLETED_POST_EVENT_BIN"]
    elif not observed_rows:
        codes = ["UNAVAILABLE_POST_EVENT_COVERAGE_GAP"]
    elif not bounded_complete:
        codes = ["UNAVAILABLE_POST_EVENT_COVERAGE_GAP"]
    else:
        codes = ["OK"]
    if truncated_by_bound:
        codes.append("TRUNCATED_BY_BOUND")
    return {
        # Missing/partial post-event coverage fails closed within the
        # inspected (possibly bounded) window: `valid` requires an
        # uninterrupted series across everything actually inspected, not
        # merely "at least one observed bin". A truncated-but-gapless series
        # is still `valid` bounded telemetry; `series_complete_through_as_of`
        # is the field that distinguishes "complete through now" from
        # "complete through the bound only".
        "valid": bounded_complete,
        "event_bin_sell_notional": event_sell,
        "event_bin_buy_notional": event_buy,
        "post_bins_full_expected_count": len(full_expected_starts),
        "post_bins_expected_count": len(expected_starts),
        "post_bins_observed_count": len(observed_rows),
        "series_truncated_by_bound": truncated_by_bound,
        "series_complete_through_as_of": complete_through_as_of,
        "series_complete_through_ms": series_complete_through_ms,
        "cumulative_sell_notional": cumulative_sell,
        "cumulative_buy_notional": cumulative_buy,
        "cumulative_sell_to_event_ratio": sell_ratio,
        "cumulative_buy_to_sell_ratio": buy_sell_ratio,
        "quality_codes": sorted(set(codes)),
    }


def _prepare_short_horizon_price(root: Path, symbol: str, *, as_of_ms: int) -> dict[str, Any]:
    """Load the latest causal 5m/15m rows once for one symbol/as-of pair."""
    result: dict[str, Any] = {}
    for timeframe in SHORT_HORIZON_TIMEFRAMES:
        path = root / DEFAULT_KLINE_ROOT / symbol / f"{timeframe}.jsonl"
        if not path.exists():
            result[timeframe] = {"available": False, "quality_codes": ["UNAVAILABLE_MISSING_PRICE_HISTORY"]}
            continue
        frame, _ = load_closed_kline_jsonl(path, timeframe, as_of_ms=as_of_ms)
        if frame.empty:
            result[timeframe] = {"available": False, "quality_codes": ["UNAVAILABLE_MISSING_PRICE_HISTORY"]}
            continue
        row = frame.iloc[-1]
        close_time = int(row["close_time"])
        if close_time > as_of_ms:
            # Defense in depth: load_closed_kline_jsonl already enforces
            # this, but the temporal cutoff must be explicit and re-checked
            # at this call site too.
            result[timeframe] = {"available": False, "quality_codes": ["UNAVAILABLE_FUTURE_BAR_EXCLUDED"]}
            continue
        close_value, high_value, low_value = float(row["close"]), float(row["high"]), float(row["low"])
        if not (math.isfinite(close_value) and math.isfinite(high_value) and math.isfinite(low_value)):
            result[timeframe] = {"available": False, "quality_codes": ["REJECTED_NON_FINITE_PRICE"]}
            continue
        result[timeframe] = {
            "available": True,
            "knowledge_time": close_time,
            "source_close_time": close_time,
            "close": close_value,
            "high": high_value,
            "low": low_value,
            "quality_codes": ["OK"],
        }
    return result


def _materialize_short_horizon_price(prepared: dict[str, Any], *, bin_end_ms: int) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for timeframe in SHORT_HORIZON_TIMEFRAMES:
        row = dict(prepared.get(timeframe) or {})
        close_time = row.get("source_close_time")
        if row.get("available") and close_time is not None and int(close_time) < bin_end_ms:
            result[timeframe] = {
                "available": False,
                "knowledge_time": int(close_time),
                "quality_codes": ["UNAVAILABLE_NO_COMPLETED_BAR_AFTER_BIN"],
            }
        else:
            result[timeframe] = row
    return result


def measure_short_horizon_price(root: Path, symbol: str, *, as_of_ms: int, bin_end_ms: int) -> dict[str, Any]:
    """Bounded, source-referenced completed 5m/15m OHLC telemetry.

    This reads raw closed-bar values directly; it does not compute a second
    RSI/ADX/momentum engine at 5m/15m. Only a bar whose close_time is at or
    before as_of_ms (never a bar the caller could not yet know) and at or
    after bin_end_ms (a bar completed after the event bin closed) is used.
    """
    prepared = _prepare_short_horizon_price(root, symbol, as_of_ms=as_of_ms)
    return _materialize_short_horizon_price(prepared, bin_end_ms=bin_end_ms)


def _prepare_price_inputs(root: Path, symbol: str, *, as_of_ms: int) -> dict[str, Any]:
    """Load and compute immutable price inputs once for a report build."""
    one_path = root / DEFAULT_KLINE_ROOT / symbol / "1h.jsonl"
    four_path = root / DEFAULT_KLINE_ROOT / symbol / "4h.jsonl"
    if not one_path.exists() or not four_path.exists():
        return {"error": "UNAVAILABLE_MISSING_PRICE_HISTORY"}
    one, _ = load_closed_kline_jsonl(one_path, "1h", as_of_ms=as_of_ms)
    four, _ = load_closed_kline_jsonl(four_path, "4h", as_of_ms=as_of_ms)
    if one.empty or four.empty:
        return {"error": "UNAVAILABLE_MISSING_PRICE_HISTORY"}
    return {
        "one_features": build_causal_features(one, "1h"),
        "four_features": build_causal_features(four, "4h"),
        "short_horizon": _prepare_short_horizon_price(root, symbol, as_of_ms=as_of_ms),
    }


def measure_price_state(
    root: Path,
    symbol: str,
    *,
    as_of_ms: int,
    bin_end_ms: int,
    prepared_inputs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Measure price state as of ``as_of_ms``.

    ``knowledge_time`` is the evaluation instant ``as_of_ms`` itself -- not
    the latest completed 1h close. The 1h bar is only one of several
    evidence sources (5m/15m/1h/4h); reporting its close as the payload's
    knowledge_time understates how current the 5m/15m evidence actually is
    and can make the payload claim evidence newer than its own
    knowledge_time. ``as_of_ms`` is a safe, conservative upper bound for
    every source timestamp because ``load_closed_kline_jsonl`` already
    rejects any bar whose close_time exceeds ``as_of_ms``. The real 1h
    source timestamp is preserved separately as ``source_1h_close``.
    """
    prepared = prepared_inputs if prepared_inputs is not None else _prepare_price_inputs(root, symbol, as_of_ms=as_of_ms)
    if prepared.get("error"):
        return {
            "valid": False,
            "knowledge_time": as_of_ms,
            "source_1h_close": None,
            "quality_codes": [str(prepared["error"])],
        }
    one_features = prepared["one_features"]
    four_features = prepared["four_features"]
    one_row = one_features.iloc[-1]
    source_1h_close = int(one_row["close_time"])
    if source_1h_close < bin_end_ms:
        return {
            "valid": False,
            "knowledge_time": as_of_ms,
            "source_1h_close": source_1h_close,
            "quality_codes": ["UNAVAILABLE_NO_COMPLETED_BAR_AFTER_BIN"],
        }
    four_known = four_features[four_features["close_time"] <= source_1h_close]
    if four_known.empty:
        return {
            "valid": False,
            "knowledge_time": as_of_ms,
            "source_1h_close": source_1h_close,
            "quality_codes": ["UNAVAILABLE_NO_COMPLETED_4H_BAR"],
        }
    four_row = four_known.iloc[-1]
    if not bool(one_row.get("core.valid", False)):
        return {
            "valid": False,
            "knowledge_time": as_of_ms,
            "source_1h_close": source_1h_close,
            "quality_codes": ["UNAVAILABLE_WARMUP_1H"],
        }
    if not bool(four_row.get("core.valid", False)):
        return {
            "valid": False,
            "knowledge_time": as_of_ms,
            "source_1h_close": source_1h_close,
            "quality_codes": ["UNAVAILABLE_WARMUP_4H"],
        }

    def value(row: Any, feature_id: str) -> float | None:
        raw = row.get(feature_id)
        if raw is None or isinstance(raw, bool) or not _finite(raw):
            return None
        return float(raw)

    short_horizon = _materialize_short_horizon_price(prepared["short_horizon"], bin_end_ms=bin_end_ms)
    short_horizon_missing = [
        timeframe for timeframe in SHORT_HORIZON_TIMEFRAMES if not short_horizon.get(timeframe, {}).get("available")
    ]
    if short_horizon_missing:
        # Required completed post-event 5m/15m evidence is missing: this
        # fails price_state closed rather than reporting UNCALIBRATED over
        # an incomplete evidence set.
        codes: list[str] = []
        for timeframe in short_horizon_missing:
            codes.extend(short_horizon.get(timeframe, {}).get("quality_codes") or [])
        return {
            "valid": False,
            "knowledge_time": as_of_ms,
            "source_1h_close": source_1h_close,
            "quality_codes": sorted(set(codes)) or ["UNAVAILABLE_SHORT_HORIZON_EVIDENCE"],
            "short_horizon": short_horizon,
        }

    context = classify_market_context(symbol, one_row).to_dict()
    close = value(one_row, "close")
    reference_level = value(one_row, "trend.ema.1h.48")
    reclaimed = None if close is None or reference_level is None else bool(close > reference_level)
    four_hour_close_time = int(four_row["close_time"])
    return {
        "valid": True,
        "knowledge_time": as_of_ms,
        "source_1h_close": source_1h_close,
        "quality_codes": ["OK"],
        "price_reclaim": {
            "source_1h_close": source_1h_close,
            "close": close,
            "reference_level_ema48": reference_level,
            "reclaimed_above_ema48": reclaimed,
        },
        "momentum_lifecycle": {
            "mom_level_1h": value(one_row, "mom.level.1h"),
            "mom_slope_1h_6": value(one_row, "mom.slope.1h.6"),
            "mom_accel_1h_6": value(one_row, "mom.accel.1h.6"),
            "mom_decay_ratio_1h_24_72": value(one_row, "mom.decay_ratio.1h.24_72"),
        },
        "extension_atr": {
            "distance_ema_atr_1h_48": value(one_row, "trend.distance_ema_atr.1h.48"),
        },
        "structure_room": {
            "room_up_atr_1h_168": value(one_row, "structure.room_up_atr.1h.168"),
            "room_down_atr_1h_168": value(one_row, "structure.room_down_atr.1h.168"),
        },
        "regime": context,
        "short_horizon": short_horizon,
        "four_hour": {
            "source_close_time": four_hour_close_time,
            "valid": bool(four_row.get("core.valid", False)),
            "mom_norm_4h_6": value(four_row, "mom.norm.4h.6"),
            "mom_norm_4h_18": value(four_row, "mom.norm.4h.18"),
            "mom_norm_4h_42": value(four_row, "mom.norm.4h.42"),
            "vol_atr_4h_14": value(four_row, "vol.atr.4h.14"),
            "adx_4h_14": value(four_row, "indicator.adx.4h.14"),
        },
        "source_4h_close": four_hour_close_time,
    }


def measure_expiry(*, knowledge_time: int | None, bin_end_ms: int) -> dict[str, Any]:
    """Elapsed-time telemetry only. No expiry deadline is invented here.

    ``LiquidationStabilizationForwardMeasurementContractV1`` does not define
    an expiry window, and the operator requires explicit approval before any
    new architecture threshold is adopted. Until an expiry policy is
    separately preregistered and sealed, this always reports
    ``UNCALIBRATED`` / ``EXPIRY_POLICY_NOT_PREREGISTERED`` -- never a
    fabricated deadline or an ``expired`` verdict.
    """
    hours_since = None if knowledge_time is None else max(0.0, (knowledge_time - bin_end_ms) / 3_600_000.0)
    return {
        "hours_since_bin_close": hours_since,
        "policy_preregistered": False,
        "state": "UNCALIBRATED",
        "reason": "EXPIRY_POLICY_NOT_PREREGISTERED",
    }


def build_stabilization_measurement(
    root: Path,
    symbol: str,
    bin_row: dict[str, Any],
    *,
    events: list[dict[str, Any]],
    coverage_rows: list[dict[str, Any]],
    liquidation_chain_ok: bool,
    as_of_ms: int,
    prepared_price_inputs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    flow = measure_post_event_flow(
        events, coverage_rows, symbol, bin_row, as_of_ms=as_of_ms, liquidation_chain_ok=liquidation_chain_ok
    )
    price_state = measure_price_state(
        root,
        symbol,
        as_of_ms=as_of_ms,
        bin_end_ms=bin_row["bin_end_ms"],
        prepared_inputs=prepared_price_inputs,
    )
    expiry = measure_expiry(knowledge_time=price_state.get("knowledge_time"), bin_end_ms=bin_row["bin_end_ms"])

    # Classification is UNAVAILABLE whenever any required evidence -- price
    # or post-event flow -- is missing, even if the other half is valid. A
    # valid-looking UNCALIBRATED state must never be reported over missing
    # source evidence, and simultaneous missing evidence must not be hidden
    # behind a single-cause precedence: both reasons are surfaced together.
    missing_required_measurements: list[str] = []
    if not price_state["valid"]:
        missing_required_measurements.append("PRICE")
    if not flow["valid"]:
        missing_required_measurements.append("FLOW")

    if missing_required_measurements:
        classification_state = "UNAVAILABLE"
        if missing_required_measurements == ["PRICE"]:
            classification_reason = "MISSING_REQUIRED_PRICE_MEASUREMENT"
        elif missing_required_measurements == ["FLOW"]:
            classification_reason = "MISSING_REQUIRED_FLOW_MEASUREMENT"
        else:
            classification_reason = "MISSING_REQUIRED_PRICE_AND_FLOW_MEASUREMENT"
    else:
        classification_state = "UNCALIBRATED"
        classification_reason = "THRESHOLDS_NOT_PREREGISTERED"

    quality_codes = sorted(set(flow["quality_codes"]) | set(price_state["quality_codes"]))
    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "symbol": symbol,
        "bin_start_ms": bin_row["bin_start_ms"],
        "bin_end_ms": bin_row["bin_end_ms"],
        "knowledge_time": price_state.get("knowledge_time"),
        "source_1h_close": price_state.get("source_1h_close"),
        "classification_state": classification_state,
        "classification_reason": classification_reason,
        "missing_required_measurements": missing_required_measurements,
        "flow": flow,
        "expiry": expiry,
        "quality_codes": quality_codes,
        "provenance": ["FeatureEngineContractV1", "MarketContextV0", "binance_usdm.force_order_snapshot.v1"],
    }
    if price_state["valid"]:
        payload["price_reclaim"] = price_state["price_reclaim"]
        payload["momentum_lifecycle"] = price_state["momentum_lifecycle"]
        payload["extension_atr"] = price_state["extension_atr"]
        payload["structure_room"] = price_state["structure_room"]
        payload["regime"] = price_state["regime"]
        payload["short_horizon"] = price_state["short_horizon"]
        payload["four_hour"] = price_state["four_hour"]
        payload["source_4h_close"] = price_state["source_4h_close"]

    # Deterministic per-measurement identity: depends on the evidence
    # context (event-bin quality, flow evidence, price source timestamps
    # and quality, expiry state), not only the headline numbers, and never
    # includes the hash field itself.
    identity = {
        "schema_version": SCHEMA_VERSION,
        "symbol": symbol,
        "bin_start_ms": bin_row["bin_start_ms"],
        "bin_end_ms": bin_row["bin_end_ms"],
        "knowledge_time": price_state.get("knowledge_time"),
        "source_1h_close": price_state.get("source_1h_close"),
        "classification_state": classification_state,
        "classification_reason": classification_reason,
        "missing_required_measurements": missing_required_measurements,
        "event_bin_coverage_status": bin_row.get("coverage_status"),
        "event_bin_quality_codes": sorted(bin_row.get("quality_codes") or []),
        "flow_valid": flow["valid"],
        "flow_quality_codes": sorted(flow["quality_codes"]),
        "flow_post_bins_observed_count": flow["post_bins_observed_count"],
        "flow_series_truncated_by_bound": flow["series_truncated_by_bound"],
        "flow_series_complete_through_ms": flow["series_complete_through_ms"],
        "price_valid": price_state["valid"],
        "price_quality_codes": sorted(price_state["quality_codes"]),
        "price_source_1h_close": price_state.get("source_1h_close"),
        "price_source_4h_close": price_state.get("source_4h_close"),
        "expiry_state": expiry["state"],
        "expiry_reason": expiry["reason"],
    }
    payload["measurement_hash"] = canonical_sha256(identity)
    return payload


def build_stabilization_report(
    root: Path,
    symbols: Iterable[str],
    *,
    as_of_ms: int | None = None,
    output_bins: int = DEFAULT_OUTPUT_BINS,
) -> dict[str, Any]:
    as_of = int(as_of_ms if as_of_ms is not None else now_ms())
    liquidation_paths = sorted((root / DEFAULT_LIQUIDATION_ROOT).glob("date=*/events.jsonl"))
    coverage_paths = sorted((root / DEFAULT_COVERAGE_ROOT).glob("date=*/coverage.jsonl"))
    events, liquidation_chain_status = load_verified_rows(liquidation_paths)
    coverage_rows, coverage_chain_status = load_verified_rows(coverage_paths)
    chain_status = {"liquidation": liquidation_chain_status, "coverage": coverage_chain_status}
    liquidation_chain_ok = bool(liquidation_chain_status["ok"])

    symbol_measurements: dict[str, Any] = {}
    for raw_symbol in symbols:
        symbol = str(raw_symbol).upper().strip()
        symbol_events = [row for row in events if str(row.get("symbol") or "").upper() == symbol]
        bins = build_bins_with_tail_rank(
            symbol_events,
            coverage_rows,
            symbol,
            as_of_ms=as_of,
            output_bins=output_bins,
            tail_history_bins=0,
            liquidation_chain_ok=liquidation_chain_ok,
        )
        prepared_price_inputs = _prepare_price_inputs(root, symbol, as_of_ms=as_of)
        symbol_measurements[symbol] = [
            build_stabilization_measurement(
                root,
                symbol,
                bin_row,
                events=symbol_events,
                coverage_rows=coverage_rows,
                liquidation_chain_ok=liquidation_chain_ok,
                as_of_ms=as_of,
                prepared_price_inputs=prepared_price_inputs,
            )
            for bin_row in bins
        ]

    identity = {
        "schema_version": SCHEMA_VERSION,
        "as_of_ms": as_of,
        "symbols": symbol_measurements,
        "chain_status": chain_status,
    }
    return {
        **identity,
        "report_hash": canonical_sha256(identity),
        "runtime_authority": RUNTIME_AUTHORITY,
        "strategy_decision_authority": False,
        "execution_authority": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--as-of-ms", type=int, default=None)
    parser.add_argument("--output-bins", type=int, default=DEFAULT_OUTPUT_BINS)
    parser.add_argument("--print", action="store_true", dest="print_payload")
    args = parser.parse_args()
    symbols = [item.strip().upper() for item in args.symbols.split(",") if item.strip()]
    payload = build_stabilization_report(
        args.root, symbols, as_of_ms=args.as_of_ms, output_bins=args.output_bins
    )
    output = args.output if args.output.is_absolute() else args.root / args.output
    atomic_write_json(output, payload)
    if args.print_payload:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

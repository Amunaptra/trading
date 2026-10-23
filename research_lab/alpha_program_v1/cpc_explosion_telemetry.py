"""Pure EXPLOSION telemetry math: score, eligibility diagnostics, forward outcome.

ZERO AUTHORITY.  This module observes sudden liquidity/momentum breakouts that
the normal CPC fixed-core 30d liquidity rule intentionally excludes.  It has no
file, network, clock, CPC, V4, execution or exchange access: every input is
passed in and every result is a plain dict.  Nothing here creates candidates,
intents, plans or orders, and nothing claims economic validation.

Score (all weights/thresholds are experimental config, not a promoted rule)::

    total = sum(weight_i * score_i for components that are OK)

Missing components contribute nothing, are listed explicitly and are never
imputed or renormalised; ``score_upper_bound`` shows the best case.  Only data
validity (5m bars) and exchangeability/cost observability are hard diagnostic
eligibility conditions.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from statistics import median
from typing import Any, Mapping, Sequence

OBSERVATION_SCHEMA = "CPCExplosionObservationV1"
OUTCOME_SCHEMA = "CPCExplosionOutcomeV1"
CONFIG_SCHEMA = "CPCExplosionTelemetryConfigV1"
HYPOTHESIS_LABEL = "EXPERIMENTAL_UNVALIDATED_OBSERVATION_HYPOTHESIS"
FIVE_MINUTES_MS = 300_000
COMPONENTS = ("volume_acceleration", "price_impulse", "taker_flow_acceleration",
              "oi_acceleration", "compression_breakout")
CPC_CONTEXT_FIELDS = (
    "liquidity_eligible", "liquidity_rank_30d", "liquidity_median_daily_quote_30d",
    "liquidity_coverage_7d", "liquidity_history_continuous_30d", "quote_volume",
    "multi_horizon_momentum_rank", "oi_change_6h_z30_rank", "signed_taker",
    "momentum_rank", "cpc_status", "cpc_reasons",
)


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


# --------------------------------------------------------------------------- config
def load_config(source: Path | str | Mapping[str, Any]) -> dict[str, Any]:
    """Validate the experimental config and stamp its content hash."""
    if isinstance(source, Mapping):
        raw = json.loads(json.dumps(source))
    else:
        raw = json.loads(Path(source).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("schema_version") != CONFIG_SCHEMA:
        raise ValueError("invalid_config_schema")
    if raw.get("runtime_authority") != "NONE" or raw.get("execution_authority") != "NONE":
        raise ValueError("config_must_be_zero_authority")
    if raw.get("status") != "EXPERIMENTAL_OBSERVATION_ONLY":
        raise ValueError("config_must_be_experimental")
    weights = raw.get("weights")
    if not isinstance(weights, dict) or set(weights) != set(COMPONENTS):
        raise ValueError("invalid_weights_keys")
    if any(not _num(w) or w < 0 for w in weights.values()) or abs(sum(weights.values()) - 1.0) > 1e-9:
        raise ValueError("weights_must_be_nonnegative_and_sum_to_one")
    for name in ("trigger_threshold", "track_min_score"):
        if not _num(raw.get(name)) or not 0 <= raw[name] <= 1:
            raise ValueError(f"invalid_{name}")
    if raw["track_min_score"] > raw["trigger_threshold"]:
        raise ValueError("track_min_score_above_trigger_threshold")
    windows = raw.get("windows") or {}
    if (windows.get("min_bars", 0) < windows.get("baseline_bars", 0) + windows.get("accel_bars", 0)
            or windows.get("min_bars", 0) < windows.get("atr_bars", 0) + windows.get("accel_bars", 0) + 1
            or windows.get("fetch_bars", 0) < windows.get("min_bars", 0)
            or windows.get("rolling_hour_bars", 0) < 1):
        raise ValueError("invalid_windows")
    for name in ("volume_ratio", "impulse_atr", "taker_accel", "oi_z"):
        ramp = (raw.get("ramps") or {}).get(name) or {}
        if not (_num(ramp.get("lo")) and _num(ramp.get("hi")) and ramp["hi"] > ramp["lo"]):
            raise ValueError(f"invalid_ramp:{name}")
    if raw["ramps"]["volume_ratio"]["lo"] <= 0:
        raise ValueError("invalid_ramp:volume_ratio")
    horizons = (raw.get("forward") or {}).get("horizons_ms")
    if (not isinstance(horizons, list) or not horizons
            or any(type(h) is not int or h <= 0 or h % FIVE_MINUTES_MS for h in horizons)):
        raise ValueError("invalid_horizons")
    fetch = raw.get("fetch") or {}
    for name in ("workers", "max_requests_per_cycle", "planned_universe"):
        if type(fetch.get(name)) is not int or fetch[name] < 1:
            raise ValueError(f"invalid_fetch:{name}")
    if (type(fetch.get("exchange_info_attempts")) is not int
            or not 1 <= fetch["exchange_info_attempts"] <= 3):
        raise ValueError("invalid_fetch:exchange_info_attempts")
    for name in ("pacing_seconds", "cycle_deadline_seconds", "assumed_latency_seconds",
                 "timeout_seconds", "exchange_info_timeout_seconds"):
        if not _num(fetch.get(name)) or fetch[name] <= 0:
            raise ValueError(f"invalid_fetch:{name}")
    if (not _num(fetch.get("exchange_info_retry_seconds"))
            or fetch["exchange_info_retry_seconds"] < 0
            or fetch["exchange_info_retry_seconds"] > 5):
        raise ValueError("invalid_fetch:exchange_info_retry_seconds")
    # The fetch design must be able to cover the planned universe inside the
    # deadline (with 20% margin) at the assumed per-request latency.
    if (fetch["max_requests_per_cycle"] < fetch["planned_universe"]
            or plan_fetch_makespan_seconds(fetch["planned_universe"], fetch,
                                           latency_s=fetch["assumed_latency_seconds"])
            > 0.8 * fetch["cycle_deadline_seconds"]):
        raise ValueError("fetch_cannot_cover_planned_universe")
    raw["config_sha256"] = hashlib.sha256(canonical_bytes(
        {k: v for k, v in raw.items() if k != "config_sha256"})).hexdigest()
    return raw


def plan_fetch_makespan_seconds(requests: int, fetch: Mapping[str, Any], *, latency_s: float) -> float:
    """Best-case wall time to issue ``requests`` GETs under bounded concurrency + pacing.

    Two independent lower bounds: concurrency waves (``ceil(n/workers)`` x latency)
    and the global start-slot pacing (``(n-1)`` x pacing + one latency).
    """
    if requests <= 0:
        return 0.0
    waves = -(-requests // fetch["workers"]) * latency_s
    paced = (requests - 1) * fetch["pacing_seconds"] + latency_s
    return max(waves, paced)


def latest_closed_boundary(now_ms: int) -> int:
    """Open time of the still-forming 5m bar == close+1 of the latest closed one."""
    return (int(now_ms) // FIVE_MINUTES_MS) * FIVE_MINUTES_MS


def observation_id(symbol: str, decision_time: int) -> str:
    """One immutable observation per symbol per closed-5m boundary."""
    return hashlib.sha256(canonical_bytes([OBSERVATION_SCHEMA, symbol, int(decision_time)])).hexdigest()[:32]


# --------------------------------------------------------------------------- helpers
def _num(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _ramp(x: float, lo: float, hi: float) -> float:
    return min(1.0, max(0.0, (x - lo) / (hi - lo)))


def _missing(reason: str) -> dict[str, Any]:
    return {"state": "MISSING", "reason": reason, "raw": None, "score": None,
            "weight": None, "contribution": None}


def _ok(raw: dict[str, Any], score: float) -> dict[str, Any]:
    return {"state": "OK", "reason": None, "raw": raw, "score": score,
            "weight": None, "contribution": None}


def _validate_bars(bars: Any, decision_time: int, cfg: Mapping[str, Any]
                   ) -> tuple[list[dict[str, Any]] | None, list[str]]:
    windows = cfg["windows"]
    if not isinstance(bars, (list, tuple)):
        return None, ["bars_unavailable:not_a_list"]
    by_open: dict[int, dict[str, Any]] = {}
    for raw in bars:
        if not isinstance(raw, Mapping):
            return None, ["bars_invalid_row"]
        try:
            open_time, close_time = int(raw["open_time"]), int(raw["close_time"])
        except (KeyError, TypeError, ValueError):
            return None, ["bars_invalid_row"]
        if close_time > decision_time:          # causal cutoff: future bars never enter
            continue
        if raw.get("closed") is not True:
            return None, ["bars_not_closed"]
        row = dict(raw, open_time=open_time, close_time=close_time)
        if open_time in by_open and by_open[open_time] != row:
            return None, ["bars_conflicting"]
        by_open[open_time] = row
    ordered = [by_open[key] for key in sorted(by_open)][-windows["fetch_bars"]:]
    if not ordered:
        return None, ["bars_insufficient"]
    if ordered[-1]["close_time"] != decision_time:
        return None, ["bars_not_at_decision"]
    if len(ordered) < windows["min_bars"]:
        return None, ["bars_insufficient"]
    tail = ordered[-windows["min_bars"]:]
    for prev, cur in zip(tail, tail[1:]):
        if cur["open_time"] - prev["open_time"] != FIVE_MINUTES_MS:
            return None, ["bars_not_contiguous"]
    for bar in tail:
        if bar["close_time"] - bar["open_time"] != FIVE_MINUTES_MS - 1:
            return None, ["bars_not_contiguous"]
        try:
            o, h, l, c = (float(bar[k]) for k in ("open", "high", "low", "close"))
        except (KeyError, TypeError, ValueError):
            return None, ["bars_invalid_ohlc"]
        if not all(math.isfinite(v) and v > 0 for v in (o, h, l, c)) or h < max(o, c) or l > min(o, c):
            return None, ["bars_invalid_ohlc"]
        bar.update(open=o, high=h, low=l, close=c)
    return tail, []


def _floats(bars: Sequence[Mapping[str, Any]], key: str) -> list[float] | None:
    values = []
    for bar in bars:
        value = bar.get(key)
        if not _num(value) or value < 0:
            return None
        values.append(float(value))
    return values


def _true_range(bar: Mapping[str, Any], prev_close: float) -> float:
    return max(bar["high"] - bar["low"], abs(bar["high"] - prev_close), abs(bar["low"] - prev_close))


def _oi_component(oi: Mapping[str, Any] | None, decision_time: int, as_of_ms: int,
                  cfg: Mapping[str, Any]) -> tuple[dict[str, Any], str, dict[str, Any]]:
    """OI acceleration from exact-grid samples; returns (component, quality, source ts)."""
    params, ramp = cfg["oi"], cfg["ramps"]["oi_z"]
    grid, steps = params["grid_ms"], params["change_steps"]
    source = {"latest_sample_ms": None, "latest_received_at_ms": None}
    if not isinstance(oi, Mapping) or oi.get("error") or not isinstance(oi.get("samples"), Mapping):
        return _missing(str((oi or {}).get("error") or "oi_unavailable")), "MISSING", source
    receipts = oi.get("receipts") if isinstance(oi.get("receipts"), Mapping) else {}
    usable: dict[int, float] = {}
    for ms, value in oi["samples"].items():
        ms = int(ms)
        receipt = receipts.get(ms)
        if (ms % grid or ms > decision_time or not _num(receipt) or receipt > as_of_ms
                or not _num(value) or value <= 0):
            continue                                  # not causal / malformed: never used
        usable[ms] = float(value)
    if not usable:
        return _missing("oi_no_causal_samples"), "MISSING", source
    latest = max(usable)
    source.update(latest_sample_ms=latest, latest_received_at_ms=receipts.get(latest))
    age = decision_time - latest
    if age > params["max_sample_age_ms"]:
        return _missing(f"oi_stale_age_ms:{age}"), "STALE", source
    back = latest - steps * grid
    if back not in usable:
        return _missing("oi_grid_gap"), "INSUFFICIENT_HISTORY", source
    change = usable[latest] / usable[back] - 1.0
    baseline = []
    for k in range(1, params["baseline_changes"] + 1):
        end, start = latest - k * grid, latest - (k + steps) * grid
        if end in usable and start in usable:
            baseline.append(abs(usable[end] / usable[start] - 1.0))
    if len(baseline) < params["min_baseline_changes"]:
        return _missing("oi_baseline_insufficient"), "INSUFFICIENT_HISTORY", source
    scale = max(median(baseline), cfg["floors"]["oi_scale"])
    z = change / scale
    raw = {"change": change, "scale": scale, "z": z, "sample_ms": latest, "age_ms": age,
           "baseline_n": len(baseline), "oi_quantity_basis": True}
    return _ok(raw, _ramp(z, ramp["lo"], ramp["hi"])), "OK", source


def _hourly_state(hourly: Mapping[str, Any] | None, decision_time: int, as_of_ms: int,
                  cfg: Mapping[str, Any]) -> tuple[str, dict[str, Any] | None, dict[str, Any]]:
    snapshot = (hourly or {}).get("snapshot")
    row = (hourly or {}).get("row")
    if (hourly or {}).get("error") or not isinstance(snapshot, Mapping) or not isinstance(row, Mapping):
        return "MISSING", None, {}
    meta = {"snapshot_id": snapshot.get("snapshot_id"),
            "snapshot_decision_time": snapshot.get("decision_time"),
            "snapshot_as_of_ms": snapshot.get("as_of_ms")}
    d, a = snapshot.get("decision_time"), snapshot.get("as_of_ms")
    if not (type(d) is int and type(a) is int):
        return "MISSING", None, meta
    if d > decision_time or a > as_of_ms:
        return "FUTURE_CONTEXT", None, meta
    if decision_time - a > cfg["eligibility"]["max_hourly_context_age_ms"]:
        return "STALE", dict(row), meta
    return "OK", dict(row), meta


def _cpc_context(row: Mapping[str, Any] | None, meta: Mapping[str, Any]) -> dict[str, Any]:
    ctx: dict[str, Any] = {"snapshot_id": meta.get("snapshot_id"),
                           "snapshot_decision_time": meta.get("snapshot_decision_time"),
                           "snapshot_as_of_ms": meta.get("snapshot_as_of_ms")}
    for key in CPC_CONTEXT_FIELDS:
        value = (row or {}).get(key)
        if isinstance(value, (bool, str)) or _num(value):
            ctx[key] = value
        elif isinstance(value, list) and all(isinstance(v, str) for v in value):
            ctx[key] = value[:16]
        else:
            ctx[key] = None
    return ctx


def _eligibility(exchange: Mapping[str, Any] | None, book: Mapping[str, Any] | None,
                 decision_time: int, as_of_ms: int, cfg: Mapping[str, Any]
                 ) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    reasons: list[str] = []
    state = str((exchange or {}).get("state") or "UNKNOWN")
    if state != "TRADEABLE":
        reasons.append(f"not_exchangeable:{state}")
    cost: dict[str, Any] = {"spread_bps": None, "measured_after_decision_ms": None,
                            "max_bbo_spread_bps": cfg["eligibility"]["max_bbo_spread_bps"]}
    book_quality = "MISSING"
    bid, ask, received = ((book or {}).get(k) for k in ("bid", "ask", "received_at_ms"))
    if (isinstance(book, Mapping) and book.get("state") == "OK" and _num(bid) and _num(ask)
            and 0 < bid < ask and type(received) is int and received <= as_of_ms):
        spread = (ask - bid) / ((ask + bid) / 2.0) * 10_000.0
        cost.update(spread_bps=spread, measured_after_decision_ms=received - decision_time,
                    bid=bid, ask=ask)
        book_quality = "OK"
        if spread > cfg["eligibility"]["max_bbo_spread_bps"]:
            reasons.append(f"spread_above_ceiling:{spread:.2f}")
    else:
        reasons.append("spread_unobservable")
    return ({"state": "INELIGIBLE" if reasons else "ELIGIBLE", "reasons": reasons},
            cost, {"exchange": "OK" if state == "TRADEABLE" else state, "book": book_quality})


DEMO_COMPAT_STATES = ("TRADEABLE", "NOT_TRADEABLE", "UNKNOWN")


def _demo_compat(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    """Cached Demo exchange-info verdict; anything unproven is UNKNOWN, never TRADEABLE."""
    if not isinstance(raw, Mapping):
        return {"state": "UNKNOWN", "reason": "not_provided", "source_ref": None}
    state = raw.get("state")
    return {"state": state if state in DEMO_COMPAT_STATES else "UNKNOWN",
            "reason": raw.get("reason") if state in DEMO_COMPAT_STATES else "invalid_state",
            "source_ref": raw.get("source_ref")}


# --------------------------------------------------------------------------- observation
def build_observation(*, symbol: str, decision_time: int, as_of_ms: int,
                      bars: Sequence[Mapping[str, Any]] | None, bars_error: str | None,
                      oi: Mapping[str, Any] | None, hourly: Mapping[str, Any] | None,
                      exchange: Mapping[str, Any] | None, book: Mapping[str, Any] | None,
                      config: Mapping[str, Any],
                      demo_compat: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Build one immutable, causal observation for ``symbol`` at ``decision_time``.

    ``decision_time`` is the latest closed 5m bar's close_time; ``as_of_ms`` is
    the knowledge cutoff (when the inputs were read) and never precedes it.

    ``exchange`` is the *public* tradeability state and, with the observed BBO,
    alone decides observational eligibility.  ``demo_compat`` is the cached Demo
    exchange-info result, recorded separately (TRADEABLE / NOT_TRADEABLE /
    UNKNOWN); it never affects eligibility and defaults to UNKNOWN.
    """
    if type(decision_time) is not int or (decision_time + 1) % FIVE_MINUTES_MS:
        raise ValueError("decision_time_not_on_5m_boundary")
    if type(as_of_ms) is not int or as_of_ms < decision_time:
        raise ValueError("knowledge_cutoff_precedes_decision")
    cfg = config
    weights, windows = cfg["weights"], cfg["windows"]
    hourly_quality, hourly_row, hourly_meta = _hourly_state(hourly, decision_time, as_of_ms, cfg)
    eligibility, cost, elig_quality = _eligibility(exchange, book, decision_time, as_of_ms, cfg)
    demo = _demo_compat(demo_compat)
    oi_component, oi_quality, oi_source = _oi_component(oi, decision_time, as_of_ms, cfg)
    clean, bar_reasons = (None, [f"bars_unavailable:{bars_error}"]) if bars is None \
        else _validate_bars(bars, decision_time, cfg)
    if bars is None and not bars_error:
        bar_reasons = ["bars_unavailable:unknown"]

    observation: dict[str, Any] = {
        "schema_version": OBSERVATION_SCHEMA,
        "observation_id": observation_id(symbol, decision_time),
        "symbol": symbol,
        "hypothesis_label": HYPOTHESIS_LABEL,
        "runtime_authority": "NONE", "execution_authority": "NONE",
        "eligible_for_execution": False, "chase_permission": "NONE",
        "economic_validation": "NONE",
        "decision_time": decision_time, "knowledge_cutoff_ms": as_of_ms,
        "config_sha256": cfg["config_sha256"],
        "weights": dict(weights), "trigger_threshold": cfg["trigger_threshold"],
        "eligibility": eligibility, "cost_observability": cost,
        "data_quality": {"bars_5m": "OK" if clean else "UNAVAILABLE", "oi": oi_quality,
                         "volume": "MISSING", "taker_flow": "MISSING",
                         "hourly_context": hourly_quality, **elig_quality,
                         "demo_compat": demo["state"]},
        "exchangeability": {
            "public": {"state": str((exchange or {}).get("state") or "UNKNOWN"),
                       "source_ref": (exchange or {}).get("source_ref")},
            "demo_compat": demo,
        },
        "source_timestamps": {
            "oi": oi_source, "hourly_context": hourly_meta,
            "exchange": {"source_ref": (exchange or {}).get("source_ref")},
            "book": {"received_at_ms": (book or {}).get("received_at_ms")},
        },
        "cpc_context": _cpc_context(hourly_row, hourly_meta),
        "direction": None, "components": {}, "total_score": None,
        "available_weight": None, "missing_weight": None, "score_upper_bound": None,
        "missing_components": [], "extension": None,
        "liquidity_divergence": {"normal_30d_failed": None, "median_daily_quote_30d": None,
                                 "rolling_1h_quote": None, "current_liquidity_accel_passed": None,
                                 "divergence": None},
        "reference_price": None, "bar": None,
        "trigger_status": "UNAVAILABLE", "rejection_reasons": list(bar_reasons),
        "diagnostics": [] if demo["state"] == "TRADEABLE" else [f"demo_compat:{demo['state']}"],
    }
    if clean is None:
        return observation

    n, t = len(clean), len(clean) - 1
    accel, base_n, atr_n = windows["accel_bars"], windows["baseline_bars"], windows["atr_bars"]
    comp_n = windows["compression_bars"]
    last = clean[t]
    anchor = t - accel                                # last bar before the impulse window
    # ATR is measured strictly on bars before the impulse window.
    trs = [_true_range(clean[i], clean[i - 1]["close"]) for i in range(anchor - atr_n + 1, anchor + 1)]
    atr = sum(trs) / len(trs)
    move = last["close"] - clean[anchor]["close"]
    direction = "long" if move > 0 else "short" if move < 0 else None
    sign = 1 if direction == "long" else -1 if direction == "short" else 0
    observation["direction"] = direction
    observation["reference_price"] = last["close"]
    observation["bar"] = {"open_time": last["open_time"], "close_time": last["close_time"],
                          "close": last["close"], "received_at_ms": last.get("received_at_ms")}
    observation["source_timestamps"]["bars_5m"] = {
        "last_open_time": last["open_time"], "last_close_time": last["close_time"],
        "received_at_ms": last.get("received_at_ms"),
        "source_ref": last.get("source_ref")}

    components: dict[str, dict[str, Any]] = {}
    # 1. volume acceleration ------------------------------------------------------
    quote = _floats(clean, "quote_volume")
    recent_idx = range(t - accel + 1, t + 1)
    base_idx = range(anchor - base_n + 1, anchor + 1)
    rolling_quote = None
    if quote is None:
        components["volume_acceleration"] = _missing("quote_volume_missing")
    else:
        recent = sum(quote[i] for i in recent_idx) / accel
        base_median = median(quote[i] for i in base_idx)
        floor = cfg["floors"]["baseline_quote_volume_per_bar"]
        ratio = recent / max(base_median, floor)
        ramp = cfg["ramps"]["volume_ratio"]
        score = 0.0 if ratio <= 0 else _ramp(math.log(ratio), math.log(ramp["lo"]), math.log(ramp["hi"]))
        components["volume_acceleration"] = _ok(
            {"ratio": ratio, "recent_mean_quote": recent, "baseline_median_quote": base_median,
             "baseline_floored": base_median < floor}, score)
        observation["data_quality"]["volume"] = "OK"
        rolling_quote = sum(quote[t - windows["rolling_hour_bars"] + 1:t + 1])
    # 2. ATR-normalised impulse ----------------------------------------------------
    if atr <= 0:
        components["price_impulse"] = _missing("atr_nonpositive")
    else:
        z = abs(move) / atr
        ramp = cfg["ramps"]["impulse_atr"]
        components["price_impulse"] = _ok(
            {"impulse_atr": z, "move": move, "atr_prior": atr,
             "reference_close": clean[anchor]["close"]}, _ramp(z, ramp["lo"], ramp["hi"]))
    # 3. taker-flow acceleration (directional) -------------------------------------
    tbq = _floats(clean, "taker_buy_quote")
    if direction is None:
        components["taker_flow_acceleration"] = _missing("direction_undefined")
    elif quote is None or tbq is None:
        components["taker_flow_acceleration"] = _missing("taker_fields_missing")
    else:
        def imbalance(indices) -> float | None:
            total = sum(quote[i] for i in indices)
            return None if total <= 0 else sign * sum(2 * tbq[i] - quote[i] for i in indices) / total
        recent_imb, base_imb = imbalance(recent_idx), imbalance(base_idx)
        if recent_imb is None or base_imb is None:
            components["taker_flow_acceleration"] = _missing("zero_quote_volume")
        else:
            delta = recent_imb - base_imb
            ramp = cfg["ramps"]["taker_accel"]
            components["taker_flow_acceleration"] = _ok(
                {"accel": delta, "recent_directional_imbalance": recent_imb,
                 "baseline_directional_imbalance": base_imb}, _ramp(delta, ramp["lo"], ramp["hi"]))
            observation["data_quality"]["taker_flow"] = "OK"
    # 4. OI acceleration -----------------------------------------------------------
    components["oi_acceleration"] = oi_component
    # 5. compression / breakout, and extension diagnostics -------------------------
    if direction is None or atr <= 0:
        components["compression_breakout"] = _missing("direction_or_atr_undefined")
    else:
        window = clean[anchor - comp_n + 1:anchor + 1]
        high, low = max(b["high"] for b in window), min(b["low"] for b in window)
        ratio = (high - low) / atr
        cr = cfg["ramps"]["compression_atr"]
        compression = min(1.0, max(0.0, (cr["zero_at"] - ratio) / (cr["zero_at"] - cr["full_at"])))
        level = high if direction == "long" else low
        distance = sign * (last["close"] - level) / atr
        breakout = min(1.0, max(0.0, distance / cfg["ramps"]["breakout_atr"]["full_at"]))
        components["compression_breakout"] = _ok(
            {"prior_range_atr": ratio, "compression_score": compression,
             "breakout_distance_atr": distance, "breakout_score": breakout,
             "breakout_level": level}, 0.5 * compression + 0.5 * breakout)
        run_up = sign * (last["close"] - clean[t - 12]["close"]) / atr
        beyond = 0
        for bar in reversed(clean):
            if sign * (bar["close"] - level) > 0:
                beyond += 1
            else:
                break
        late = cfg["late_entry"]
        if distance <= late["fresh_max_extension_atr"] and run_up <= late["fresh_max_run_up_60m_atr"]:
            risk = "FRESH"
        elif distance <= late["extended_max_extension_atr"] and run_up <= late["extended_max_run_up_60m_atr"]:
            risk = "EXTENDED"
        else:
            risk = "MATURE"
        observation["extension"] = {
            "atr_prior": atr, "breakout_level": level, "extension_atr": distance,
            "run_up_60m_atr": run_up,
            "run_up_60m_pct": sign * (last["close"] / clean[t - 12]["close"] - 1.0),
            "bars_beyond_level": beyond, "late_entry_risk": risk,
            "note": "detection is not permission to chase a mature move",
        }
        observation["diagnostics"].append(f"late_entry_risk:{risk}")

    total = available = 0.0
    missing: list[str] = []
    for name in COMPONENTS:
        comp = components[name]
        comp["weight"] = weights[name]
        if comp["state"] == "OK":
            comp["contribution"] = weights[name] * comp["score"]
            total += comp["contribution"]
            available += weights[name]
        else:
            missing.append(name)
            observation["diagnostics"].append(f"component_missing:{name}")
    observation.update(components=components, missing_components=missing, total_score=total,
                       available_weight=available, missing_weight=1.0 - available,
                       score_upper_bound=total + (1.0 - available))

    # liquidity divergence: normal 30d failed while current activity passed --------
    vol = components["volume_acceleration"]
    div = observation["liquidity_divergence"]
    div["rolling_1h_quote"] = rolling_quote
    if hourly_row is not None:
        median_30d = hourly_row.get("liquidity_median_daily_quote_30d")
        threshold = cfg["liquidity_divergence"]["normal_min_median_daily_quote_30d"]
        failed = hourly_row.get("liquidity_eligible") is False or (
            _num(median_30d) and median_30d < threshold)
        div.update(normal_30d_failed=bool(failed),
                   median_daily_quote_30d=median_30d if _num(median_30d) else None,
                   normal_threshold=threshold,
                   liquidity_eligible_flag=hourly_row.get("liquidity_eligible"),
                   coverage_7d=hourly_row.get("liquidity_coverage_7d"),
                   history_continuous_30d=hourly_row.get("liquidity_history_continuous_30d"))
    if vol["state"] == "OK" and rolling_quote is not None:
        params = cfg["liquidity_divergence"]
        div["current_liquidity_accel_passed"] = bool(
            vol["score"] >= params["current_min_volume_score"]
            and rolling_quote >= params["current_min_rolling_1h_quote"])
    if div["normal_30d_failed"] is not None and div["current_liquidity_accel_passed"] is not None:
        div["divergence"] = bool(div["normal_30d_failed"] and div["current_liquidity_accel_passed"])
        if div["divergence"]:
            observation["diagnostics"].append("normal_liquidity_failed_current_accel_passed")

    scored = total >= cfg["trigger_threshold"]
    if scored and eligibility["state"] == "ELIGIBLE":
        observation["trigger_status"], observation["rejection_reasons"] = "TRIGGERED", []
    elif scored:
        observation["trigger_status"] = "TRIGGERED_INELIGIBLE"
        observation["rejection_reasons"] = list(eligibility["reasons"])
    else:
        observation["trigger_status"] = "NOT_TRIGGERED"
        observation["rejection_reasons"] = ["score_below_threshold"] + list(eligibility["reasons"])
    return observation


# --------------------------------------------------------------------------- forward
def horizon_label(horizon_ms: int) -> str:
    if horizon_ms % 3_600_000 == 0:
        return f"{horizon_ms // 3_600_000}h"
    return f"{horizon_ms // 60_000}m"


def compute_forward_outcome(observation: Mapping[str, Any], bars: Sequence[Mapping[str, Any]],
                            *, horizon_ms: int, known_at_ms: int,
                            retest_tolerance_atr: float) -> dict[str, Any] | None:
    """MFE/MAE/return over closed 5m bars in (decision, decision + horizon].

    Returns ``None`` until every bar of the window is closed, contiguous and
    already known at ``known_at_ms``; a partial window is never reported.
    """
    direction = observation.get("direction")
    extension = observation.get("extension") or {}
    ref, atr, level = observation.get("reference_price"), extension.get("atr_prior"), extension.get("breakout_level")
    if direction not in ("long", "short") or not (_num(ref) and _num(atr) and _num(level)) or atr <= 0:
        return None
    decision = int(observation["decision_time"])
    needed = horizon_ms // FIVE_MINUTES_MS
    window: dict[int, Mapping[str, Any]] = {}
    for bar in bars:
        try:
            open_time, close_time = int(bar["open_time"]), int(bar["close_time"])
        except (KeyError, TypeError, ValueError):
            continue
        if (bar.get("closed") is True and open_time > decision
                and close_time <= decision + horizon_ms and close_time <= known_at_ms):
            window[open_time] = bar
    expected = [decision + 1 + i * FIVE_MINUTES_MS for i in range(needed)]
    if any(key not in window for key in expected):
        return None
    rows = [window[key] for key in expected]
    sign = 1 if direction == "long" else -1
    highs, lows = [float(r["high"]) for r in rows], [float(r["low"]) for r in rows]
    last_close = float(rows[-1]["close"])
    if sign > 0:
        mfe, mae = max(highs) / ref - 1.0, min(lows) / ref - 1.0
        mfe_atr, mae_atr = (max(highs) - ref) / atr, (min(lows) - ref) / atr
    else:
        mfe, mae = 1.0 - min(lows) / ref, -(max(highs) / ref - 1.0)
        mfe_atr, mae_atr = (ref - min(lows)) / atr, -(max(highs) - ref) / atr
    tolerance = retest_tolerance_atr * atr
    retest_at = resume_at = None
    for i, row in enumerate(rows):
        touched = float(row["low"]) <= level + tolerance if sign > 0 else float(row["high"]) >= level - tolerance
        if touched:
            retest_at, retest_row = int(row["open_time"]), row
            for later in rows[i + 1:]:
                resumed = (float(later["close"]) > float(retest_row["high"]) if sign > 0
                           else float(later["close"]) < float(retest_row["low"]))
                if resumed:
                    resume_at = int(later["open_time"])
                    break
            break
    return {
        "schema_version": OUTCOME_SCHEMA,
        "outcome_id": f"{observation['observation_id']}:{horizon_ms}",
        "observation_id": observation["observation_id"], "symbol": observation["symbol"],
        "runtime_authority": "NONE", "execution_authority": "NONE",
        "economic_validation": "NONE",
        "state": "MATURED", "horizon_ms": horizon_ms, "horizon_label": horizon_label(horizon_ms),
        "direction": direction, "decision_time": decision, "knowledge_cutoff_ms": known_at_ms,
        "reference_price": ref, "atr_prior": atr, "breakout_level": level,
        "bars_used": len(rows), "window_close_time": int(rows[-1]["close_time"]),
        "close_price": last_close, "forward_return": sign * (last_close / ref - 1.0),
        "mfe": mfe, "mae": mae, "mfe_atr": mfe_atr, "mae_atr": mae_atr,
        "retest_observed": retest_at is not None, "retest_bar_open_time": retest_at,
        "resume_observed": resume_at is not None, "resume_bar_open_time": resume_at,
    }

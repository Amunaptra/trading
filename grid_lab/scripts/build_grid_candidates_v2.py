#!/usr/bin/env python3
"""Grid Lab candidate V2 shadow builder.

Uses ws_collector's intentionally demo-backed universe and market data plus
canonical ownership snapshots. Binance live validation belongs to admission and
tracking; this builder writes only its bounded read-model and has no order authority.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/srv/ai-server/trading")
LAB = ROOT / "grid_lab"
CONFIG_PATH = LAB / "config" / "grid_candidates_v2.json"
OUT_PATH = LAB / "runtime" / "grid_candidates_v2.json"

FORECAST_SIGNALS = ROOT / "signal_layer" / "runtime" / "forecast_signals.json"
LATEST_SIGNALS = ROOT / "signal_layer" / "runtime" / "latest_signals.json"
TRADEABLE_PLANS = ROOT / "signal_layer" / "runtime" / "tradeable_plans.json"
POSITIONS_STATE = ROOT / "execution_layer_v4" / "runtime" / "positions_state.json"
LLM_MIRROR_QUEUE = ROOT / "execution_layer_v4" / "runtime" / "llm_v4_mirror_queue.json"
SENTIMENT = ROOT / "research_lab" / "reports" / "market_sentiment_advice.json"
BREADTH = ROOT / "research_lab" / "reports" / "market_breadth_summary.json"
REGIME = ROOT / "research_lab" / "reports" / "meta_regime_forecast.json"
UNIVERSE = ROOT / "ws_collector" / "runtime" / "last_good_universe.json"
EXCHANGE_INFO = ROOT / "execution_layer_v4" / "runtime" / "exchange_info.json"


def utc_iso(timestamp: float | None = None) -> str:
    return datetime.fromtimestamp(timestamp or time.time(), timezone.utc).isoformat()


def finite(value: Any, default: float | None = None) -> float | None:
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def parse_time(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def read_json(path: Path) -> tuple[Any, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except Exception as exc:
        return None, f"{type(exc).__name__}:{exc}"


def document_time(document: Any, path: Path) -> tuple[float | None, str]:
    if isinstance(document, dict):
        for key in ("updated_at", "generated_at", "last_dt", "_v4_cached_at"):
            parsed = parse_time(document.get(key))
            if parsed is not None:
                return parsed, key
    try:
        return path.stat().st_mtime, "file_mtime_fallback"
    except OSError:
        return None, "missing"


def load_source(path: Path, max_age: float, now: float) -> tuple[Any, dict[str, Any]]:
    document, error = read_json(path)
    observed_at, timestamp_source = document_time(document, path)
    age = max(0.0, now - observed_at) if observed_at is not None else None
    if error:
        status = "error"
    elif age is None:
        status = "missing_timestamp"
    elif age > max_age:
        status = "stale"
    elif timestamp_source == "file_mtime_fallback":
        status = "usable_degraded_timestamp"
    else:
        status = "ok"
    return document, {
        "status": status,
        "path": str(path),
        "age_seconds": round(age, 1) if age is not None else None,
        "timestamp_source": timestamp_source,
        "error": error,
    }


class JsonClient:
    def __init__(self, timeout: float, retries: int):
        self.timeout = timeout
        self.retries = retries

    def json(self, url: str) -> Any:
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                request = urllib.request.Request(url, headers={"User-Agent": "grid-lab-candidate-v2/2"})
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    return json.loads(response.read().decode("utf-8"))
            except Exception as exc:
                last_error = exc
                if attempt < self.retries:
                    time.sleep(0.25 * (attempt + 1))
        raise RuntimeError(f"collector_api_failed:{url}:{last_error}")


def atr_pct(bars: list[dict[str, float]], period: int) -> float | None:
    if len(bars) < period + 1:
        return None
    values: list[float] = []
    previous = bars[-period - 1]["close"]
    for bar in bars[-period:]:
        values.append(max(bar["high"] - bar["low"], abs(bar["high"] - previous), abs(bar["low"] - previous)))
        previous = bar["close"]
    return sum(values) / period / bars[-1]["close"] * 100.0


def range_metrics(bars: list[dict[str, float]], count: int) -> dict[str, float]:
    window = bars[-count:]
    low = min(row["low"] for row in window)
    high = max(row["high"] for row in window)
    close = window[-1]["close"]
    return {
        "low": low,
        "high": high,
        "close": close,
        "width_pct": (high - low) / close * 100.0,
        "position": (close - low) / (high - low) if high > low else 0.5,
    }


def slope_pct(bars: list[dict[str, float]], count: int) -> float:
    window = bars[-count:]
    return (window[-1]["close"] / window[0]["close"] - 1.0) * 100.0


def breakout_state(bars: list[dict[str, float]], lookback: int) -> str:
    if len(bars) < lookback + 1:
        return "unknown"
    previous = bars[-lookback - 1:-1]
    close = bars[-1]["close"]
    if close > max(row["high"] for row in previous):
        return "up"
    if close < min(row["low"] for row in previous):
        return "down"
    return "none"


def chronos_state(symbol: str, forecasts: dict[str, Any]) -> tuple[str, str, str | None]:
    best = ("unknown", "none", None)
    rank = {"strong_agreement": 4, "agreement": 3, "soft_agreement": 2, "partial": 1}
    for key, row in forecasts.items():
        if not isinstance(row, dict) or not key.startswith(symbol + "|"):
            continue
        consensus = row.get("consensus") if isinstance(row.get("consensus"), dict) else {}
        state = str(consensus.get("state") or "unknown")
        if rank.get(state, 0) > rank.get(best[0], 0):
            best = (state, str(consensus.get("direction") or "none"), key.split("|", 1)[1])
    return best


def signal_evidence(latest: dict[str, Any]) -> tuple[dict[str, dict[str, int]], dict[str, list[str]]]:
    density: dict[str, dict[str, int]] = {}
    breakouts: dict[str, list[str]] = {}
    seen: set[tuple[str, str, str, str]] = set()
    for row in latest.get("signals") or []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "").upper()
        side = str(row.get("side") or "").lower()
        timeframe = str(row.get("timeframe") or "unknown")
        engine = str(row.get("engine") or "unknown")
        key = (symbol, side, timeframe, engine)
        if symbol and side in {"long", "short"} and key not in seen:
            seen.add(key)
            density.setdefault(symbol, {"long": 0, "short": 0})[side] += 1
        features = row.get("features") if isinstance(row.get("features"), dict) else {}
        flags: list[str] = []
        if features.get("breakout_up20"):
            flags.append(f"{timeframe}_up20")
        if features.get("breakout_down20"):
            flags.append(f"{timeframe}_down20")
        nested = features.get("bias_1h") if isinstance(features.get("bias_1h"), dict) else {}
        if nested.get("breakout_up20"):
            flags.append("1h_up20")
        if nested.get("breakout_down20"):
            flags.append("1h_down20")
        if flags:
            breakouts.setdefault(symbol, []).extend(flags)
    return density, breakouts


def blocked_symbols(positions: Any, plans: Any, queue: Any) -> dict[str, list[str]]:
    blocked: dict[str, list[str]] = {}

    def add(symbol: Any, reason: str) -> None:
        value = str(symbol or "").upper()
        if value:
            blocked.setdefault(value, []).append(reason)

    for row in (positions or {}).get("positions") or []:
        if isinstance(row, dict) and row.get("position_open"):
            add(row.get("symbol"), "v4_open_position")
    rows = (plans or {}).get("plans") if isinstance(plans, dict) else plans
    for row in rows or []:
        if isinstance(row, dict) and row.get("tradeable") is True:
            add(row.get("symbol"), "signal_tradeable_plan")
    queue_rows = []
    if isinstance(queue, dict):
        queue_rows = queue.get("tradeable_plans") or queue.get("plans") or []
    for row in queue_rows:
        if isinstance(row, dict) and row.get("tradeable") is True:
            add(row.get("symbol"), "llm_tradeable_plan")
    return blocked


def parse_exchange_rules(document: dict[str, Any]) -> dict[str, dict[str, float]]:
    result: dict[str, dict[str, float]] = {}
    for row in document.get("symbols") or []:
        if row.get("status") != "TRADING" or row.get("contractType") != "PERPETUAL":
            continue
        filters = {item.get("filterType"): item for item in row.get("filters") or []}
        price = filters.get("PRICE_FILTER") or {}
        lot = filters.get("LOT_SIZE") or {}
        notional = filters.get("MIN_NOTIONAL") or {}
        result[str(row.get("symbol") or "").upper()] = {
            "tick_size": finite(price.get("tickSize"), 0.0) or 0.0,
            "quantity_step": finite(lot.get("stepSize"), 0.0) or 0.0,
            "min_quantity": finite(lot.get("minQty"), 0.0) or 0.0,
            "min_notional": finite(notional.get("notional"), 0.0) or 0.0,
        }
    return result


def collector_bars(client: JsonClient, base: str, symbol: str, timeframe: str, limit: int) -> list[dict[str, float]]:
    query = urllib.parse.urlencode({"symbol": symbol, "timeframe": timeframe, "limit": limit + 2})
    document = client.json(f"{base}/ws-collector/bars?{query}")
    rows = document.get("bars") if isinstance(document, dict) else []
    result = []
    for row in rows:
        if not isinstance(row, dict) or row.get("closed") is not True:
            continue
        result.append({
            "open_time": int(row["open_time"]),
            "close_time": int(row["close_time"]),
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
            "volume": float(row["volume"]),
            "source": str(row.get("source") or "unknown"),
        })
    return result[-limit:]


def collector_execution_proxy(book: dict[str, Any], mark: float, notional: float, spread_bps: float) -> dict[str, float]:
    bid_notional = (finite(book.get("best_bid"), 0.0) or 0.0) * (finite(book.get("best_bid_qty"), 0.0) or 0.0)
    ask_notional = (finite(book.get("best_ask"), 0.0) or 0.0) * (finite(book.get("best_ask_qty"), 0.0) or 0.0)
    minimum = min(bid_notional, ask_notional)
    return {
        "bid_top_book_notional_usdt": round(bid_notional, 2),
        "ask_top_book_notional_usdt": round(ask_notional, 2),
        "minimum_top_book_notional_usdt": round(minimum, 2),
        "top_book_capacity_multiple": round(minimum / notional, 4) if notional > 0 else 0.0,
        "half_spread_slippage_proxy_bps": round(spread_bps / 2.0, 4),
    }


def leverage_for_atr(config: dict[str, Any], atr: float) -> int:
    for upper, leverage in config["leverage_atr_bands"]:
        if atr <= float(upper):
            return int(leverage)
    return 1


def quantize_down(value: float, step: float) -> float:
    if step <= 0:
        return value
    return math.floor(value / step + 1e-12) * step


def plan_grid(config: dict[str, Any], rules: dict[str, float], metrics: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    leverage = leverage_for_atr(config, metrics["atr_pct"])
    floor = max(float(config["per_level_floor_usdt"]), rules["min_notional"] * float(config["exchange_min_notional_buffer"]))
    min_intervals = int(config["grid_count_min"])
    allowed_margins = sorted({
        float(value) for value in config["margin_budget_options_usdt"]
        if 0 < float(value) <= float(config["margin_budget_max_usdt"])
    })
    margin = next((value for value in allowed_margins if int(value * leverage / floor) >= min_intervals + 1), None)
    if margin is None:
        return None, "capital_budget_below_exchange_grid_min"
    notional = margin * leverage
    max_levels = int(notional / floor)
    if max_levels < min_intervals + 1:
        return None, "capital_budget_below_exchange_grid_min"
    spacing_target = max(float(config["spacing_atr_mult"]) * metrics["atr_pct"], float(config["spacing_pct_min"]))
    natural_intervals = max(1, int(metrics["range_1h"]["width_pct"] / spacing_target))
    intervals = min(int(config["grid_count_max"]), max_levels - 1, natural_intervals)
    if intervals < min_intervals:
        return None, "capital_budget_below_grid_count_min"
    low = metrics["range_1h"]["low"]
    high = metrics["range_1h"]["high"]
    geometric = metrics["range_1h"]["width_pct"] >= float(config["geometric_min_width_pct"])
    if geometric:
        ratio = (high / low) ** (1.0 / intervals)
        levels = [low * ratio ** index for index in range(intervals + 1)]
    else:
        step = (high - low) / intervals
        levels = [low + step * index for index in range(intervals + 1)]
    levels = sorted({quantize_down(level, rules["tick_size"]) for level in levels if level > 0})
    if len(levels) < min_intervals + 1:
        return None, "price_tick_collapsed_grid_levels"
    per_level = notional / len(levels)
    if per_level + 1e-9 < floor:
        return None, "per_level_notional_invariant_failed"
    order_contracts = []
    for level in levels:
        quantity = quantize_down(per_level / level, rules["quantity_step"])
        actual_notional = quantity * level
        if quantity <= 0 or quantity < rules["min_quantity"] or actual_notional < rules["min_notional"]:
            return None, "symbol_rule_quantization_failed"
        order_contracts.append({
            "price": round(level, 10),
            "quantity": round(quantity, 12),
            "actual_notional_usdt": round(actual_notional, 6),
        })
    atr_fraction = metrics["atr_pct"] / 100.0
    stop_lower = low * (1.0 - float(config["stop_atr_buffer_mult"]) * atr_fraction)
    stop_upper = high * (1.0 + float(config["stop_atr_buffer_mult"]) * atr_fraction)
    last = metrics["last_price"]
    loss_down = sum(per_level * (level - stop_lower) / level for level in levels if level < last)
    loss_up = sum(per_level * (stop_upper - level) / level for level in levels if level > last)
    gross_step = metrics["range_1h"]["width_pct"] / intervals
    maker_round_trip_pct = float(config["maker_fee_rate"]) * 2.0 * 100.0
    adverse_pct = metrics["spread_bps"] * float(config["adverse_selection_spread_fraction"]) / 100.0
    expected_net = gross_step - maker_round_trip_pct - adverse_pct
    expected_step_usdt = per_level * expected_net / 100.0
    return {
        "advice_version": "grid_advice_v2_shadow",
        "step_type": "geometric" if geometric else "arithmetic",
        "grid_count": intervals,
        "level_count": len(levels),
        "grid_lower": round(low, 10),
        "grid_upper": round(high, 10),
        "grid_levels": [round(level, 10) for level in levels],
        "gross_spacing_pct": round(gross_step, 4),
        "maker_round_trip_fee_pct": round(maker_round_trip_pct, 4),
        "adverse_selection_proxy_pct": round(adverse_pct, 4),
        "expected_net_step_pct": round(expected_net, 4),
        "expected_net_per_roundtrip_usdt": round(expected_step_usdt, 4),
        "roundtrips_for_1_5_usdt": math.ceil(1.5 / expected_step_usdt) if expected_step_usdt > 0 else None,
        "margin_budget_usdt": margin,
        "suggested_leverage": leverage,
        "suggested_notional_usdt": round(notional, 2),
        "per_level_notional_usdt": round(per_level, 4),
        "represented_level_notional_usdt": round(per_level * len(levels), 2),
        "quantized_order_notional_total_usdt": round(sum(row["actual_notional_usdt"] for row in order_contracts), 4),
        "quantized_level_contracts": order_contracts,
        "exchange_min_notional_usdt": rules["min_notional"],
        "stop_lower": round(stop_lower, 10),
        "stop_upper": round(stop_upper, 10),
        "nearest_stop_distance_pct": round(min((last - stop_lower) / last, (stop_upper - last) / last) * 100.0, 4),
        "estimated_max_loss_usdt": round(max(loss_down, loss_up), 4),
        "execution_note": "shadow advice only; no exchange order authority",
    }, None


def score_candidate(config: dict[str, Any], metrics: dict[str, Any], advice: dict[str, Any]) -> dict[str, float]:
    p15 = metrics["range_15m"]["position"]
    p1h = metrics["range_1h"]["position"]
    centrality = max(0.0, 1.0 - (abs(p15 - 0.5) + abs(p1h - 0.5)))
    alignment = max(0.0, 1.0 - abs(p15 - p1h) * 2.0)
    width_quality = min(1.0, metrics["range_1h"]["width_pct"] / 12.0)
    momentum_quality = max(0.0, 1.0 - max(
        abs(metrics["slope_15m_pct"]) / float(config["momentum_15m_max_abs_slope_pct"]),
        abs(metrics["slope_1h_pct"]) / float(config["momentum_1h_max_abs_slope_pct"]),
    ))
    range_fit = 0.45 * centrality + 0.25 * alignment + 0.15 * width_quality + 0.15 * momentum_quality

    spread_quality = max(0.0, 1.0 - metrics["spread_bps"] / float(config["spread_max_bps"]))
    volume_ratio = metrics["quote_volume_24h_usdt"] / float(config["quote_volume_24h_min_usdt"])
    liquidity_quality = min(1.0, math.log10(max(1.0, volume_ratio)) + 0.5)
    capacity_quality = min(1.0, metrics["execution_proxy"]["top_book_capacity_multiple"])
    slippage_quality = max(0.0, 1.0 - metrics["execution_proxy"]["half_spread_slippage_proxy_bps"] / float(config["forced_exit_slippage_max_bps"]))
    execution_quality = 0.35 * spread_quality + 0.30 * liquidity_quality + 0.20 * capacity_quality + 0.15 * slippage_quality

    net_quality = min(1.0, max(0.0, advice["expected_net_step_pct"] / 1.5))
    loss_ratio = advice["estimated_max_loss_usdt"] / max(advice["margin_budget_usdt"], 0.01)
    loss_quality = max(0.0, 1.0 - loss_ratio)
    expectancy_quality = 0.65 * net_quality + 0.35 * loss_quality
    opportunity = 0.45 * range_fit + 0.35 * execution_quality + 0.20 * expectancy_quality
    return {
        "range_fit_score": round(range_fit, 4),
        "execution_quality_score": round(execution_quality, 4),
        "expectancy_quality_score": round(expectancy_quality, 4),
        "opportunity_score": round(opportunity, 4),
    }


def blocked_row(symbol: str, reason: str, status: str = "blocked", evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "symbol": symbol,
        "grid_eligible": False,
        "status": status,
        "reason": reason,
        "grid_mode": "blocked",
        "scores": None,
        "advice": None,
        "evidence": evidence or {},
    }


def evaluate_symbol(
    symbol: str,
    config: dict[str, Any],
    bars: dict[str, list[dict[str, float]]],
    rules: dict[str, float] | None,
    book: dict[str, Any] | None,
    forecasts: dict[str, Any],
    density: dict[str, dict[str, int]],
    signal_breakouts: dict[str, list[str]],
    ownership_blocks: dict[str, list[str]],
) -> dict[str, Any]:
    if symbol in ownership_blocks:
        return blocked_row(symbol, "trend_engine_active_position_or_plan", evidence={"ownership_blocks": ownership_blocks[symbol]})
    if rules is None:
        return blocked_row(symbol, "missing_exchange_rules", "insufficient_evidence")
    if book is None:
        return blocked_row(symbol, "missing_collector_quote", "insufficient_evidence")
    bid = finite(book.get("best_bid"))
    ask = finite(book.get("best_ask"))
    if not bid or not ask or ask < bid:
        return blocked_row(symbol, "invalid_collector_quote", "insufficient_evidence")
    mark = (bid + ask) / 2.0
    required = {"15m": int(config["range_bars_15m"]), "1h": int(config["range_bars_1h"]), "4h": int(config["trend_bars_4h"])}
    for timeframe, count in required.items():
        if len(bars.get(timeframe) or []) < count:
            return blocked_row(symbol, f"insufficient_collector_{timeframe}_bars", "insufficient_evidence")
    c_state, c_direction, c_timeframe = chronos_state(symbol, forecasts)
    if c_state == "strong_agreement":
        return blocked_row(symbol, f"chronos_strong_direction_{c_direction}", evidence={"chronos_timeframe": c_timeframe})
    if signal_breakouts.get(symbol):
        return blocked_row(symbol, "signal_breakout_active", evidence={"breakout_flags": sorted(set(signal_breakouts[symbol]))})

    bars_15m, bars_1h, bars_4h = bars["15m"], bars["1h"], bars["4h"]
    atr = atr_pct(bars_1h, int(config["atr_period"]))
    if atr is None:
        return blocked_row(symbol, "atr_unavailable", "insufficient_evidence")
    if atr < float(config["atr_pct_min"]):
        return blocked_row(symbol, "atr_too_low", evidence={"atr_pct": round(atr, 4)})
    if atr > float(config["atr_pct_max"]):
        return blocked_row(symbol, "atr_explosive", evidence={"atr_pct": round(atr, 4)})
    range_15m = range_metrics(bars_15m, int(config["range_bars_15m"]))
    range_1h = range_metrics(bars_1h, int(config["range_bars_1h"]))
    for range_row in (range_15m, range_1h):
        range_row["last_closed_price"] = range_row["close"]
        range_row["close"] = mark
        range_row["width_pct"] = (range_row["high"] - range_row["low"]) / mark * 100.0
        range_row["position"] = (mark - range_row["low"]) / (range_row["high"] - range_row["low"]) if range_row["high"] > range_row["low"] else 0.5
    if range_15m["width_pct"] < float(config["range_width_15m_min_pct"]):
        return blocked_row(symbol, "range_15m_too_narrow", evidence={"width_pct": round(range_15m["width_pct"], 4)})
    if range_1h["width_pct"] < float(config["range_width_1h_min_pct"]):
        return blocked_row(symbol, "range_1h_too_narrow", evidence={"width_pct": round(range_1h["width_pct"], 4)})
    low_pos, high_pos = [float(value) for value in config["range_position_band"]]
    if not low_pos <= range_15m["position"] <= high_pos:
        return blocked_row(symbol, "near_15m_range_edge", evidence={"position": round(range_15m["position"], 4)})
    if not low_pos <= range_1h["position"] <= high_pos:
        return blocked_row(symbol, "near_1h_range_edge", evidence={"position": round(range_1h["position"], 4)})
    breakout_15m = breakout_state(bars_15m, int(config["breakout_lookback"]))
    breakout_1h = breakout_state(bars_1h, int(config["breakout_lookback"]))
    if breakout_15m != "none" or breakout_1h != "none":
        return blocked_row(symbol, "collector_price_breakout", evidence={"breakout_15m": breakout_15m, "breakout_1h": breakout_1h})
    trend_4h = abs((bars_4h[-1]["close"] / bars_4h[0]["close"] - 1.0) * 100.0)
    if trend_4h >= float(config["trend_4h_max_abs_change_pct"]):
        return blocked_row(symbol, "strong_4h_trend", evidence={"change_pct": round(trend_4h, 4)})
    slope_15m = slope_pct(bars_15m, 8)
    slope_1h = slope_pct(bars_1h, 6)
    if abs(slope_15m) >= float(config["momentum_15m_max_abs_slope_pct"]):
        return blocked_row(symbol, "directional_15m_momentum", evidence={"slope_pct": round(slope_15m, 4)})
    if abs(slope_1h) >= float(config["momentum_1h_max_abs_slope_pct"]):
        return blocked_row(symbol, "directional_1h_momentum", evidence={"slope_pct": round(slope_1h, 4)})
    dens = density.get(symbol, {"long": 0, "short": 0})
    if abs(dens["long"] - dens["short"]) >= int(config["signal_density_block_threshold"]):
        return blocked_row(symbol, "one_sided_signal_density", evidence={"signal_density": dens})
    spread_bps = (ask - bid) / mark * 10000.0
    if spread_bps > float(config["spread_max_bps"]):
        return blocked_row(symbol, "spread_too_wide", evidence={"spread_bps": round(spread_bps, 4)})
    quote_volume = sum(row["close"] * row["volume"] for row in bars_1h[-24:])
    if quote_volume < float(config["quote_volume_24h_min_usdt"]):
        return blocked_row(symbol, "insufficient_24h_liquidity", evidence={"quote_volume_24h_usdt": round(quote_volume, 2)})

    metrics = {
        "last_price": mark,
        "atr_pct": atr,
        "range_15m": range_15m,
        "range_1h": range_1h,
        "trend_4h_abs_change_pct": trend_4h,
        "slope_15m_pct": slope_15m,
        "slope_1h_pct": slope_1h,
        "spread_bps": spread_bps,
        "quote_volume_24h_usdt": quote_volume,
        "funding_precheck_status": "pending_binance_live_admission",
        "chronos": {"state": c_state, "direction": c_direction, "timeframe": c_timeframe},
        "signal_density": dens,
    }
    advice, plan_error = plan_grid(config, rules, metrics)
    if plan_error:
        return blocked_row(symbol, plan_error, evidence={
            "atr_pct": round(atr, 4),
            "margin_budget_options_usdt": config["margin_budget_options_usdt"],
            "margin_budget_max_usdt": config["margin_budget_max_usdt"],
            "suggested_leverage": leverage_for_atr(config, atr),
            "exchange_min_notional_usdt": rules["min_notional"],
        })
    assert advice is not None
    if advice["expected_net_step_pct"] < float(config["expected_net_step_min_pct"]):
        return blocked_row(symbol, "net_step_expectancy_too_low", evidence={"expected_net_step_pct": advice["expected_net_step_pct"]})
    metrics["execution_proxy"] = collector_execution_proxy(book, mark, advice["suggested_notional_usdt"], spread_bps)
    required_capacity = float(config["top_book_notional_multiple_min"])
    if metrics["execution_proxy"]["top_book_capacity_multiple"] < required_capacity:
        return blocked_row(symbol, "collector_top_book_capacity_insufficient", evidence={
            "execution_proxy": metrics["execution_proxy"],
            "required_capacity_multiple": required_capacity,
        })
    if metrics["execution_proxy"]["half_spread_slippage_proxy_bps"] > float(config["forced_exit_slippage_max_bps"]):
        return blocked_row(symbol, "collector_slippage_proxy_too_high", evidence={"execution_proxy": metrics["execution_proxy"]})
    scores = score_candidate(config, metrics, advice)
    return {
        "symbol": symbol,
        "grid_eligible": True,
        "status": "eligible",
        "reason": "collector_evaluation_ok_live_admission_pending",
        "grid_mode": "neutral",
        "scores": scores,
        "advice": advice,
        "evidence": {
            "evaluation_environment": "collector_futures_demo",
            "tracking_environment": "binance_futures_live",
            "live_admission_required": True,
            "collector_quote_source": str(book.get("source") or "unknown"),
            "current_book_mid_price": round(mark, 10),
            "last_closed_1h_price": round(bars_1h[-1]["close"], 10),
            "last_closed_bar_times": {
                "15m": utc_iso(bars_15m[-1]["close_time"] / 1000.0),
                "1h": utc_iso(bars_1h[-1]["close_time"] / 1000.0),
                "4h": utc_iso(bars_4h[-1]["close_time"] / 1000.0),
            },
            "atr_pct": round(atr, 4),
            "range_15m": {key: round(value, 6) for key, value in range_15m.items()},
            "range_1h": {key: round(value, 6) for key, value in range_1h.items()},
            "trend_4h_abs_change_pct": round(trend_4h, 4),
            "slope_15m_pct": round(slope_15m, 4),
            "slope_1h_pct": round(slope_1h, 4),
            "breakout_15m": breakout_15m,
            "breakout_1h": breakout_1h,
            "spread_bps": round(spread_bps, 4),
            "quote_volume_24h_usdt": round(quote_volume, 2),
            "funding_precheck_status": metrics["funding_precheck_status"],
            "execution_proxy": metrics["execution_proxy"],
            "execution_proxy_note": "Collector top-of-book capacity and half-spread proxy; real depth, funding and slippage require Binance live admission.",
            "chronos": metrics["chronos"],
            "signal_density": dens,
            "exchange_rules": rules,
        },
    }


def config_hash(config: dict[str, Any]) -> str:
    encoded = json.dumps(config, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def main() -> int:
    started = time.time()
    now = time.time()
    config_doc, config_error = read_json(CONFIG_PATH)
    if config_error or not isinstance(config_doc, dict):
        raise SystemExit(f"invalid config: {config_error}")
    config = config_doc
    client = JsonClient(float(config["http_timeout_seconds"]), int(config["http_retries"]))
    ages = config["source_max_age_seconds"]
    sources: dict[str, Any] = {}
    quality: dict[str, Any] = {}
    for name, path in {
        "universe": UNIVERSE,
        "forecast": FORECAST_SIGNALS,
        "latest_signals": LATEST_SIGNALS,
        "positions": POSITIONS_STATE,
        "tradeable_plans": TRADEABLE_PLANS,
        "llm_queue": LLM_MIRROR_QUEUE,
        "sentiment": SENTIMENT,
        "breadth": BREADTH,
        "regime": REGIME,
        "exchange_info": Path(str(config.get("exchange_info_path") or EXCHANGE_INFO)),
    }.items():
        sources[name], quality[name] = load_source(path, float(ages[name]), now)

    required_fresh = ("universe", "forecast", "latest_signals", "positions", "tradeable_plans", "llm_queue", "sentiment", "exchange_info")
    required_faults = [name for name in required_fresh if quality[name]["status"] != "ok"]
    symbols_doc = sources["universe"] if isinstance(sources["universe"], dict) else {}
    symbols = [str(value).upper() for value in symbols_doc.get("selected_symbols") or []][:int(config["max_symbols_evaluated"])]
    if not symbols:
        required_faults.append("empty_universe")

    base = str(config["collector_base_url"]).rstrip("/")
    rules = parse_exchange_rules(sources.get("exchange_info") or {})
    try:
        quote_document = client.json(base + "/ws-collector/quotes")
        quote_envelope = quote_document.get("quotes") if isinstance(quote_document, dict) else {}
        books = quote_envelope.get("quotes") if isinstance(quote_envelope, dict) else {}
        books = books if isinstance(books, dict) else {}
        source_counts = Counter(str(row.get("source") or "unknown") for row in books.values() if isinstance(row, dict))
        quote_status = "ok" if source_counts and set(source_counts) == {"demo_rest_book_ticker"} else "partial_degraded"
        quality["collector_quotes"] = {
            "status": quote_status,
            "source": base + "/ws-collector/quotes",
            "quote_count": len(books),
            "source_counts": dict(source_counts),
            "error": None,
        }
    except Exception as exc:
        books = {}
        quality["collector_quotes"] = {"status": "error", "source": base + "/ws-collector/quotes", "error": str(exc)}
        required_faults.append("collector_quotes")
    forecasts_doc = sources["forecast"] if isinstance(sources["forecast"], dict) else {}
    forecasts = forecasts_doc.get("forecasts") if isinstance(forecasts_doc.get("forecasts"), dict) else {}
    latest = sources["latest_signals"] if isinstance(sources["latest_signals"], dict) else {}
    density, signal_breakouts = signal_evidence(latest)
    ownership = blocked_symbols(sources["positions"], sources["tradeable_plans"], sources["llm_queue"])

    sentiment = sources["sentiment"] if isinstance(sources["sentiment"], dict) else {}
    breadth = sources["breadth"] if isinstance(sources["breadth"], dict) else {}
    regime = sources["regime"] if isinstance(sources["regime"], dict) else {}
    sentiment_market = sentiment.get("binance_futures_24h") if isinstance(sentiment.get("binance_futures_24h"), dict) else {}
    positive = finite(sentiment_market.get("positive_pct"), 0.0) or 0.0
    negative = finite(sentiment_market.get("negative_pct"), 0.0) or 0.0
    global_kill = None
    if max(positive, negative) >= float(config["global_extreme_breadth_pct"]):
        global_kill = "global_extreme_market_breadth"
    if breadth.get("risk_flags"):
        global_kill = "global_breadth_risk_flag"

    bars_by_symbol: dict[str, dict[str, list[dict[str, float]]]] = {symbol: {} for symbol in symbols}
    bar_errors: dict[str, str] = {}
    requests = []
    with ThreadPoolExecutor(max_workers=int(config["bar_workers"])) as executor:
        for symbol in symbols:
            for timeframe, count in (("15m", int(config["range_bars_15m"])), ("1h", max(int(config["range_bars_1h"]), int(config["atr_period"]) + 1)), ("4h", int(config["trend_bars_4h"]))):
                requests.append((executor.submit(collector_bars, client, base, symbol, timeframe, count), symbol, timeframe))
        for future, symbol, timeframe in requests:
            try:
                bars_by_symbol[symbol][timeframe] = future.result()
            except Exception as exc:
                bars_by_symbol[symbol][timeframe] = []
                bar_errors[f"{symbol}|{timeframe}"] = str(exc)
    bar_sources = Counter(
        str(bar.get("source") or "unknown")
        for symbol_bars in bars_by_symbol.values()
        for rows in symbol_bars.values()
        for bar in rows
    )
    bars_status = "ok" if not bar_errors and bar_sources and set(bar_sources) == {"demo_rest_poll"} else "partial_degraded"
    quality["collector_bars"] = {
        "status": bars_status,
        "source": base + "/ws-collector/bars",
        "requested_series": len(symbols) * 3,
        "error_count": len(bar_errors),
        "source_counts": dict(bar_sources),
        "errors": dict(list(bar_errors.items())[:20]),
    }

    candidates: list[dict[str, Any]] = []
    for symbol in symbols:
        if required_faults:
            candidates.append(blocked_row(symbol, "required_input_unavailable", "insufficient_evidence", {"input_faults": sorted(set(required_faults))}))
            continue
        if global_kill:
            candidates.append(blocked_row(symbol, global_kill))
            continue
        candidates.append(evaluate_symbol(symbol, config, bars_by_symbol[symbol], rules.get(symbol), books.get(symbol), forecasts, density, signal_breakouts, ownership))
    candidates.sort(key=lambda row: (not row["grid_eligible"], -(row.get("scores") or {}).get("opportunity_score", 0.0), row["symbol"]))
    eligible = [row for row in candidates if row["grid_eligible"]]
    statuses = {entry["status"] for entry in quality.values() if isinstance(entry, dict)}
    overall_status = "ok" if not required_faults and statuses <= {"ok", "usable_degraded_timestamp"} else "degraded"
    payload = {
        "schema_version": "grid_candidates_v2",
        "producer": "grid_lab/scripts/build_grid_candidates_v2.py",
        "generated_at": utc_iso(),
        "ok": not required_faults,
        "status": overall_status,
        "mode": "shadow_eligibility_only_no_orders",
        "evaluation_environment": "collector_futures_demo",
        "tracking_environment": "binance_futures_live",
        "live_admission_required": True,
        "config_hash_sha256": config_hash(config),
        "effective_config": config,
        "elapsed_seconds": round(time.time() - started, 2),
        "universe_count": len(symbols),
        "eligible_count": len(eligible),
        "required_input_faults": sorted(set(required_faults)),
        "input_quality": quality,
        "global_context": {
            "market_bias": (sentiment.get("decision") or {}).get("market_bias"),
            "sentiment_confidence": (sentiment.get("decision") or {}).get("confidence"),
            "market_positive_pct": positive,
            "market_negative_pct": negative,
            "breadth_state": breadth.get("breadth_state"),
            "regime_forecast": regime.get("forecast_regime") or regime.get("current_regime"),
            "global_kill": global_kill,
        },
        "reason_summary": dict(Counter(row["reason"] for row in candidates).most_common()),
        "candidates": candidates,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUT_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, OUT_PATH)
    print(json.dumps({
        "status": overall_status,
        "universe": len(symbols),
        "eligible": len(eligible),
        "required_input_faults": payload["required_input_faults"],
        "top": [(row["symbol"], row["scores"]["opportunity_score"]) for row in eligible[:8]],
        "elapsed_seconds": payload["elapsed_seconds"],
    }, ensure_ascii=False))
    return 0 if not required_faults else 2


if __name__ == "__main__":
    raise SystemExit(main())

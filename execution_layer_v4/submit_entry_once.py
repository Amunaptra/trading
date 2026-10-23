#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import time
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from binance_client import BinanceClient  # noqa: E402
from execution_telemetry import chain_id_from, emit_chain_event  # noqa: E402
from quality_telemetry import epoch_ms, orderbook_snapshot, record_quality_event  # noqa: E402
from src.public_demo_rebase import apply_public_demo_rebase  # noqa: E402
import demo_degraded_submit_fallback  # noqa: E402
from strategy_dynamic_margin import (  # noqa: E402
    strategy_dynamic_leverage_cap,
    strategy_dynamic_margin_selection,
)
from strategy_source_contracts import matches_v4_strategy_contract  # noqa: E402


SHADOW_CONTEXT_CACHE: dict[str, Any] | None = None


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"Object of type {value.__class__.__name__} is not JSON serializable")


def submit_failure_reason(response: dict[str, Any]) -> tuple[str | None, str | None]:
    if response.get("ok"):
        return None, None
    error = response.get("error")
    code = None
    msg = None
    if isinstance(error, dict):
        code = error.get("code")
        msg = error.get("msg") or error.get("message") or error.get("raw")
    elif error:
        msg = str(error)
    raw = str(msg or "submit_failed").strip() or "submit_failed"
    code_text = str(code) if code is not None else "unknown"
    key = raw.lower()
    if code == -2019 or "margin is insufficient" in key:
        return "submit_failed_insufficient_margin", f"binance_{code_text}_insufficient_margin"
    if code == -1003 or "too many requests" in key:
        return "submit_failed_exchange_rate_limited", f"binance_{code_text}_rate_limited"
    if code == -1021 or "recvwindow" in key or "timestamp" in key:
        return "submit_failed_exchange_time_sync", f"binance_{code_text}_time_sync"
    if code == -2010:
        return "submit_failed_exchange_rejected", f"binance_{code_text}_order_rejected"
    return f"submit_failed_binance_{code_text}", raw[:160]


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=json_default), encoding="utf-8")
    tmp.replace(path)


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    event = dict(row)
    event.setdefault("schema_version", "execution_v4_order_intent_v1")
    event.setdefault("source_layer", "execution_layer_v4")
    event.setdefault("producer", "execution_layer_v4/submit_entry_once.py")
    event.setdefault("generated_at", utc_now())
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False, separators=(",", ":"), default=json_default) + "\n")


def dec(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None or value == "":
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def floor_step(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return value
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def ceil_step(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return value
    return (value / step).to_integral_value(rounding=ROUND_UP) * step


def decimal_quantum(value: Any) -> Decimal:
    amount = dec(value, "0")
    if amount <= 0:
        return Decimal("0")
    exponent = amount.as_tuple().exponent
    if exponent >= 0:
        return Decimal("1")
    return Decimal(1).scaleb(exponent)


def limit_price_submit_adjustment(settings: dict[str, Any], intent: dict[str, Any], book: dict[str, Any]) -> dict[str, Any]:
    order = ((intent.get("orders") or {}).get("entry") or {}) if isinstance(intent.get("orders"), dict) else {}
    if str(order.get("type") or "").upper() != "LIMIT":
        return {"active": False, "reason": "not_limit_entry"}

    current = dec(order.get("price"), "0")
    if current <= 0:
        return {"active": False, "reason": "missing_limit_price", "price": str(order.get("price"))}

    symbol = str(intent.get("symbol") or "").upper()
    side_order = str(order.get("side") or "").upper()
    rules = load_symbol_rules(settings).get(symbol, {})
    cache_tick = rules.get("tick_size", Decimal("0"))
    quote_tick = max(decimal_quantum(book.get("best_bid")), decimal_quantum(book.get("best_ask")))
    bounded_ioc = intent_is_bounded_ioc(intent)
    effective_tick = cache_tick if bounded_ioc else max(cache_tick, quote_tick)
    if effective_tick <= 0:
        return {
            "active": False,
            "reason": "tick_unavailable",
            "price": str(current),
            "cache_tick": str(cache_tick),
            "quote_tick": str(quote_tick),
        }

    if bounded_ioc:
        cfg = bounded_ioc_settings(settings)
        band_pct = dec(cfg.get("max_price_band_pct"), "0.15")
        best_ask = dec(book.get("best_ask"), "0")
        best_bid = dec(book.get("best_bid"), "0")
        if side_order == "BUY" and best_ask > 0:
            current = best_ask * (Decimal("1") + band_pct / Decimal("100"))
            direction = "up"
        elif side_order == "SELL" and best_bid > 0:
            current = best_bid * (Decimal("1") - band_pct / Decimal("100"))
            direction = "down"
        else:
            return {
                "active": False,
                "reason": "bounded_ioc_quote_unavailable",
                "book_best_bid": book.get("best_bid"),
                "book_best_ask": book.get("best_ask"),
            }
        # Stay inside the hard band. A one-tick adverse overshoot is not allowed.
        adjusted = floor_step(current, effective_tick) if direction == "up" else ceil_step(current, effective_tick)
        if adjusted <= 0:
            return {"active": False, "reason": "bounded_ioc_price_invalid", "price": str(adjusted)}
        order["price"] = fmt_step(adjusted, effective_tick)
        order["timeInForce"] = "IOC"
        return {
            "active": True,
            "entry_execution_model": "bounded_marketable_ioc",
            "reason": "bounded_ioc_price_applied",
            "side_order": side_order,
            "direction": direction,
            "max_price_band_pct": str(band_pct),
            "adjusted_price": str(adjusted),
            "effective_tick": str(effective_tick),
            "formatted_price": order["price"],
            "time_in_force": "IOC",
            "book_best_bid": book.get("best_bid"),
            "book_best_ask": book.get("best_ask"),
        }

    # Check entry style to separate pullbacks from trend-following setups
    entry_style = str(intent.get("entry_style") or "").lower()
    is_pullback = any(token in entry_style for token in ("pullback", "retest", "wait_retest", "watch_retest", "late_extension"))

    maker_cfg = settings.get("maker_first_rule_engine") or {}
    passive_contract = intent_entry_execution_model(intent) == "passive_retest_gtx"
    maker_first = passive_contract or (
        bool(maker_cfg.get("enabled")) and not intent_is_llm_origin(intent)
    )
    if maker_first:
        # 2026-07-11 operator karari: kural motoru girisleri GERCEK maker kalir.
        # Fiyat pasif tarafa kilitlenir; GTX (post-only) taker dolumu borsada reddettirir.
        best_ask = dec(book.get("best_ask"), "0")
        best_bid = dec(book.get("best_bid"), "0")
        if side_order == "BUY" and best_bid > 0:
            current = min(current, best_bid)
        elif side_order == "SELL" and best_ask > 0:
            current = max(current, best_ask)
        direction = "down" if side_order == "BUY" else "up"
        order["timeInForce"] = (
            "GTX"
            if passive_contract
            else str(maker_cfg.get("time_in_force") or "GTX")
        )
    elif not is_pullback:
        # For trend-following setups (breakout, market, continuation), place limit order
        # at the live best ask/bid to guarantee immediate fill (marketable limit)
        best_ask = dec(book.get("best_ask"), "0")
        best_bid = dec(book.get("best_bid"), "0")
        if side_order == "BUY" and best_ask > 0:
            current = best_ask
            direction = "up"
        elif side_order == "SELL" and best_bid > 0:
            current = best_bid
            direction = "down"
        else:
            direction = "down" if side_order == "BUY" else "up"
    else:
        # Pullback/retest orders use the planned entry (which has retest_pct discount)
        # and round away from adverse execution (BUY down, SELL up) to remain passive limits
        direction = "down" if side_order == "BUY" else "up"

    adjusted = floor_step(current, effective_tick) if direction == "down" else ceil_step(current, effective_tick)
    if adjusted <= 0:
        return {
            "active": False,
            "reason": "adjusted_price_invalid",
            "price": str(current),
            "adjusted_price": str(adjusted),
            "effective_tick": str(effective_tick),
        }

    changed = adjusted != current
    order["price"] = fmt_step(adjusted, effective_tick)
    return {
        "active": bool(changed),
        "maker_first_applied": maker_first,
        "passive_contract_applied": passive_contract,
        "time_in_force": order.get("timeInForce"),
        "reason": "limit_price_normalized_for_submit" if changed else "limit_price_already_normalized",
        "side_order": side_order,
        "direction": direction,
        "original_price": str(current),
        "adjusted_price": str(adjusted),
        "cache_tick": str(cache_tick),
        "quote_tick": str(quote_tick),
        "effective_tick": str(effective_tick),
        "formatted_price": order.get("price"),
        "book_best_bid": book.get("best_bid"),
        "book_best_ask": book.get("best_ask"),
    }


def fmt(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def fmt_step(value: Decimal, step: Decimal) -> str:
    if step <= 0:
        return fmt(value)
    places = max(0, -step.normalize().as_tuple().exponent)
    return f"{value:.{places}f}"


def clamp_int(value: Decimal, low: int, high: int) -> int:
    try:
        raw = int(value.to_integral_value(rounding=ROUND_DOWN))
    except Exception:
        raw = low
    return max(low, min(high, raw))


def load_symbol_rules(settings: dict[str, Any]) -> dict[str, dict[str, Decimal]]:
    payload = read_json(Path(settings.get("exchange_info_cache_path") or ""), {})
    out: dict[str, dict[str, Decimal]] = {}
    for row in payload.get("symbols") or []:
        if not isinstance(row, dict) or not row.get("symbol"):
            continue
        filters = {f.get("filterType"): f for f in row.get("filters") or [] if isinstance(f, dict)}
        lot = filters.get("LOT_SIZE") or {}
        market_lot = filters.get("MARKET_LOT_SIZE") or lot
        price = filters.get("PRICE_FILTER") or {}
        out[str(row["symbol"]).upper()] = {
            "step_size": dec(market_lot.get("stepSize") or lot.get("stepSize"), "0"),
            "min_qty": dec(market_lot.get("minQty") or lot.get("minQty"), "0"),
            "limit_step_size": dec(lot.get("stepSize"), "0"),
            "limit_min_qty": dec(lot.get("minQty"), "0"),
            "market_step_size": dec(market_lot.get("stepSize") or lot.get("stepSize"), "0"),
            "market_min_qty": dec(market_lot.get("minQty") or lot.get("minQty"), "0"),
            "tick_size": dec(price.get("tickSize"), "0"),
        }
    return out


def public_klines(settings: dict[str, Any], symbol: str, timeframe: str, limit: int) -> list[list[Any]]:
    base = str(settings.get("public_base_url") or "https://fapi.binance.com").rstrip("/")
    params = urllib.parse.urlencode({"symbol": symbol, "interval": timeframe, "limit": limit})
    url = f"{base}/fapi/v1/klines?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "execution-layer-v4-structure-stop/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        return payload if isinstance(payload, list) else []
    except Exception:
        return []


def average_true_range_from_klines(rows: list[list[Any]], period: int = 14) -> Decimal:
    if len(rows) < 2:
        return Decimal("0")
    ranges: list[Decimal] = []
    prev_close = dec(rows[0][4], "0")
    for row in rows[1:]:
        high = dec(row[2], "0")
        low = dec(row[3], "0")
        close = dec(row[4], "0")
        if high <= 0 or low <= 0 or prev_close <= 0:
            prev_close = close
            continue
        ranges.append(max(high - low, abs(high - prev_close), abs(low - prev_close)))
        prev_close = close
    tail = ranges[-period:]
    return sum(tail, Decimal("0")) / Decimal(len(tail)) if tail else Decimal("0")


def plan_reward_r(side: str, entry: Decimal, stop: Decimal, target: Decimal) -> Decimal:
    if entry <= 0 or stop <= 0 or target <= 0:
        return Decimal("0")
    if side == "long":
        risk = entry - stop
        reward = target - entry
    else:
        risk = stop - entry
        reward = entry - target
    if risk <= 0:
        return Decimal("0")
    return reward / risk


def structure_stop_contract(
    settings: dict[str, Any],
    candidate: dict[str, Any],
    plan: dict[str, Any],
    entry_price: Decimal,
    tick: Decimal,
) -> tuple[dict[str, Any], dict[str, Any]]:
    cfg = settings.get("structure_stop_validator") if isinstance(settings.get("structure_stop_validator"), dict) else {}
    if not cfg.get("enabled", False):
        return plan, {"enabled": False, "proof": "skip", "reason": "disabled"}

    symbol = str(candidate.get("symbol") or plan.get("symbol") or "").upper()
    side = str(candidate.get("side") or plan.get("side") or "").lower()
    timeframe = str(plan.get("timeframe") or candidate.get("timeframe") or "").lower()
    allowed = {str(x).lower() for x in (cfg.get("timeframes") or ["15m", "1h", "4h"])}
    if timeframe not in allowed:
        return plan, {"enabled": True, "proof": "skip", "reason": "timeframe_not_enabled", "timeframe": timeframe}

    stop = dec(plan.get("stop"), "0")
    tp1 = dec(plan.get("tp1"), "0")
    tp2 = dec(plan.get("tp2"), "0")
    if side not in {"long", "short"} or entry_price <= 0 or stop <= 0 or tp1 <= 0 or tp2 <= 0:
        return plan, {"enabled": True, "proof": "skip", "reason": "missing_plan_prices"}
    if (side == "long" and stop >= entry_price) or (side == "short" and stop <= entry_price):
        return plan, {"enabled": True, "proof": "fail", "reason": "invalid_stop_side", "old_stop": str(stop), "entry": str(entry_price)}

    if (
        plan.get("_v4_source_channel") == "strategy_v4_source"
        and plan.get("v4_strategy_source") is True
        and str(plan.get("schema_version") or "") == "strategy_v4_plan_v1"
    ):
        return plan, {
            "enabled": True,
            "version": "structure_stop_validator_v1",
            "proof": "pass",
            "reason": "strategy_source_stop_frozen",
            "symbol": symbol,
            "timeframe": timeframe,
            "side": side,
            "entry": str(entry_price),
            "old_stop": str(stop),
            "adjusted": False,
            "source_contract": "strategy_v4_plan_v1",
        }

    source_plan = candidate.get("source_plan") if isinstance(candidate.get("source_plan"), dict) else {}
    authority = str(
        plan.get("v4_quality_authority")
        or source_plan.get("v4_quality_authority")
        or candidate.get("v4_quality_authority")
        or ""
    )
    safety_only = bool(
        plan.get("v4_execution_safety_only")
        or source_plan.get("v4_execution_safety_only")
        or candidate.get("v4_execution_safety_only")
    )
    llm_contract = None
    for src in (plan, source_plan, candidate):
        if isinstance(src, dict) and isinstance(src.get("llm_structure_stop_contract"), dict):
            llm_contract = src.get("llm_structure_stop_contract")
            break
    if safety_only and authority == "llm_lab_signal" and isinstance(llm_contract, dict) and llm_contract.get("proof") == "pass":
        return plan, {
            "enabled": True,
            "version": "structure_stop_validator_v1",
            "proof": "pass",
            "reason": "llm_structure_contract_authority_passed",
            "symbol": symbol,
            "timeframe": timeframe,
            "side": side,
            "entry": str(entry_price),
            "old_stop": str(stop),
            "adjusted": False,
            "v4_execution_safety_only": True,
            "v4_quality_authority": authority,
            "generic_validator_bypassed": True,
            "source_contract": "llm_structure_stop_contract",
            "source_contract_reason": llm_contract.get("reason"),
            "source_contract_structure_stop": llm_contract.get("structure_stop"),
        }

    limit = int(cfg.get("public_klines_limit") or 60)
    rows = public_klines(settings, symbol, timeframe, limit)
    if len(rows) < 10:
        return plan, {"enabled": True, "proof": "skip", "reason": "klines_unavailable", "symbol": symbol, "timeframe": timeframe, "row_count": len(rows)}

    lookbacks = cfg.get("lookback_bars_by_timeframe") if isinstance(cfg.get("lookback_bars_by_timeframe"), dict) else {}
    lookback = int(lookbacks.get(timeframe, lookbacks.get("default", 4)) or 4)
    recent = rows[-max(1, lookback):]
    atr = average_true_range_from_klines(rows, int(cfg.get("atr_period") or 14))
    mults = cfg.get("atr_buffer_mult_by_timeframe") if isinstance(cfg.get("atr_buffer_mult_by_timeframe"), dict) else {}
    buffer_mult = dec(mults.get(timeframe), str(mults.get("default", "0.25")))
    min_ticks = dec(cfg.get("min_buffer_ticks"), "5")
    tick_buffer = tick * min_ticks if tick > 0 else Decimal("0")
    buffer = max(atr * buffer_mult, tick_buffer)
    if buffer <= 0:
        return plan, {"enabled": True, "proof": "skip", "reason": "buffer_unavailable", "atr14": str(atr), "tick": str(tick)}

    if side == "long":
        recent_extreme = min(dec(row[3], "0") for row in recent)
        proposed = floor_step(recent_extreme - buffer, tick)
        should_widen = proposed > 0 and proposed < stop
    else:
        recent_extreme = max(dec(row[2], "0") for row in recent)
        proposed = ceil_step(recent_extreme + buffer, tick)
        should_widen = proposed > stop

    old_risk = abs(entry_price - stop)
    new_risk = abs(entry_price - proposed)
    old_risk_pct = (old_risk / entry_price) * Decimal("100") if entry_price > 0 else Decimal("0")
    new_risk_pct = (new_risk / entry_price) * Decimal("100") if entry_price > 0 else Decimal("0")
    tp1_r = plan_reward_r(side, entry_price, proposed, tp1)
    tp2_r = plan_reward_r(side, entry_price, proposed, tp2)
    proof = {
        "enabled": True,
        "version": "structure_stop_validator_v1",
        "proof": "pass",
        "reason": "structure_stop_already_valid",
        "symbol": symbol,
        "timeframe": timeframe,
        "side": side,
        "entry": str(entry_price),
        "old_stop": str(stop),
        "proposed_stop": str(proposed),
        "recent_extreme": str(recent_extreme),
        "lookback_bars": lookback,
        "atr14": str(atr),
        "buffer": str(buffer),
        "tick": str(tick),
        "old_risk_pct": str(old_risk_pct),
        "new_risk_pct": str(new_risk_pct),
        "tp1_r_after": str(tp1_r),
        "tp2_r_after": str(tp2_r),
        "adjusted": False,
    }
    if not should_widen:
        return plan, proof

    if old_risk <= 0 or new_risk <= 0:
        return plan, {**proof, "proof": "fail", "reason": "invalid_risk_after_structure_stop"}
    expand = new_risk / old_risk
    max_expand = dec(cfg.get("max_risk_expand_mult"), "1.75")
    max_by_tf = cfg.get("max_risk_pct_by_timeframe") if isinstance(cfg.get("max_risk_pct_by_timeframe"), dict) else {}
    max_risk_pct = dec(max_by_tf.get(timeframe), str(max_by_tf.get("default", "4.0")))
    min_tp1_r = dec(cfg.get("min_tp1_r_after_adjust"), "1.10")
    min_tp2_r = dec(cfg.get("min_tp2_r_after_adjust"), "1.80")
    if expand > max_expand:
        return plan, {**proof, "proof": "fail", "reason": "structure_stop_expand_too_large", "risk_expand_mult": str(expand), "max_risk_expand_mult": str(max_expand)}
    if max_risk_pct > 0 and new_risk_pct > max_risk_pct:
        return plan, {**proof, "proof": "fail", "reason": "structure_stop_risk_pct_too_high", "max_risk_pct": str(max_risk_pct), "risk_expand_mult": str(expand)}
    if tp1_r < min_tp1_r and tp2_r < min_tp2_r:
        return plan, {**proof, "proof": "fail", "reason": "structure_stop_rr_degraded", "min_tp1_r": str(min_tp1_r), "min_tp2_r": str(min_tp2_r), "risk_expand_mult": str(expand)}

    adjusted = dict(plan)
    adjusted.setdefault("original_stop", plan.get("stop"))
    adjusted["stop"] = fmt_step(proposed, tick)
    adjusted["structure_stop_adjustment"] = {
        **proof,
        "reason": "stop_widened_to_recent_structure_buffer",
        "adjusted": True,
        "new_stop": adjusted["stop"],
        "risk_expand_mult": str(expand),
        "max_risk_expand_mult": str(max_expand),
        "max_risk_pct": str(max_risk_pct),
    }
    return adjusted, adjusted["structure_stop_adjustment"]


def plan_hash(plan: dict[str, Any]) -> str:
    existing = str(plan.get("source_plan_hash") or plan.get("plan_hash") or "").strip()
    if existing:
        return existing.split(":", 1)[1] if existing.startswith("sha256:") else existing
    material = {
        "symbol": plan.get("symbol"),
        "engine": plan.get("engine"),
        "timeframe": plan.get("timeframe"),
        "side": plan.get("side"),
        "entry": plan.get("entry"),
        "stop": plan.get("stop"),
        "tp1": plan.get("tp1"),
        "tp2": plan.get("tp2"),
    }
    return hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def load_candidates(settings: dict[str, Any]) -> list[dict[str, Any]]:
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    payload = read_json(runtime / "execution_candidates.json", {})
    rows = (payload.get("candidates") or []) if isinstance(payload, dict) else []
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def build_chronos_consensus(source: dict[str, Any]) -> dict[str, Any]:
    existing = source.get("chronos_consensus")
    if isinstance(existing, dict):
        out = dict(existing)
        out.setdefault("schema_version", "chronos_consensus_v1")
        out.setdefault("mode", "observe_only")
        out.setdefault("hard_gate", False)
        return out

    direction = source.get("forecast_direction")
    state = source.get("forecast_state")
    side = source.get("side")
    available = bool(state or direction)
    side_aligned = None
    if direction and side:
        side_aligned = str(direction).lower() == str(side).lower()
    return {
        "schema_version": "chronos_consensus_v1",
        "source": "signal_layer.forecast_fields",
        "mode": "observe_only",
        "available": available,
        "decision": direction,
        "state": state,
        "alignment": source.get("forecast_alignment"),
        "confidence": source.get("forecast_confidence"),
        "score": source.get("forecast_score"),
        "conflict": source.get("forecast_conflict"),
        "model_a_direction": source.get("forecast_aggressive_direction"),
        "model_b_direction": source.get("forecast_moderate_direction"),
        "source_updated_at": source.get("forecast_source_updated_at"),
        "signal_side": side,
        "side_aligned": side_aligned,
        "hard_gate": False,
        "note": "Carried for audit only; V4 does not rerun Chronos here.",
    }


def read_jsonl(path: Path, limit: int = 1000) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                try:
                    item = json.loads(line)
                except Exception:
                    continue
                if isinstance(item, dict):
                    rows.append(item)
    except Exception:
        return []
    return rows[-limit:]


def parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def minutes_since(value: Any) -> float | None:
    dt = parse_time(value)
    if not dt:
        return None
    return (datetime.now(timezone.utc) - dt).total_seconds() / 60


def seconds_since(value: Any) -> float | None:
    dt = parse_time(value)
    if not dt:
        return None
    return (datetime.now(timezone.utc) - dt).total_seconds()


def symbol_settings_key(symbol: str, margin_type: str, leverage: int) -> str:
    return f"{str(symbol or '').upper()}|{str(margin_type or '').upper()}|{int(leverage)}"


def normalize_margin_type_alias(value: Any) -> str:
    text = str(value or "").upper()
    if text in {"CROSS", "CROSSED"}:
        return "CROSSED"
    return text


def prepared_symbol_settings(runtime: Path, symbol: str, margin_type: str, leverage: int, settings: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("symbol_settings_reconcile") if isinstance(settings.get("symbol_settings_reconcile"), dict) else {}
    if not cfg.get("enabled", True):
        return {"ready": False, "reason": "symbol_settings_reconcile_disabled"}
    ttl = int(cfg.get("ready_ttl_seconds", 900))
    state = read_json(runtime / "symbol_settings_state.json", {})
    symbols = state.get("symbols") if isinstance(state.get("symbols"), dict) else {}
    key = symbol_settings_key(symbol, margin_type, leverage)
    row = symbols.get(key) if isinstance(symbols.get(key), dict) else None
    if not row:
        return {"ready": False, "reason": "symbol_settings_state_missing", "key": key}
    age = seconds_since(row.get("last_success_at"))
    ready = row.get("status") == "READY" and age is not None and age <= ttl
    return {
        "ready": bool(ready),
        "reason": "ready" if ready else "symbol_settings_not_ready_or_stale",
        "key": key,
        "age_seconds": round(age, 3) if age is not None else None,
        "ttl_seconds": ttl,
        "row": row,
    }



def gateway_symbol_settings_preflight(runtime: Path, symbol: str, margin_type: str, leverage: int) -> dict[str, Any]:
    state_path = runtime.parent / "binance_client_layer" / "runtime" / "gateway_symbol_settings_state.json"
    state = read_json(state_path, {})
    symbols = state.get("symbols") if isinstance(state.get("symbols"), dict) else {}
    symbol_u = str(symbol or "").upper()
    row = symbols.get(symbol_u) if isinstance(symbols, dict) else None

    if not isinstance(row, dict):
        return {
            "ready": False,
            "reason": "gateway_symbol_settings_missing",
            "state_path": str(state_path),
            "symbol": symbol_u,
        }

    target_margin_type = str(margin_type or "").upper()
    target_margin_alias = normalize_margin_type_alias(target_margin_type)
    target_leverage = int(leverage)

    if row.get("status") != "READY":
        return {
            "ready": False,
            "reason": "gateway_symbol_settings_not_ready",
            "state_path": str(state_path),
            "symbol": symbol_u,
            "row": row,
        }

    gateway_target_margin_alias = normalize_margin_type_alias(row.get("target_margin_type"))
    if gateway_target_margin_alias != target_margin_alias:
        return {
            "ready": False,
            "reason": "gateway_margin_target_mismatch",
            "state_path": str(state_path),
            "symbol": symbol_u,
            "expected_margin_type": target_margin_type,
            "expected_margin_alias": target_margin_alias,
            "gateway_target_margin_type": row.get("target_margin_type"),
            "gateway_target_margin_alias": gateway_target_margin_alias,
            "row": row,
        }

    try:
        gateway_target_leverage = int(row.get("target_leverage"))
    except Exception:
        gateway_target_leverage = None

    if gateway_target_leverage != target_leverage:
        try:
            row_actual_leverage = int(row.get("actual_leverage"))
        except Exception:
            row_actual_leverage = None
        if row_actual_leverage is not None and 0 < row_actual_leverage < target_leverage:
            return {
                "ready": True,
                "reason": "gateway_symbol_settings_ready_lower_leverage",
                "state_path": str(state_path),
                "symbol": symbol_u,
                "expected_leverage": target_leverage,
                "gateway_target_leverage": row.get("target_leverage"),
                "actual_leverage": row.get("actual_leverage"),
                "leverage_downshift": True,
                "row": row,
            }
        return {
            "ready": False,
            "reason": "gateway_leverage_target_mismatch",
            "state_path": str(state_path),
            "symbol": symbol_u,
            "expected_leverage": target_leverage,
            "gateway_target_leverage": row.get("target_leverage"),
            "row": row,
        }

    gateway_actual_margin_alias = normalize_margin_type_alias(row.get("actual_margin_type"))
    if gateway_actual_margin_alias != target_margin_alias:
        return {
            "ready": False,
            "reason": "gateway_actual_margin_mismatch",
            "state_path": str(state_path),
            "symbol": symbol_u,
            "expected_margin_type": target_margin_type,
            "expected_margin_alias": target_margin_alias,
            "actual_margin_type": row.get("actual_margin_type"),
            "actual_margin_alias": gateway_actual_margin_alias,
            "row": row,
        }

    try:
        actual_leverage = int(row.get("actual_leverage"))
    except Exception:
        actual_leverage = None

    if actual_leverage != target_leverage:
        if actual_leverage is not None and 0 < actual_leverage < target_leverage:
            return {
                "ready": True,
                "reason": "gateway_symbol_settings_ready_lower_leverage",
                "state_path": str(state_path),
                "symbol": symbol_u,
                "expected_leverage": target_leverage,
                "actual_leverage": row.get("actual_leverage"),
                "leverage_downshift": True,
                "row": row,
            }
        return {
            "ready": False,
            "reason": "gateway_actual_leverage_mismatch",
            "state_path": str(state_path),
            "symbol": symbol_u,
            "expected_leverage": target_leverage,
            "actual_leverage": row.get("actual_leverage"),
            "row": row,
        }

    return {
        "ready": True,
        "reason": "gateway_symbol_settings_ready",
        "state_path": str(state_path),
        "symbol": symbol_u,
        "row": row,
    }


def submit_exchange_symbol_status_preflight(
    client: BinanceClient,
    symbol: str,
    cache: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    # OPERATION INVARIANT - DO NOT CHANGE WITHOUT A NEW INCIDENT RECORD:
    # Submit eligibility must be checked against client.base_url, the same
    # Binance environment that receives the order. Public/prod market data or
    # gateway margin/leverage readiness does not prove demo/live entry status.
    symbol_u = str(symbol or "").upper()
    if symbol_u in cache:
        return cache[symbol_u]

    res = client._request("GET", client.base_url, "/fapi/v1/exchangeInfo", None, signed=False)
    status: dict[str, Any] = {
        "ready": False,
        "source": "submit_exchange_base_exchangeInfo",
        "base_url": client.base_url,
        "symbol": symbol_u,
        "http_status": res.get("http_status") if isinstance(res, dict) else None,
    }
    if not isinstance(res, dict) or not res.get("ok"):
        status["reason"] = "submit_exchange_info_unavailable"
        status["error"] = res.get("error") if isinstance(res, dict) else None
        cache[symbol_u] = status
        return status

    data = res.get("data") if isinstance(res.get("data"), dict) else {}
    symbols = data.get("symbols") if isinstance(data.get("symbols"), list) else []
    row = next((x for x in symbols if isinstance(x, dict) and str(x.get("symbol") or "").upper() == symbol_u), None)
    if not isinstance(row, dict):
        status.update({
            "reason": "submit_exchange_symbol_missing",
            "exchange_symbol_count": len(symbols),
        })
        cache[symbol_u] = status
        return status

    exchange_status = str(row.get("status") or "").upper()
    contract_status = str(row.get("contractStatus") or "").upper()
    status.update({
        "exchange_status": exchange_status or None,
        "contract_status": contract_status or None,
        "onboard_date": row.get("onboardDate"),
        "delivery_date": row.get("deliveryDate"),
    })
    if exchange_status != "TRADING":
        status["reason"] = f"exchange_symbol_status_not_trading_{exchange_status or 'unknown'}"
        cache[symbol_u] = status
        return status

    status["ready"] = True
    status["reason"] = "exchange_symbol_status_trading"
    cache[symbol_u] = status
    return status


def active_symbol_timeframe_keys(settings: dict[str, Any]) -> set[tuple[str, str]]:
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    state = read_json(runtime / "positions_state.json", {})
    out: set[tuple[str, str]] = set()
    for row in state.get("positions") or []:
        if not isinstance(row, dict) or not row.get("position_open"):
            continue
        symbol = str(row.get("symbol") or "").upper()
        timeframe = str(row.get("timeframe") or "").lower()
        if symbol and timeframe:
            out.add((symbol, timeframe))
    return out


def normalize_hash(value: Any) -> str:
    text = str(value or "")
    return text.split(":", 1)[1] if text.startswith("sha256:") else text


def plan_tuple(row: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        str(row.get("symbol") or "").upper(),
        str(row.get("engine") or ""),
        str(row.get("timeframe") or ""),
        str(row.get("side") or "").lower(),
    )


def load_shadow_context_index(settings: dict[str, Any]) -> dict[str, Any]:
    global SHADOW_CONTEXT_CACHE
    cfg = settings.get("shadow_context_risk_router") if isinstance(settings.get("shadow_context_risk_router"), dict) else {}
    path = Path(cfg.get("shadow_positions_path") or settings.get("shadow_positions_path") or (ROOT.parent / "signal_layer" / "runtime" / "shadow_positions.json"))
    cache_key = str(path)
    if SHADOW_CONTEXT_CACHE and SHADOW_CONTEXT_CACHE.get("cache_key") == cache_key:
        return SHADOW_CONTEXT_CACHE
    payload = read_json(path, {})
    positions = payload.get("positions") if isinstance(payload, dict) else {}
    rows = list(positions.values()) if isinstance(positions, dict) else []
    by_hash: dict[str, dict[str, Any]] = {}
    by_tuple: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        source_hash = normalize_hash(row.get("source_plan_hash") or row.get("plan_hash"))
        if source_hash:
            by_hash[source_hash] = row
        by_tuple.setdefault(plan_tuple(row), []).append(row)
    SHADOW_CONTEXT_CACHE = {"cache_key": cache_key, "path": str(path), "by_hash": by_hash, "by_tuple": by_tuple}
    return SHADOW_CONTEXT_CACHE


def shadow_context_values(row: dict[str, Any]) -> dict[str, Any]:
    ctx = row.get("research_context") if isinstance(row.get("research_context"), dict) else {}
    inferred = correlation_context_values(row)
    return {
        "primary_market_anchor": inferred.get("primary_market_anchor"),
        "btc_context": inferred.get("btc_context"),
        "eth_context": inferred.get("eth_context"),
        "anchor_context": inferred.get("anchor_context"),
        "anchor_symbol": inferred.get("anchor_symbol"),
        "anchor_relative_strength": row.get("anchor_relative_strength") or ctx.get("anchor_relative_strength"),
        "anchor_strength_bucket": row.get("anchor_strength_bucket") or ctx.get("anchor_strength_bucket"),
        "continuation_behavior_label": row.get("continuation_behavior_label") or ctx.get("continuation_behavior_label"),
    }


def enrich_plan_with_shadow_context(settings: dict[str, Any], plan: dict[str, Any], plan_hash_value: str) -> tuple[dict[str, Any], dict[str, Any]]:
    enriched = dict(plan)
    ctx = dict(enriched.get("research_context")) if isinstance(enriched.get("research_context"), dict) else {}
    missing_primary = not (enriched.get("primary_market_anchor") or ctx.get("primary_market_anchor") or ctx.get("anchor_symbol"))
    missing_eth = not (enriched.get("eth_context") or ctx.get("eth_context"))
    if not missing_primary and not missing_eth:
        return enriched, {"enabled": True, "matched": False, "reason": "source_plan_context_present"}

    index = load_shadow_context_index(settings)
    row = (index.get("by_hash") or {}).get(normalize_hash(plan_hash_value))
    method = "shadow_source_hash"
    if row is None:
        candidates = (index.get("by_tuple") or {}).get(plan_tuple(enriched), [])
        if candidates:
            entry = dec(enriched.get("entry"), "0")
            row = sorted(candidates, key=lambda item: abs(dec(item.get("entry"), "0") - entry))[0]
            method = "shadow_tuple_nearest_entry"
    if row is None:
        return enriched, {
            "enabled": True,
            "matched": False,
            "reason": "shadow_context_not_found",
            "shadow_positions_path": index.get("path"),
        }

    copied: list[str] = []
    values = shadow_context_values(row)
    for key, value in values.items():
        if value in (None, "", "missing"):
            continue
        if not enriched.get(key):
            enriched[key] = value
            copied.append(key)
        if key in {"primary_market_anchor", "eth_context", "btc_context", "anchor_symbol", "anchor_relative_strength", "anchor_strength_bucket"} and not ctx.get(key):
            ctx[key] = value
    if ctx:
        enriched["research_context"] = ctx
    if copied:
        enriched["_v4_shadow_context_source"] = method
        enriched["_v4_shadow_context_fields"] = sorted(copied)
    return enriched, {
        "enabled": True,
        "matched": bool(copied),
        "reason": method if copied else "shadow_context_seen_no_fields_copied",
        "copied_fields": sorted(copied),
        "shadow_match": {
            "id": row.get("id"),
            "status": row.get("status"),
            "outcome": row.get("outcome"),
            "updated_at": row.get("updated_at"),
        },
    }


def reentry_cooldown_reason(settings: dict[str, Any], intent: dict[str, Any]) -> str | None:
    controls = settings.get("reentry_cooldown") if isinstance(settings.get("reentry_cooldown"), dict) else {}
    if not controls.get("enabled", True):
        return None
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    symbol = str(intent.get("symbol") or "").upper()
    timeframe = str(intent.get("timeframe") or "").lower()
    if not symbol or not timeframe:
        return None
    stop_map = controls.get("stop_or_loss_minutes_by_timeframe") or {}
    tp2_map = controls.get("tp2_continuation_minutes_by_timeframe") or {}
    stop_cd = float(stop_map.get(timeframe, 0) or 0)
    tp2_cd = float(tp2_map.get(timeframe, 0) or 0)
    loss_outcomes = {
        str(item).lower()
        for item in (controls.get("loss_outcomes") or ["stop", "be_stop", "closed", "closed_loss", "loss_stop", "lost_stop", "profit_lock_fee_loss"])
    }
    for row in reversed(read_jsonl(runtime / "closed_trades.jsonl", 5000)):
        if str(row.get("symbol") or "").upper() != symbol:
            continue
        symbol_wide = bool(controls.get("symbol_wide_after_loss", True))
        if not symbol_wide and str(row.get("timeframe") or "").lower() != timeframe:
            continue
        mins = minutes_since(row.get("closed_at") or row.get("updated_at"))
        if mins is None:
            continue
        outcome = str(row.get("outcome") or row.get("outcome_display") or "").lower()
        pnl = dec(row.get("net_pnl_usdt") or row.get("realized_pnl_usdt"))
        is_loss_or_stop = outcome in loss_outcomes or pnl < 0
        if stop_cd > 0 and is_loss_or_stop and mins < stop_cd:
            scope = "symbol" if symbol_wide else timeframe
            return f"reentry_stop_loss_cooldown_{scope}_{mins:.1f}m_lt_{stop_cd:.0f}m"
        if tp2_cd > 0 and outcome == "tp2" and mins < tp2_cd:
            return f"reentry_tp2_continuation_cooldown_{timeframe}_{mins:.1f}m_lt_{tp2_cd:.0f}m"
    recent_fill_seconds = int(controls.get("recent_loss_fill_safety_seconds") or 0)
    if controls.get("recent_loss_fill_uses_timeframe_cooldown", True):
        recent_fill_seconds = max(recent_fill_seconds, int(stop_cd * 60))
    if recent_fill_seconds > 0:
        recent = read_json(runtime / "recent_fills.json", {})
        for row in recent.get("trades") or []:
            if not isinstance(row, dict):
                continue
            if str(row.get("symbol") or "").upper() != symbol:
                continue
            age = seconds_since(row.get("time"))
            if age is None or age > recent_fill_seconds:
                continue
            realized = dec(row.get("realizedPnl") or row.get("realized_pnl_usdt"))
            if realized < 0:
                return f"recent_loss_fill_safety_{age:.1f}s_lt_{recent_fill_seconds}s"
    return None


def exchange_recent_loss_fill_cooldown_reason(
    client: BinanceClient,
    settings: dict[str, Any],
    intent: dict[str, Any],
) -> str | None:
    controls = settings.get("reentry_cooldown") if isinstance(settings.get("reentry_cooldown"), dict) else {}
    if not controls.get("enabled", True):
        return None
    if not controls.get("exchange_recent_loss_fill_enabled", True):
        return None

    symbol = str(intent.get("symbol") or "").upper()
    timeframe = str(intent.get("timeframe") or "").lower()
    if not symbol or not timeframe:
        return None

    stop_map = controls.get("stop_or_loss_minutes_by_timeframe") or {}
    stop_cd = float(stop_map.get(timeframe, 0) or 0)
    recent_fill_seconds = int(controls.get("recent_loss_fill_safety_seconds") or 0)
    if controls.get("recent_loss_fill_uses_timeframe_cooldown", True):
        recent_fill_seconds = max(recent_fill_seconds, int(stop_cd * 60))
    if recent_fill_seconds <= 0:
        return None

    limit = int(controls.get("exchange_recent_trades_limit") or 25)
    limit = max(1, min(limit, 100))
    res = client.signed_get("/fapi/v1/userTrades", {"symbol": symbol, "limit": limit})
    if not res.get("ok"):
        if controls.get("block_on_exchange_recent_fill_read_error", False):
            return "exchange_recent_loss_fill_read_failed"
        return None

    now_ms = int(time.time() * 1000)
    rows = res.get("data") if isinstance(res.get("data"), list) else []
    for row in rows:
        if not isinstance(row, dict):
            continue
        row_symbol = str(row.get("symbol") or symbol).upper()
        if row_symbol != symbol:
            continue
        try:
            trade_ms = int(row.get("time") or 0)
        except Exception:
            continue
        age = (now_ms - trade_ms) / 1000
        if age < 0 or age > recent_fill_seconds:
            continue
        realized = dec(row.get("realizedPnl") or row.get("realized_pnl_usdt"))
        if realized < 0:
            return f"exchange_recent_loss_fill_safety_{age:.1f}s_lt_{recent_fill_seconds}s"
    return None



def normalize_account_position_for_submit(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    amt = row.get("positionAmt") or row.get("positionAmt".lower()) or "0"
    out["positionAmt"] = str(amt)
    out["symbol"] = str(row.get("symbol") or "").upper()
    if "entryPrice" not in out:
        out["entryPrice"] = str(row.get("entryPrice") or row.get("entry_price") or "0")
    if "markPrice" not in out:
        out["markPrice"] = str(row.get("markPrice") or row.get("mark_price") or out.get("entryPrice") or "0")
    return out


def account_position_fallback_for_submit(client: BinanceClient) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    attempts: list[dict[str, Any]] = []
    for source, getter in (
        ("v2_account_positions", client.account),
        ("v3_account_positions", lambda: client.signed_get("/fapi/v3/account")),
    ):
        account_res = getter()
        attempt = {
            "source": source,
            "ok": account_res.get("ok"),
            "http_status": account_res.get("http_status"),
            "error": account_res.get("error"),
        }
        attempts.append(attempt)

        if not account_res.get("ok"):
            continue

        data = account_res.get("data") if isinstance(account_res.get("data"), dict) else {}
        positions = data.get("positions") if isinstance(data.get("positions"), list) else []
        open_positions = [
            normalize_account_position_for_submit(pos)
            for pos in positions
            if isinstance(pos, dict) and dec(pos.get("positionAmt")) != 0
        ]
        attempt["position_count"] = len(open_positions)
        return open_positions, {
            "ok": True,
            "source": source,
            "attempts": attempts,
            "position_count": len(open_positions),
        }

    last = attempts[-1] if attempts else {"ok": False, "error": "no_account_attempt"}
    return [], {
        "ok": False,
        "source": "account_positions_fallback",
        "attempts": attempts,
        "http_status": last.get("http_status"),
        "error": last.get("error"),
    }

def cached_position_amount(row: dict[str, Any]) -> Decimal:
    nested = row.get("position") if isinstance(row.get("position"), dict) else {}
    return dec(row.get("positionAmt") or nested.get("positionAmt") or row.get("qty") or "0")


def cached_position_margin_type(row: dict[str, Any]) -> str | None:
    nested = row.get("position") if isinstance(row.get("position"), dict) else {}
    raw = row.get("marginType") or row.get("margin_type") or nested.get("marginType") or nested.get("margin_type")
    return str(raw).upper() if raw else None


def active_position_count(position_res: dict[str, Any]) -> int:
    rows = position_res.get("data") if position_res.get("ok") and isinstance(position_res.get("data"), list) else []
    return sum(1 for row in rows if cached_position_amount(row) != 0)


def open_entry_order_count(open_orders_res: dict[str, Any]) -> int:
    rows = open_orders_res.get("data") if open_orders_res.get("ok") and isinstance(open_orders_res.get("data"), list) else []
    count = 0
    for row in rows:
        order_type = str(row.get("type") or row.get("origType") or "")
        if order_type in {"LIMIT", "MARKET"} and not row.get("reduceOnly") and not row.get("closePosition"):
            count += 1
    return count


def has_symbol_position(position_res: dict[str, Any], symbol: str) -> bool:
    rows = position_res.get("data") if position_res.get("ok") and isinstance(position_res.get("data"), list) else []
    return any(str(row.get("symbol") or "").upper() == symbol and cached_position_amount(row) != 0 for row in rows)


def margin_type_for_symbol(position_res: dict[str, Any], symbol: str) -> str | None:
    rows = position_res.get("data") if position_res.get("ok") and isinstance(position_res.get("data"), list) else []
    for row in rows:
        if str(row.get("symbol") or "").upper() == symbol:
            return cached_position_margin_type(row)
    return None


def has_symbol_open_order(open_orders_res: dict[str, Any], symbol: str, client_id: str) -> bool:
    rows = open_orders_res.get("data") if open_orders_res.get("ok") and isinstance(open_orders_res.get("data"), list) else []
    for row in rows:
        if str(row.get("symbol") or "").upper() != symbol:
            continue
        if str(row.get("clientOrderId") or "") == client_id:
            return True
        order_type = str(row.get("type") or row.get("origType") or "")
        if order_type in {"LIMIT", "MARKET"}:
            return True
    return False


def adverse_entry_slippage_pct(side: str, plan_entry: Decimal, estimated_entry: Decimal) -> Decimal | None:
    if plan_entry <= 0 or estimated_entry <= 0:
        return None
    raw = ((estimated_entry - plan_entry) / plan_entry) * Decimal("100")
    return raw if side == "long" else -raw


def pre_submit_market_quality_guard(settings: dict[str, Any], intent: dict[str, Any], book: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("pre_submit_market_quality_guard") if isinstance(settings.get("pre_submit_market_quality_guard"), dict) else {}
    if not cfg.get("enabled", True):
        return {"ok": True, "enabled": False, "reason": "disabled", "orderbook": book}
    side = str(intent.get("side") or "").lower()
    timeframe = str(intent.get("timeframe") or "").lower()
    entry_type = str(intent.get("entry_type") or "").upper()
    plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
    plan_entry = dec(plan.get("entry") or intent.get("source_candidate", {}).get("entry_price"))
    if not book.get("ok"):
        if cfg.get("block_on_orderbook_error", True):
            return {"ok": False, "enabled": True, "reason": "orderbook_unavailable", "orderbook": book}
        return {"ok": True, "enabled": True, "reason": "orderbook_unavailable_allowed", "orderbook": book}
    impact_key = "buy_impact_pct" if side == "long" else "sell_impact_pct"
    remaining_key = "buy_remaining_notional" if side == "long" else "sell_remaining_notional"
    estimated_key = "best_ask" if side == "long" else "best_bid"
    estimated_entry = dec(book.get(estimated_key), "0")
    impact_pct = dec(book.get(impact_key), "0")
    spread_pct = dec(book.get("spread_pct"), "0")
    remaining_notional = dec(book.get(remaining_key), "0")
    limit_price = dec(((intent.get("orders") or {}).get("entry") or {}).get("price"), "0")
    bounded_ioc = intent_is_bounded_ioc(intent)
    adverse_entry = (
        limit_price
        if bounded_ioc and limit_price > 0
        else estimated_entry
    )
    adverse_pct = adverse_entry_slippage_pct(side, plan_entry, adverse_entry)
    is_marketable_limit = False
    if entry_type == "LIMIT" and limit_price > 0:
        best_ask = dec(book.get("best_ask"), "0")
        best_bid = dec(book.get("best_bid"), "0")
        is_marketable_limit = (side == "long" and best_ask > 0 and limit_price >= best_ask) or (side == "short" and best_bid > 0 and limit_price <= best_bid)
    max_adverse_map = cfg.get("max_adverse_slippage_pct_by_timeframe") if isinstance(cfg.get("max_adverse_slippage_pct_by_timeframe"), dict) else {}
    max_impact_map = cfg.get("max_depth_impact_pct_by_timeframe") if isinstance(cfg.get("max_depth_impact_pct_by_timeframe"), dict) else {}
    max_spread_map = cfg.get("max_spread_pct_by_timeframe") if isinstance(cfg.get("max_spread_pct_by_timeframe"), dict) else {}
    max_adverse = dec(max_adverse_map.get(timeframe), str(max_adverse_map.get("default", "0.35")))
    max_impact = dec(max_impact_map.get(timeframe), str(max_impact_map.get("default", "0.20")))
    max_spread = dec(max_spread_map.get(timeframe), str(max_spread_map.get("default", "0.20")))
    checks = {
        "plan_entry": str(plan_entry),
        "estimated_entry": str(estimated_entry),
        "adverse_entry": str(adverse_entry),
        "adverse_entry_source": (
            "bounded_ioc_limit_price"
            if bounded_ioc and limit_price > 0
            else "best_quote"
        ),
        "adverse_slippage_pct": str(adverse_pct) if adverse_pct is not None else None,
        "max_adverse_slippage_pct": str(max_adverse),
        "depth_impact_pct": str(impact_pct),
        "max_depth_impact_pct": str(max_impact),
        "spread_pct": str(spread_pct),
        "max_spread_pct": str(max_spread),
        "remaining_notional": str(remaining_notional),
        "entry_type": entry_type,
        "limit_price": str(limit_price) if limit_price > 0 else None,
        "is_marketable_limit": is_marketable_limit,
    }
    if entry_type == "LIMIT" and not cfg.get("apply_to_limit", True):
        return {"ok": True, "enabled": True, "reason": "limit_entry_guard_disabled", "checks": checks, "orderbook": book}
    strategy_origin = intent_is_strategy_origin(intent)
    checks["entry_execution_model"] = intent_entry_execution_model(intent) or None
    checks["bounded_ioc"] = bounded_ioc
    if entry_type == "LIMIT" and is_marketable_limit and strategy_origin and not bounded_ioc:
        return {
            "ok": False,
            "enabled": True,
            "reason": "strategy_passive_limit_already_marketable",
            "checks": checks,
            "orderbook": book,
        }
    if entry_type == "LIMIT" and not is_marketable_limit and not strategy_origin:
        return {
            "ok": True,
            "enabled": True,
            "reason": "non_marketable_limit_guard_skip",
            "checks": checks,
            "orderbook": book,
        }
    if entry_type == "LIMIT" and is_marketable_limit and cfg.get("block_marketable_limit", True):
        checks["marketable_limit_treated_as_taker"] = True
    if entry_type not in {"MARKET", "LIMIT"}:
        return {"ok": True, "enabled": True, "reason": "unsupported_entry_type_guard_skip", "checks": checks, "orderbook": book}
    if remaining_notional > 0:
        return {"ok": False, "enabled": True, "reason": "insufficient_visible_depth", "checks": checks, "orderbook": book}
    passive_strategy_limit = entry_type == "LIMIT" and not is_marketable_limit and strategy_origin and not bounded_ioc
    if adverse_pct is None and not passive_strategy_limit:
        return {"ok": False, "enabled": True, "reason": "missing_plan_or_estimated_entry", "checks": checks, "orderbook": book}
    if not passive_strategy_limit and max_adverse > 0 and adverse_pct > max_adverse:
        return {"ok": False, "enabled": True, "reason": "pre_submit_adverse_slippage_too_high", "checks": checks, "orderbook": book}
    if max_impact > 0 and impact_pct > max_impact:
        return {"ok": False, "enabled": True, "reason": "pre_submit_depth_impact_too_high", "checks": checks, "orderbook": book}
    if max_spread > 0 and spread_pct > max_spread:
        return {"ok": False, "enabled": True, "reason": "pre_submit_spread_too_high", "checks": checks, "orderbook": book}
    return {"ok": True, "enabled": True, "reason": "market_quality_ok", "checks": checks, "orderbook": book}


def score_bucket(value: Any, edges: tuple[float, float], labels: tuple[str, str, str]) -> str:
    try:
        if value is None or value == "":
            return "missing"
        v = float(value)
    except Exception:
        return "missing"
    if v <= edges[0]:
        return labels[0]
    if v >= edges[1]:
        return labels[2]
    return labels[1]


def plan_flow_state(plan: dict[str, Any]) -> str:
    ctx = plan.get("research_context") if isinstance(plan.get("research_context"), dict) else {}
    flow = ctx.get("flow_state_v2") or ctx.get("flow_state")
    return str(flow or "missing")


def first_present(*values: Any) -> Any:
    for value in values:
        if value not in (None, ""):
            return value
    return None


def policy_match_keys(plan: dict[str, Any]) -> list[dict[str, Any]]:
    keys: list[dict[str, Any]] = []
    for name in (
        "main_research_policy_emulation",
        "experimental_research_policy_emulation",
        "research_policy_emulation",
    ):
        obj = plan.get(name)
        if isinstance(obj, dict) and isinstance(obj.get("match_keys"), dict):
            keys.append(obj["match_keys"])
    for name in ("main_continuation_policy_emulation", "continuation_policy_emulation"):
        obj = plan.get(name)
        matches = obj.get("matches") if isinstance(obj, dict) else None
        if isinstance(matches, list):
            for match in matches:
                if isinstance(match, dict) and isinstance(match.get("match_keys"), dict):
                    keys.append(match["match_keys"])
    return keys


def correlation_context_values(plan: dict[str, Any]) -> dict[str, Any]:
    ctx = plan.get("research_context") if isinstance(plan.get("research_context"), dict) else {}
    match_keys = policy_match_keys(plan)

    def from_match(name: str) -> Any:
        for item in match_keys:
            value = item.get(name)
            if value not in (None, ""):
                return value
        return None

    btc = first_present(plan.get("btc_context"), ctx.get("btc_context"), from_match("btc_context"))
    eth = first_present(plan.get("eth_context"), ctx.get("eth_context"), from_match("eth_context"))
    primary = first_present(
        plan.get("primary_market_anchor"),
        ctx.get("primary_market_anchor"),
        plan.get("anchor_symbol"),
        ctx.get("anchor_symbol"),
        from_match("primary_market_anchor"),
        from_match("anchor_symbol"),
    )
    if not primary:
        if eth:
            primary = "ETH"
        elif btc:
            primary = "BTC"
    anchor_context = first_present(plan.get("anchor_context"), ctx.get("anchor_context"), eth, btc)
    anchor_symbol = first_present(plan.get("anchor_symbol"), ctx.get("anchor_symbol"), primary)
    return {
        "primary_market_anchor": primary or "missing",
        "btc_context": btc or "missing",
        "eth_context": eth or "missing",
        "anchor_context": anchor_context or "missing",
        "anchor_symbol": anchor_symbol or primary or "missing",
    }


def entry_position_in_candle_pct(plan: dict[str, Any], entry_price: Decimal) -> float | None:
    source = plan.get("source_signal") if isinstance(plan.get("source_signal"), dict) else {}
    features = source.get("features") if isinstance(source.get("features"), dict) else {}
    high = dec(features.get("high"), "0")
    low = dec(features.get("low"), "0")
    if high <= low or entry_price <= 0:
        return None
    pct = ((entry_price - low) / (high - low)) * Decimal("100")
    return float(pct)


def candidate_fingerprint(candidate: dict[str, Any], plan: dict[str, Any], entry_price: Decimal) -> dict[str, Any]:
    latency = candidate.get("latency") if isinstance(candidate.get("latency"), dict) else {}
    flow = plan_flow_state(plan)
    entry_pct = entry_position_in_candle_pct(plan, entry_price)
    entry_bucket = score_bucket(entry_pct, (35.0, 70.0), ("lower_candle", "mid_candle", "upper_candle"))
    slip_bucket = score_bucket(candidate.get("entry_adverse_drift_pct"), (-0.05, 0.20), ("favorable_slip", "normal_slip", "adverse_slip"))
    latency_seconds = latency.get("source_to_decision_seconds")
    if latency_seconds is None:
        latency_seconds = latency.get("source_to_v4_start_seconds")
    latency_bucket = score_bucket(latency_seconds, (10.0, 60.0), ("fast", "normal_latency", "slow_latency"))
    key = "|".join([
        str(plan.get("engine") or candidate.get("engine") or "unknown"),
        str(plan.get("timeframe") or candidate.get("timeframe") or "unknown"),
        str(plan.get("side") or candidate.get("side") or "unknown"),
        flow,
        entry_bucket,
        slip_bucket,
        latency_bucket,
    ])
    engine = str(plan.get("engine") or candidate.get("engine") or "unknown")
    timeframe = str(plan.get("timeframe") or candidate.get("timeframe") or "unknown")
    side = str(plan.get("side") or candidate.get("side") or "unknown")
    corr_ctx = correlation_context_values(plan)
    primary_anchor = str(corr_ctx.get("primary_market_anchor") or "missing")
    btc_context = str(corr_ctx.get("btc_context") or "missing")
    eth_context = str(corr_ctx.get("eth_context") or "missing")
    return {
        "key": key,
        "engine": engine,
        "timeframe": timeframe,
        "side": side,
        "flow": flow,
        "policy_key": " × ".join([engine, timeframe, side]),
        "engine_x_side_key": " × ".join([engine, side]),
        "engine_x_flow_key": " × ".join([engine, flow]),
        "primary_market_anchor_x_engine_key": " × ".join([primary_anchor, engine]),
        "primary_market_anchor_x_side_key": " × ".join([primary_anchor, side]),
        "btc_context_x_engine_key": " × ".join([btc_context, engine]),
        "btc_context_x_side_key": " × ".join([btc_context, side]),
        "eth_context_x_engine_key": " × ".join([eth_context, engine]),
        "eth_context_x_side_key": " × ".join([eth_context, side]),
        "primary_market_anchor": primary_anchor,
        "btc_context": btc_context,
        "eth_context": eth_context,
        "anchor_context": str(corr_ctx.get("anchor_context") or "missing"),
        "entry_position_in_candle_pct": entry_pct,
        "entry_bucket": entry_bucket,
        "slippage_bucket": slip_bucket,
        "latency_seconds": latency_seconds,
        "latency_bucket": latency_bucket,
    }


def fingerprint_risk_adjustment(settings: dict[str, Any], fingerprint: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("fingerprint_risk_router") if isinstance(settings.get("fingerprint_risk_router"), dict) else {}
    if not cfg.get("enabled"):
        return {"enabled": False, "multiplier": Decimal("1"), "reason": "disabled", "fingerprint": fingerprint}
    advice_path = Path(cfg.get("advice_path") or settings.get("execution_policy_advice_path") or "")
    advice = read_json(advice_path, {}) if advice_path else {}
    key = str(fingerprint.get("key") or "")
    scope_keys = {
        "policy": fingerprint.get("policy_key"),
        "engine_x_side": fingerprint.get("engine_x_side_key"),
        "engine_x_flow": fingerprint.get("engine_x_flow_key"),
        "primary_market_anchor_x_engine": fingerprint.get("primary_market_anchor_x_engine_key"),
        "primary_market_anchor_x_side": fingerprint.get("primary_market_anchor_x_side_key"),
        "btc_context_x_engine": fingerprint.get("btc_context_x_engine_key"),
        "btc_context_x_side": fingerprint.get("btc_context_x_side_key"),
        "eth_context_x_engine": fingerprint.get("eth_context_x_engine_key"),
        "eth_context_x_side": fingerprint.get("eth_context_x_side_key"),
    }
    reduce_mult = dec(cfg.get("reduce_multiplier"), "0.5")
    boost_mult = dec(cfg.get("boost_multiplier"), "1.5")

    def row_multiplier(section: str, fallback: Decimal, row: dict[str, Any]) -> Decimal:
        row_mult = dec(row.get("risk_multiplier"), str(fallback))
        if section in {"hard_blocks", "risk_reductions", "probe_candidates"}:
            return min(fallback, row_mult)
        return fallback

    for section, multiplier, reason in (
        ("probe_candidates", reduce_mult, "probe_fingerprint_risk_reduced"),
        ("hard_blocks", reduce_mult, "bad_fingerprint_risk_reallocated"),
        ("risk_reductions", reduce_mult, "bad_fingerprint_risk_reduced"),
        ("allow_normal", boost_mult, "good_fingerprint_risk_boosted"),
    ):
        rows = advice.get(section) if isinstance(advice.get(section), list) else []
        for row in rows:
            if row.get("scope") == "fingerprint" and str(row.get("key") or "") == key:
                return {
                    "enabled": True,
                    "multiplier": row_multiplier(section, multiplier, row),
                    "reason": reason,
                    "matched_section": section,
                    "matched": row,
                    "fingerprint": fingerprint,
                }
            row_scope = str(row.get("scope") or "")
            expected_key = scope_keys.get(row_scope)
            if expected_key and str(row.get("key") or "") == str(expected_key):
                return {
                    "enabled": True,
                    "multiplier": row_multiplier(section, multiplier, row),
                    "reason": reason.replace("fingerprint", row_scope),
                    "matched_section": section,
                    "matched": row,
                    "fingerprint": fingerprint,
                }
    return {"enabled": True, "multiplier": Decimal("1"), "reason": "no_fingerprint_match", "fingerprint": fingerprint}


def sentiment_risk_adjustment(settings: dict[str, Any], side: str) -> dict[str, Any]:
    cfg = settings.get("market_sentiment_risk_router") if isinstance(settings.get("market_sentiment_risk_router"), dict) else {}
    if not cfg.get("enabled"):
        return {"enabled": False, "multiplier": Decimal("1"), "reason": "disabled"}
    report_path = Path(cfg.get("advice_path") or "")
    report = read_json(report_path, {}) if report_path else {}
    source = report.get("market_data_source") if isinstance(report.get("market_data_source"), dict) else {}
    decision = report.get("decision") if isinstance(report.get("decision"), dict) else {}
    quality = decision.get("quality") if isinstance(decision.get("quality"), dict) else {}
    invalid_reasons: list[str] = []
    if source.get("environment") != "binance_futures_live":
        invalid_reasons.append("source_not_live_binance_futures")
    if report.get("fetch_error"):
        invalid_reasons.append("source_fetch_error")
    if report.get("eligible_for_v4_risk_router") is not True:
        invalid_reasons.append("report_not_router_eligible")
    if quality.get("status") != "usable":
        invalid_reasons.append("report_quality_not_usable")
    valid_until = str(report.get("valid_until") or "")
    try:
        if not valid_until or datetime.fromisoformat(valid_until.replace("Z", "+00:00")) <= datetime.now(timezone.utc):
            invalid_reasons.append("report_expired")
    except Exception:
        invalid_reasons.append("report_valid_until_invalid")
    if invalid_reasons:
        return {
            "enabled": True,
            "multiplier": Decimal("1"),
            "reason": "market_sentiment_fail_safe_neutral",
            "invalid_reasons": invalid_reasons,
            "report_updated_at": report.get("updated_at"),
            "market_bias": decision.get("market_bias"),
            "confidence": decision.get("confidence"),
        }
    multipliers = decision.get("risk_multipliers") if isinstance(decision.get("risk_multipliers"), dict) else {}
    raw_mult = multipliers.get(str(side).lower())
    if raw_mult is None:
        defaults = cfg.get("default_multipliers") if isinstance(cfg.get("default_multipliers"), dict) else {}
        raw_mult = defaults.get(str(side).lower(), "1")
    multiplier = dec(raw_mult, "1")
    min_multiplier = dec(cfg.get("min_multiplier"), "0.1")
    max_multiplier = dec(cfg.get("max_multiplier"), "1.5")
    multiplier = max(min_multiplier, min(max_multiplier, multiplier))
    return {
        "enabled": True,
        "multiplier": multiplier,
        "reason": "market_sentiment_side_multiplier",
        "report_updated_at": report.get("updated_at"),
        "market_bias": decision.get("market_bias"),
        "confidence": decision.get("confidence"),
        "score": decision.get("score"),
        "notes": decision.get("notes") or [],
        "raw_side_multiplier": raw_mult,
    }


def unknown_sentiment_overlay_adjustment(
    settings: dict[str, Any],
    side: str,
    risk_adjustment: dict[str, Any],
    sentiment_adjustment: dict[str, Any],
) -> dict[str, Any]:
    cfg = settings.get("market_sentiment_risk_router") if isinstance(settings.get("market_sentiment_risk_router"), dict) else {}
    overlay = cfg.get("unknown_or_neutral_overlay") if isinstance(cfg.get("unknown_or_neutral_overlay"), dict) else {}
    if not overlay.get("enabled"):
        return {"enabled": False, "multiplier": Decimal("1"), "reason": "disabled"}
    if str(risk_adjustment.get("reason") or "") != "no_fingerprint_match":
        return {"enabled": True, "multiplier": Decimal("1"), "reason": "known_fingerprint_passthrough"}

    confidence = dec(sentiment_adjustment.get("confidence"), "0")
    min_confidence = dec(overlay.get("min_confidence"), "0.65")
    market_bias = str(sentiment_adjustment.get("market_bias") or "").lower()
    side = str(side or "").lower()
    if confidence < min_confidence or market_bias not in {"long", "short"}:
        return {
            "enabled": True,
            "multiplier": Decimal("1"),
            "reason": "sentiment_not_directional_enough",
            "market_bias": market_bias,
            "confidence": str(confidence),
        }

    conflict = (market_bias == "short" and side == "long") or (market_bias == "long" and side == "short")
    if conflict:
        return {
            "enabled": True,
            "multiplier": Decimal("1"),
            "reason": "unknown_conflicts_with_sentiment_side_multiplier_only",
            "market_bias": market_bias,
            "confidence": str(confidence),
        }

    # Unknown signals aligned with a strong directional market may trade, but should
    # not receive full neutral size until their fingerprint proves itself.
    max_aligned_penalty = dec(overlay.get("aligned_max_penalty"), "0.25")
    multiplier = Decimal("1") - (max_aligned_penalty * confidence)
    min_aligned = dec(overlay.get("aligned_min_multiplier"), "0.70")
    multiplier = max(min_aligned, min(Decimal("1"), multiplier))
    return {
        "enabled": True,
        "multiplier": multiplier,
        "reason": "unknown_aligned_with_sentiment_learning_size",
        "market_bias": market_bias,
        "confidence": str(confidence),
        "aligned_max_penalty": str(max_aligned_penalty),
    }


def market_shock_overlay_adjustment(
    settings: dict[str, Any],
    side: str,
    risk_adjustment: dict[str, Any],
    sentiment_adjustment: dict[str, Any],
) -> dict[str, Any]:
    cfg = settings.get("market_sentiment_risk_router") if isinstance(settings.get("market_sentiment_risk_router"), dict) else {}
    shock = cfg.get("market_shock_overlay") if isinstance(cfg.get("market_shock_overlay"), dict) else {}
    if not shock.get("enabled"):
        return {"enabled": False, "multiplier": Decimal("1"), "reason": "disabled"}

    report_path = Path(cfg.get("advice_path") or "")
    report = read_json(report_path, {}) if report_path else {}
    breadth = report.get("binance_futures_24h") if isinstance(report.get("binance_futures_24h"), dict) else {}
    universe = report.get("v4_symbol_universe_24h") if isinstance(report.get("v4_symbol_universe_24h"), dict) else {}
    negative_pct = max(dec(breadth.get("negative_pct"), "0"), dec(universe.get("negative_pct"), "0"))
    avg_change_pct = min(dec(breadth.get("avg_change_pct"), "0"), dec(universe.get("avg_change_pct"), "0"))
    min_negative_pct = dec(shock.get("negative_pct_threshold"), "85")
    max_avg_change_pct = dec(shock.get("avg_change_pct_threshold"), "-5")
    min_confidence = dec(shock.get("min_confidence"), "0.75")
    confidence = dec(sentiment_adjustment.get("confidence"), "0")
    market_bias = str(sentiment_adjustment.get("market_bias") or "").lower()
    side = str(side or "").lower()

    active = negative_pct >= min_negative_pct and avg_change_pct <= max_avg_change_pct and confidence >= min_confidence and market_bias in {"long", "short"}
    base = {
        "enabled": True,
        "active": active,
        "market_bias": market_bias,
        "confidence": str(confidence),
        "negative_pct": str(negative_pct),
        "avg_change_pct": str(avg_change_pct),
        "negative_pct_threshold": str(min_negative_pct),
        "avg_change_pct_threshold": str(max_avg_change_pct),
    }
    if not active:
        return {**base, "multiplier": Decimal("1"), "reason": "shock_not_active"}

    conflict = (market_bias == "short" and side == "long") or (market_bias == "long" and side == "short")
    if conflict:
        return {**base, "multiplier": dec(shock.get("conflict_multiplier"), "0.20"), "reason": "market_shock_conflict_side_reduced"}

    positive = (
        dec(risk_adjustment.get("multiplier"), "1") > Decimal("1")
        or str(risk_adjustment.get("matched_section") or "") == "allow_normal"
        or str(risk_adjustment.get("reason") or "").startswith("good_")
    )
    if positive:
        return {**base, "multiplier": dec(shock.get("positive_fingerprint_multiplier"), "1"), "reason": "market_shock_positive_fingerprint_passthrough"}

    if str(risk_adjustment.get("reason") or "") == "no_fingerprint_match":
        return {**base, "multiplier": dec(shock.get("aligned_unknown_multiplier"), "0.70"), "reason": "market_shock_aligned_unknown_learning_size"}

    return {**base, "multiplier": dec(shock.get("aligned_non_positive_multiplier"), "0.80"), "reason": "market_shock_aligned_non_positive_reduced"}


def shadow_context_overlay_adjustment(
    settings: dict[str, Any],
    plan: dict[str, Any],
    risk_adjustment: dict[str, Any],
    shadow_context_adjustment: dict[str, Any],
) -> dict[str, Any]:
    cfg = settings.get("shadow_context_risk_router") if isinstance(settings.get("shadow_context_risk_router"), dict) else {}
    if not cfg.get("enabled"):
        return {"enabled": False, "multiplier": Decimal("1"), "reason": "disabled"}
    corr_ctx = correlation_context_values(plan)
    primary = corr_ctx.get("primary_market_anchor")
    btc = corr_ctx.get("btc_context")
    eth = corr_ctx.get("eth_context")
    if primary != "missing" or btc != "missing" or eth != "missing":
        return {
            "enabled": True,
            "multiplier": Decimal("1"),
            "reason": "anchor_context_available",
            "primary_market_anchor": primary,
            "btc_context": btc,
            "eth_context": eth,
            "anchor_context": corr_ctx.get("anchor_context"),
            "shadow_context_adjustment": shadow_context_adjustment,
        }

    positive = (
        dec(risk_adjustment.get("multiplier"), "1") > Decimal("1")
        or str(risk_adjustment.get("matched_section") or "") == "allow_normal"
        or str(risk_adjustment.get("reason") or "").startswith("good_")
    )
    if positive and not cfg.get("apply_to_positive_fingerprints", False):
        return {
            "enabled": True,
            "multiplier": Decimal("1"),
            "reason": "missing_anchor_positive_fingerprint_passthrough",
            "shadow_context_adjustment": shadow_context_adjustment,
        }
    return {
        "enabled": True,
        "multiplier": dec(cfg.get("missing_context_multiplier"), "0.70"),
        "reason": "missing_anchor_context_reduced",
        "shadow_context_adjustment": shadow_context_adjustment,
    }


def max_loss_cap_adjustment(settings: dict[str, Any], plan: dict[str, Any], entry_price: Decimal, base_margin: Decimal) -> dict[str, Any]:
    cfg = settings.get("max_loss_cap") if isinstance(settings.get("max_loss_cap"), dict) else {}
    if not cfg.get("enabled"):
        return {"enabled": False, "max_leverage": None, "reason": "disabled"}
    max_loss = dec(cfg.get("max_loss_usdt"), "0")
    stop = dec(plan.get("stop"), "0")
    if max_loss <= 0 or entry_price <= 0 or stop <= 0 or base_margin <= 0:
        return {"enabled": True, "max_leverage": None, "reason": "insufficient_inputs", "max_loss_usdt": str(max_loss)}
    risk_pct = abs(entry_price - stop) / entry_price
    if risk_pct <= 0:
        return {"enabled": True, "max_leverage": None, "reason": "zero_risk_distance", "max_loss_usdt": str(max_loss)}
    capped_notional = max_loss / risk_pct
    cap_leverage = int((capped_notional / base_margin).to_integral_value(rounding=ROUND_DOWN))
    min_leverage = int(cfg.get("min_leverage", 1))
    cap_leverage = max(0, cap_leverage)
    if cap_leverage < min_leverage:
        return {
            "enabled": True,
            "max_leverage": 0,
            "reason": "max_loss_cap_below_min_leverage",
            "max_loss_usdt": str(max_loss),
            "risk_pct": str(risk_pct),
            "capped_notional_usdt": str(capped_notional),
            "min_leverage": min_leverage,
        }
    return {
        "enabled": True,
        "max_leverage": cap_leverage,
        "reason": "max_loss_cap_applied",
        "max_loss_usdt": str(max_loss),
        "risk_pct": str(risk_pct),
        "capped_notional_usdt": str(capped_notional),
    }


def max_loss_cap_entry_preflight(settings: dict[str, Any], intent: dict[str, Any], book: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("max_loss_cap") if isinstance(settings.get("max_loss_cap"), dict) else {}
    if not cfg.get("enabled", False):
        return {"ok": True, "enabled": False, "reason": "disabled"}
    mode = str(cfg.get("mode") or "").lower()
    if mode == "post_fill_stop_cap":
        return {"ok": True, "enabled": True, "reason": "post_fill_stop_cap_mode", "mode": mode}
    plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
    side = str(intent.get("side") or plan.get("side") or "").lower()
    stop = dec(plan.get("stop"), "0")
    quantity = dec(((intent.get("orders") or {}).get("entry") or {}).get("quantity"), "0")
    max_loss = dec(cfg.get("max_loss_usdt"), "0")
    fee_buffer = dec(cfg.get("fee_buffer_usdt"), "0")
    effective_limit = max(Decimal("0"), max_loss - fee_buffer)
    if side not in {"long", "short"} or stop <= 0 or quantity <= 0 or effective_limit <= 0:
        return {
            "ok": False,
            "enabled": True,
            "reason": "max_loss_cap_entry_preflight_missing_inputs",
            "side": side,
            "stop": str(stop),
            "quantity": str(quantity),
            "effective_price_risk_usdt": str(effective_limit),
        }
    if not book.get("ok"):
        return {
            "ok": False,
            "enabled": True,
            "reason": "max_loss_cap_entry_preflight_orderbook_unavailable",
            "orderbook": book,
        }
    entry_type = str(intent.get("entry_type") or "").upper()
    limit_price = dec(((intent.get("orders") or {}).get("entry") or {}).get("price"), "0")
    best_ask = dec(book.get("best_ask"), "0")
    best_bid = dec(book.get("best_bid"), "0")
    is_marketable_limit = False
    if entry_type == "LIMIT" and limit_price > 0:
        is_marketable_limit = (side == "long" and best_ask > 0 and limit_price >= best_ask) or (side == "short" and best_bid > 0 and limit_price <= best_bid)
    if intent_is_bounded_ioc(intent) and limit_price > 0:
        estimated = limit_price
        estimated_source = "bounded_ioc_limit_price"
    elif entry_type == "LIMIT" and limit_price > 0 and not is_marketable_limit:
        estimated = limit_price
        estimated_source = "limit_price"
    else:
        estimated = dec(book.get("best_ask" if side == "long" else "best_bid"), "0")
        estimated_source = "best_quote"
    if estimated <= 0:
        return {
            "ok": False,
            "enabled": True,
            "reason": "max_loss_cap_entry_preflight_missing_estimated_entry",
            "orderbook": book,
        }
    already_breached = (side == "short" and stop <= estimated) or (side == "long" and stop >= estimated)
    risk_usdt = (stop - estimated) * quantity if side == "short" else (estimated - stop) * quantity
    risk_usdt = max(Decimal("0"), risk_usdt)
    if already_breached:
        return {
            "ok": False,
            "enabled": True,
            "reason": "max_loss_cap_entry_preflight_stop_already_breached",
            "side": side,
            "estimated_entry": str(estimated),
            "estimated_source": estimated_source,
            "stop": str(stop),
            "quantity": str(quantity),
            "risk_usdt": str(risk_usdt),
            "effective_price_risk_usdt": str(effective_limit),
        }
    if risk_usdt > effective_limit:
        return {
            "ok": False,
            "enabled": True,
            "reason": "max_loss_cap_entry_preflight_risk_gt_cap",
            "side": side,
            "estimated_entry": str(estimated),
            "estimated_source": estimated_source,
            "stop": str(stop),
            "quantity": str(quantity),
            "risk_usdt": str(risk_usdt),
            "effective_price_risk_usdt": str(effective_limit),
        }
    return {
        "ok": True,
        "enabled": True,
        "reason": "max_loss_cap_entry_preflight_ok",
        "side": side,
        "estimated_entry": str(estimated),
        "estimated_source": estimated_source,
        "stop": str(stop),
        "quantity": str(quantity),
        "risk_usdt": str(risk_usdt),
        "effective_price_risk_usdt": str(effective_limit),
    }


def strategy_ioc_economics_preflight(settings: dict[str, Any], intent: dict[str, Any]) -> dict[str, Any]:
    if not intent_is_bounded_ioc(intent):
        return {"ok": True, "enabled": False, "reason": "not_bounded_ioc"}
    cfg = bounded_ioc_settings(settings)
    if not cfg.get("enabled", True):
        return {"ok": False, "enabled": False, "reason": "bounded_ioc_disabled"}
    plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
    side = str(intent.get("side") or plan.get("side") or "").lower()
    order = ((intent.get("orders") or {}).get("entry") or {})
    entry = dec(order.get("price"), "0")
    stop = dec(plan.get("stop"), "0")
    tp1 = dec(plan.get("tp1"), "0")
    tp2 = dec(plan.get("tp2"), "0")
    qty = dec(order.get("quantity"), "0")
    leverage = int(intent.get("leverage") or 0)
    if side not in {"long", "short"} or min(entry, stop, tp1, tp2, qty) <= 0:
        return {"ok": False, "enabled": True, "reason": "bounded_ioc_economics_missing_inputs"}
    risk_distance = entry - stop if side == "long" else stop - entry
    reward1 = tp1 - entry if side == "long" else entry - tp1
    reward2 = tp2 - entry if side == "long" else entry - tp2
    if min(risk_distance, reward1, reward2) <= 0:
        return {"ok": False, "enabled": True, "reason": "bounded_ioc_invalid_price_geometry"}
    risk_pct = risk_distance / entry * Decimal("100")
    tp1_r = reward1 / risk_distance
    tp2_r = reward2 / risk_distance
    notional = entry * qty
    gross_tp1 = reward1 * qty
    round_trip_cost = notional * dec(cfg.get("round_trip_cost_rate"), "0.0026")
    tp1_net = gross_tp1 - round_trip_cost
    checks = {
        "entry_bound": str(entry),
        "stop": str(stop),
        "tp1": str(tp1),
        "tp2": str(tp2),
        "quantity": str(qty),
        "notional_usdt": str(notional),
        "risk_pct": str(risk_pct),
        "tp1_r": str(tp1_r),
        "tp2_r": str(tp2_r),
        "tp1_gross_usdt": str(gross_tp1),
        "round_trip_cost_usdt": str(round_trip_cost),
        "tp1_net_usdt": str(tp1_net),
        "leverage": leverage,
    }
    failures: list[str] = []
    if risk_pct > dec(cfg.get("max_risk_pct"), "3.5"):
        failures.append("risk_pct")
    if tp1_r < dec(cfg.get("min_tp1_r"), "1.25"):
        failures.append("tp1_r")
    if tp2_r < dec(cfg.get("min_tp2_r"), "2.0"):
        failures.append("tp2_r")
    if tp1_net < dec(cfg.get("min_tp1_net_usdt"), "0.5"):
        failures.append("tp1_net_usdt")
    if leverage > int(cfg.get("max_leverage") or 10):
        failures.append("leverage")
    return {
        "ok": not failures,
        "enabled": True,
        "reason": "bounded_ioc_economics_ok" if not failures else "bounded_ioc_economics_failed",
        "failed_checks": failures,
        "checks": checks,
    }


def entry_quality_risk_penalty(settings: dict[str, Any], candidate: dict[str, Any], timeframe: str) -> dict[str, Any]:
    cfg = settings.get("entry_quality_risk_penalty") if isinstance(settings.get("entry_quality_risk_penalty"), dict) else {}
    if not cfg.get("enabled", False):
        return {"enabled": False, "multiplier": "1", "reason": "disabled"}
    drift = dec(candidate.get("entry_adverse_drift_pct"), "0")
    if drift <= 0:
        return {
            "enabled": True,
            "active": False,
            "multiplier": "1",
            "reason": "no_adverse_entry_drift",
            "entry_adverse_drift_pct": str(drift),
        }
    soft_map = cfg.get("soft_adverse_drift_pct_by_timeframe") if isinstance(cfg.get("soft_adverse_drift_pct_by_timeframe"), dict) else {}
    hard_map = cfg.get("hard_adverse_drift_pct_by_timeframe") if isinstance(cfg.get("hard_adverse_drift_pct_by_timeframe"), dict) else {}
    soft = dec(soft_map.get(timeframe), str(soft_map.get("default", "0.20")))
    hard = dec(hard_map.get(timeframe), str(hard_map.get("default", "0.50")))
    soft_mult = dec(cfg.get("soft_multiplier"), "0.70")
    hard_mult = dec(cfg.get("hard_multiplier"), "0.40")
    if hard > 0 and drift >= hard:
        return {
            "enabled": True,
            "active": True,
            "severity": "hard",
            "multiplier": str(hard_mult),
            "reason": "hard_adverse_entry_drift_penalty",
            "entry_adverse_drift_pct": str(drift),
            "threshold_pct": str(hard),
            "allow_lower_min_leverage": bool(cfg.get("allow_lower_min_leverage", True)),
            "min_leverage_floor": int(cfg.get("min_leverage_floor", 1) or 1),
        }
    if soft > 0 and drift >= soft:
        return {
            "enabled": True,
            "active": True,
            "severity": "soft",
            "multiplier": str(soft_mult),
            "reason": "soft_adverse_entry_drift_penalty",
            "entry_adverse_drift_pct": str(drift),
            "threshold_pct": str(soft),
            "allow_lower_min_leverage": bool(cfg.get("allow_lower_min_leverage", True)),
            "min_leverage_floor": int(cfg.get("min_leverage_floor", 1) or 1),
        }
    return {
        "enabled": True,
        "active": False,
        "multiplier": "1",
        "reason": "below_adverse_entry_drift_penalty_threshold",
        "entry_adverse_drift_pct": str(drift),
        "soft_threshold_pct": str(soft),
        "hard_threshold_pct": str(hard),
    }


def build_intent(settings: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    risk = settings.get("risk") or {}
    plan = candidate.get("source_plan") if isinstance(candidate.get("source_plan"), dict) else candidate
    chronos_consensus = build_chronos_consensus(candidate if isinstance(candidate.get("chronos_consensus"), dict) else plan)
    symbol = str(candidate.get("symbol") or plan.get("symbol") or "").upper()
    side = str(candidate.get("side") or plan.get("side") or "").lower()
    configured_entry_mode = str(settings.get("entry_mode") or "").lower()
    strategy_origin = matches_v4_strategy_contract(plan)
    entry_type = str(candidate.get("entry_type") or "LIMIT").upper()
    if not strategy_origin and configured_entry_mode in {"market", "market_first"}:
        entry_type = "MARKET"
    entry_execution_model = str(
        candidate.get("entry_execution_model")
        or plan.get("entry_execution_model")
        or ""
    )
    entry_price = dec(candidate.get("entry_price") or plan.get("entry"))
    base_margin = dec(risk.get("default_margin_usdt"), "10")
    base_leverage = int(risk.get("leverage", 10))
    rules = load_symbol_rules(settings).get(symbol, {})
    step = (
        rules.get("limit_step_size", Decimal("0"))
        if entry_type == "LIMIT"
        else rules.get("market_step_size", rules.get("step_size", Decimal("0")))
    )
    min_qty = (
        rules.get("limit_min_qty", Decimal("0"))
        if entry_type == "LIMIT"
        else rules.get("market_min_qty", rules.get("min_qty", Decimal("0")))
    )
    tick = rules.get("tick_size", Decimal("0"))
    plan, structure_stop_validation = structure_stop_contract(settings, candidate, plan, entry_price, tick)
    if plan is not candidate.get("source_plan"):
        candidate = dict(candidate)
        if isinstance(candidate.get("source_plan"), dict):
            candidate["source_plan"] = plan
    phash = plan_hash(plan)
    plan, shadow_context_adjustment = enrich_plan_with_shadow_context(settings, plan, phash)
    fingerprint = candidate_fingerprint(candidate, plan, entry_price)
    risk_adjustment = fingerprint_risk_adjustment(settings, fingerprint)
    sentiment_adjustment = sentiment_risk_adjustment(settings, side)
    unknown_overlay_adjustment = unknown_sentiment_overlay_adjustment(settings, side, risk_adjustment, sentiment_adjustment)
    market_shock_adjustment = market_shock_overlay_adjustment(settings, side, risk_adjustment, sentiment_adjustment)
    shadow_context_overlay = shadow_context_overlay_adjustment(settings, plan, risk_adjustment, shadow_context_adjustment)
    timeframe = str(plan.get("timeframe") or candidate.get("timeframe") or "").lower()
    entry_quality_adjustment = entry_quality_risk_penalty(settings, candidate, timeframe)
    fingerprint_multiplier = dec(risk_adjustment.get("multiplier"), "1")
    sentiment_multiplier = dec(sentiment_adjustment.get("multiplier"), "1")
    unknown_overlay_multiplier = dec(unknown_overlay_adjustment.get("multiplier"), "1")
    market_shock_multiplier = dec(market_shock_adjustment.get("multiplier"), "1")
    shadow_context_multiplier = dec(shadow_context_overlay.get("multiplier"), "1")
    entry_quality_multiplier = dec(entry_quality_adjustment.get("multiplier"), "1")
    stop_cap_experiment_cfg = settings.get("negative_stop_cap_experiment") if isinstance(settings.get("negative_stop_cap_experiment"), dict) else {}
    matched_section = str(risk_adjustment.get("matched_section") or "")
    stop_cap_sections = set(stop_cap_experiment_cfg.get("sections") or ["risk_reductions", "probe_candidates"])
    stop_cap_experiment_active = bool(
        stop_cap_experiment_cfg.get("enabled")
        and matched_section in stop_cap_sections
        and fingerprint_multiplier < Decimal("1")
    )
    sizing_fingerprint_multiplier = Decimal("1") if stop_cap_experiment_active else fingerprint_multiplier
    raw_risk_multiplier = fingerprint_multiplier * sentiment_multiplier * unknown_overlay_multiplier * market_shock_multiplier * shadow_context_multiplier * entry_quality_multiplier
    sizing_risk_multiplier = sizing_fingerprint_multiplier * sentiment_multiplier * unknown_overlay_multiplier * market_shock_multiplier * shadow_context_multiplier * entry_quality_multiplier
    positive_fingerprint_boost = (
        fingerprint_multiplier > Decimal("1")
        or str(risk_adjustment.get("matched_section") or "") == "allow_normal"
        or str(risk_adjustment.get("reason") or "").startswith("good_")
    )
    stop_cap_risk_reduction_active = bool(
        stop_cap_experiment_cfg.get("enabled")
        and raw_risk_multiplier < Decimal("1")
        and not positive_fingerprint_boost
    )
    leverage_sizing_multiplier = Decimal("1") if stop_cap_risk_reduction_active else sizing_risk_multiplier
    if stop_cap_risk_reduction_active:
        sizing_risk_multiplier = Decimal("1")
        leverage_sizing_multiplier = Decimal("1")
    risk_multiplier = leverage_sizing_multiplier
    if positive_fingerprint_boost and risk_multiplier < Decimal("1"):
        risk_multiplier = Decimal("1")
    base_margin, dynamic_target_risk, dynamic_margin_sizing = strategy_dynamic_margin_selection(
        settings,
        plan,
        base_margin,
        raw_risk_multiplier,
    )
    base_notional = base_margin * Decimal(str(base_leverage))
    max_notional = dec(risk.get("max_notional_usdt"), "100")
    min_notional = dec((settings.get("fingerprint_risk_router") or {}).get("min_notional_usdt"), "10")
    min_leverage = int(risk.get("min_leverage", 1))
    max_leverage = int(risk.get("max_leverage", risk.get("max_router_leverage", 20)))
    max_leverage = strategy_dynamic_leverage_cap(
        dynamic_margin_sizing,
        max_leverage,
    )
    loss_cap_adjustment = max_loss_cap_adjustment(settings, plan, entry_price, base_margin)
    if base_margin > 0 and max_notional > 0:
        max_leverage = min(max_leverage, clamp_int(max_notional / base_margin, 1, max_leverage))
    if base_margin > 0 and min_notional > 0:
        min_leverage = max(min_leverage, clamp_int(min_notional / base_margin, 1, max_leverage))
    if entry_quality_adjustment.get("active") and entry_quality_adjustment.get("allow_lower_min_leverage"):
        min_leverage = max(1, int(entry_quality_adjustment.get("min_leverage_floor") or 1))
    variable_leverage_enabled = bool(risk.get("variable_leverage_enabled", False))
    if loss_cap_adjustment.get("enabled") and loss_cap_adjustment.get("max_leverage") is not None:
        loss_cap_adjustment["entry_leverage_cap_applied"] = False
        loss_cap_adjustment["entry_leverage_cap_skip_reason"] = "fixed_leverage_stop_cap_invariant"
    # 2026-07-09 risk-normalize boyutlandirma (operator karari):
    # 1R islemden isleme 0.8-4.9 USDT oynuyordu ("bir kayip bes kazanci yiyor").
    # Marjin SABIT kalir (10 USDT), boyut KALDIRACLA oynar: buyurken kaldirac artar,
    # kuculurken duser. hedef_notional = hedef_risk / stop_mesafesi. Stoplar degismez.
    rn_cfg = risk.get("risk_normalized_sizing") if isinstance(risk.get("risk_normalized_sizing"), dict) else {}
    risk_normalized_meta = None
    rn_plan_stop = dec(plan.get("stop"), "0")
    if rn_cfg.get("enabled") and entry_price > 0 and rn_plan_stop > 0 and base_margin > 0:
        rn_risk_pct = abs(entry_price - rn_plan_stop) / entry_price
        if rn_risk_pct > 0:
            rn_target_risk = (
                dynamic_target_risk
                if dynamic_target_risk is not None
                else dec(rn_cfg.get("target_risk_usdt"), "1.5")
            )
            rn_min_notional = dec(rn_cfg.get("min_notional_usdt"), "20")
            rn_max_notional = dec(rn_cfg.get("max_notional_usdt"), "150")
            if max_notional > 0:
                rn_max_notional = min(rn_max_notional, max_notional)
            rn_target_notional = rn_target_risk / rn_risk_pct
            rn_target_notional = max(rn_min_notional, min(rn_max_notional, rn_target_notional))
            rn_min_leverage = int(rn_cfg.get("min_leverage", 1))
            effective_leverage = clamp_int(rn_target_notional / base_margin, rn_min_leverage, max_leverage)
            risk_sizing_mode = "fixed_margin_risk_normalized_leverage"
            risk_normalized_meta = {
                "enabled": True,
                "target_risk_usdt": str(rn_target_risk),
                "risk_pct": str(rn_risk_pct),
                "target_notional_usdt": str(rn_target_notional),
                "effective_leverage": effective_leverage,
                "effective_risk_usdt": str(base_margin * Decimal(str(effective_leverage)) * rn_risk_pct),
            }
    if risk_normalized_meta is not None:
        pass
    elif variable_leverage_enabled:
        effective_leverage = clamp_int(Decimal(str(base_leverage)) * risk_multiplier, min_leverage, max_leverage)
        risk_sizing_mode = "fixed_margin_variable_leverage"
    else:
        effective_leverage = clamp_int(Decimal(str(base_leverage)), min_leverage, max_leverage)
        risk_sizing_mode = "fixed_margin_fixed_leverage_stop_cap"
    effective_margin = base_margin
    notional = effective_margin * Decimal(str(effective_leverage))
    rounded_entry_price = ceil_step(entry_price, tick) if side == "short" else floor_step(entry_price, tick)
    quantity = floor_step(notional / entry_price, step) if entry_price > 0 else Decimal("0")
    if quantity <= 0 and min_qty > 0:
        quantity = min_qty
    side_order = "BUY" if side == "long" else "SELL"
    client_id = f"v4e_{phash[:24]}"
    entry_order: dict[str, Any] = {
        "symbol": symbol,
        "side": side_order,
        "type": entry_type,
        "quantity": fmt(quantity),
        "newClientOrderId": client_id,
    }
    if entry_type == "LIMIT":
        entry_order["price"] = fmt_step(rounded_entry_price, tick)
        entry_order["timeInForce"] = settings.get("time_in_force", "GTC")
        if strategy_origin and entry_execution_model == "bounded_marketable_ioc":
            entry_order["newOrderRespType"] = "RESULT"
        elif strategy_origin and entry_execution_model == "passive_retest_gtx":
            entry_order["timeInForce"] = "GTX"
    return {
        "created_at": utc_now(),
        "version": "execution_v4_order_intent_v1",
        "symbol": symbol,
        "side": side,
        "engine": plan.get("engine"),
        "timeframe": plan.get("timeframe"),
        "plan_hash": phash,
        "source_plan_hash": plan.get("source_plan_hash"),
        "source_plan_hash_version": plan.get("source_plan_hash_version"),
        "source_plan_identity_basis": plan.get("source_plan_identity_basis"),
        "execution_identity": plan.get("execution_identity"),
        "execution_identity_version": plan.get("execution_identity_version"),
        "execution_identity_basis": plan.get("execution_identity_basis"),
        "source_signal_created_at": plan.get("source_signal_created_at"),
        "entry_type": entry_type,
        "entry_execution_model": entry_execution_model or None,
        "notional_usdt": str(notional),
        "base_notional_usdt": str(base_notional),
        "effective_notional_usdt": str(notional),
        "base_margin_usdt": str(base_margin),
        "effective_margin_usdt": str(effective_margin),
        "base_leverage": base_leverage,
        "effective_leverage": effective_leverage,
        "risk_sizing_mode": risk_sizing_mode,
        "risk_normalized_sizing": risk_normalized_meta,
        "dynamic_margin_sizing": dynamic_margin_sizing,
        "risk_multiplier": str(risk_multiplier),
        "raw_risk_multiplier": str(raw_risk_multiplier),
        "sizing_risk_multiplier": str(sizing_risk_multiplier),
        "sizing_fingerprint_multiplier": str(sizing_fingerprint_multiplier),
        "negative_stop_cap_experiment": {
            "enabled": bool(stop_cap_experiment_cfg.get("enabled")),
            "active": stop_cap_experiment_active,
            "risk_reduction_active": stop_cap_risk_reduction_active,
            "sections": sorted(stop_cap_sections),
            "matched_section": matched_section,
            "reason": "risk_reduction_leverage_penalty_replaced_by_protection_stop_cap" if stop_cap_risk_reduction_active else "not_applicable",
            "original_fingerprint_multiplier": str(fingerprint_multiplier),
            "sizing_fingerprint_multiplier": str(sizing_fingerprint_multiplier),
            "raw_risk_multiplier_before_experiment": str(raw_risk_multiplier),
            "risk_multiplier_after_experiment": str(risk_multiplier),
        },
        "positive_fingerprint_boost": positive_fingerprint_boost,
        "positive_fingerprint_base_floor_applied": bool(positive_fingerprint_boost and raw_risk_multiplier < Decimal("1")),
        "risk_adjustment": risk_adjustment,
        "fingerprint_risk_adjustment": risk_adjustment,
        "sentiment_risk_adjustment": sentiment_adjustment,
        "unknown_sentiment_overlay_adjustment": unknown_overlay_adjustment,
        "market_shock_overlay_adjustment": market_shock_adjustment,
        "shadow_context_adjustment": shadow_context_adjustment,
        "shadow_context_overlay_adjustment": shadow_context_overlay,
        "entry_quality_risk_penalty_adjustment": entry_quality_adjustment,
        "max_loss_cap_adjustment": loss_cap_adjustment,
        "structure_stop_validation": structure_stop_validation,
        "variable_leverage_enabled": variable_leverage_enabled,
        "chronos_consensus": chronos_consensus,
        "margin_usdt": str(effective_margin),
        "leverage": effective_leverage,
        "margin_type": risk.get("margin_type", "CROSSED"),
        "orders": {"entry": entry_order},
        "source_candidate": candidate,
        "source_plan": plan,
    }


def should_skip_pro_scalp_small_risk(intent: dict[str, Any], settings: dict[str, Any] | None = None) -> str | None:
    engine = str(intent.get("engine") or "")
    timeframe = str(intent.get("timeframe") or "").lower()
    leverage = int(intent.get("leverage") or intent.get("effective_leverage") or 0)

    if not (engine.startswith("pro_scalp_") and timeframe == "5m"):
        return None

    risk = (settings or {}).get("risk") or {}
    min_leverage = int(risk.get("min_leverage", 1))
    max_leverage = int(risk.get("max_leverage", risk.get("max_router_leverage", 20)))
    entry_quality = intent.get("entry_quality_risk_penalty_adjustment") if isinstance(intent.get("entry_quality_risk_penalty_adjustment"), dict) else {}
    entry_quality_floor = int(entry_quality.get("min_leverage_floor") or 1)
    entry_quality_allows_lower_min = bool(
        entry_quality.get("active")
        and entry_quality.get("allow_lower_min_leverage")
        and leverage >= entry_quality_floor
    )

    if leverage < min_leverage and not entry_quality_allows_lower_min:
        return f"pro_scalp_5m_min_leverage_not_met_{leverage}_lt_config_min_{min_leverage}"
    if leverage > max_leverage:
        return f"pro_scalp_5m_max_leverage_exceeded_{leverage}_gt_config_max_{max_leverage}"

    return None


LLM_NO_TRADE_AUTHORITY_TOKENS = {
    "lab_exploration_fallback",
    "llm_returned_no_trade",
    "fallback_has_no_trade_authority",
    "fallback_signal_not_exportable_to_v4",
}


def flatten_text(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, dict):
        out: list[str] = []
        for key, item in value.items():
            out.extend(flatten_text(key))
            out.extend(flatten_text(item))
        return out
    if isinstance(value, (list, tuple, set)):
        out: list[str] = []
        for item in value:
            out.extend(flatten_text(item))
        return out
    return [str(value)]


def intent_is_llm_origin(intent: dict[str, Any]) -> bool:
    """LLM kokenli intent tespiti (live_lane_guard ve maker-first ortak kullanir)."""
    plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
    source_signal = plan.get("source_signal") if isinstance(plan.get("source_signal"), dict) else {}
    return any(
        "llm" in str(value or "").lower()
        for value in (
            plan.get("source_layer"),
            plan.get("producer"),
            plan.get("v4_mirror_source"),
            plan.get("strategy_source"),
            plan.get("v4_quality_authority"),
            source_signal.get("source"),
            intent.get("execution_identity"),
            intent.get("source_plan_hash_version"),
        )
    )


def intent_is_strategy_origin(intent: dict[str, Any]) -> bool:
    plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
    return matches_v4_strategy_contract(plan)


def intent_entry_execution_model(intent: dict[str, Any]) -> str:
    plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
    candidate = intent.get("source_candidate") if isinstance(intent.get("source_candidate"), dict) else {}
    return str(
        intent.get("entry_execution_model")
        or candidate.get("entry_execution_model")
        or plan.get("entry_execution_model")
        or ""
    )


def intent_is_bounded_ioc(intent: dict[str, Any]) -> bool:
    return bool(
        intent_is_strategy_origin(intent)
        and intent_entry_execution_model(intent) == "bounded_marketable_ioc"
    )


def bounded_ioc_settings(settings: dict[str, Any]) -> dict[str, Any]:
    source_cfg = settings.get("strategy_v4_source") if isinstance(settings.get("strategy_v4_source"), dict) else {}
    cfg = source_cfg.get("bounded_ioc") if isinstance(source_cfg.get("bounded_ioc"), dict) else {}
    return {
        "enabled": cfg.get("enabled", True),
        "max_price_band_pct": cfg.get("max_price_band_pct", "0.15"),
        "max_risk_pct": cfg.get("max_risk_pct", "3.5"),
        "min_tp1_r": cfg.get("min_tp1_r", "1.25"),
        "min_tp2_r": cfg.get("min_tp2_r", "2.0"),
        "min_tp1_net_usdt": cfg.get("min_tp1_net_usdt", "0.5"),
        "max_leverage": cfg.get("max_leverage", 10),
        "round_trip_cost_rate": cfg.get("round_trip_cost_rate", "0.0026"),
    }


def classify_ioc_submit_response(intent: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
    if not intent_is_bounded_ioc(intent):
        return {
            "is_bounded_ioc": False,
            "classification": "not_bounded_ioc",
            "protection_required": bool(response.get("ok")),
        }
    data = response.get("data") if isinstance(response.get("data"), dict) else {}
    executed = dec(data.get("executedQty"), "0")
    original = dec(data.get("origQty") or ((intent.get("orders") or {}).get("entry") or {}).get("quantity"), "0")
    if not response.get("ok"):
        classification = "submit_failed"
    elif executed <= 0:
        classification = "ioc_zero_fill_terminal"
    elif original > 0 and executed < original:
        classification = "ioc_partial_fill"
    else:
        classification = "ioc_full_fill"
    return {
        "is_bounded_ioc": True,
        "classification": classification,
        "executed_qty": str(executed),
        "original_qty": str(original),
        "protection_required": bool(response.get("ok") and executed > 0),
        "terminal": bool(response.get("ok")),
    }


def reconcile_ioc_submit_outcome(
    client: BinanceClient,
    intent: dict[str, Any],
    response: dict[str, Any],
) -> dict[str, Any]:
    outcome = classify_ioc_submit_response(intent, response)
    if not outcome.get("is_bounded_ioc"):
        return outcome
    data = response.get("data") if isinstance(response.get("data"), dict) else {}
    ack_status = str(data.get("status") or "").upper()
    if response.get("ok") and ack_status in {"FILLED", "EXPIRED", "EXPIRED_IN_MATCH", "CANCELED"}:
        executed = dec(outcome.get("executed_qty"), "0")
        original = dec(outcome.get("original_qty"), "0")
        if executed <= 0:
            classification = "ioc_zero_fill_ack_terminal"
        elif original > 0 and executed < original:
            classification = "ioc_partial_fill_ack_terminal"
        else:
            classification = "ioc_full_fill_ack_terminal"
        return {
            **outcome,
            "classification": classification,
            "terminal": True,
            "protection_required": executed > 0,
            "reconciliation_source": "terminal_submit_ack",
            "position_risk_ok": None,
            "exchange_position_amt": None,
            "position_direction_matches": None,
            "open_orders_check_ok": None,
            "resting_entry_order_count": 0,
            "resting_entry_cancel_response": None,
        }
    symbol = str(intent.get("symbol") or "").upper()
    side = str(intent.get("side") or "").lower()
    client_id = str((((intent.get("orders") or {}).get("entry") or {}).get("newClientOrderId") or ""))
    ack_fill = dec(outcome.get("executed_qty"), "0") > 0
    position_res: dict[str, Any] = {}
    position_amt = Decimal("0")
    direction_matches = False
    attempts = 3 if ack_fill else 1
    for attempt in range(attempts):
        position_res = client.position_risk(symbol)
        rows = position_res.get("data") if position_res.get("ok") and isinstance(position_res.get("data"), list) else []
        position_amt = Decimal("0")
        for row in rows:
            if str(row.get("symbol") or "").upper() == symbol:
                position_amt = dec(row.get("positionAmt"), "0")
                if position_amt != 0:
                    break
        direction_matches = (side == "long" and position_amt > 0) or (side == "short" and position_amt < 0)
        if direction_matches or not ack_fill:
            break
        if attempt + 1 < attempts:
            time.sleep(0.15)

    open_orders_res = client.open_orders(symbol)
    open_rows = open_orders_res.get("data") if open_orders_res.get("ok") and isinstance(open_orders_res.get("data"), list) else []
    resting = [
        row for row in open_rows
        if str(row.get("clientOrderId") or "") == client_id
    ]
    cancel_response = None
    if resting:
        cancel_response = client.signed_delete(
            "/fapi/v1/order",
            {"symbol": symbol, "origClientOrderId": client_id},
        )

    if direction_matches:
        classification = (
            "ioc_full_fill_reconciled"
            if dec(outcome.get("executed_qty"), "0") >= dec(outcome.get("original_qty"), "0") > 0
            else "ioc_partial_or_uncertain_fill_reconciled"
        )
        protection_required = True
    elif ack_fill:
        classification = "ioc_ack_fill_pending_position_visibility"
        protection_required = True
    elif response.get("ok") and position_res.get("ok"):
        classification = "ioc_zero_fill_reconciled"
        protection_required = False
    else:
        classification = "ioc_fill_state_uncertain_protect_reconcile_required"
        protection_required = True
    return {
        **outcome,
        "classification": classification,
        "terminal": True,
        "protection_required": protection_required,
        "position_risk_ok": bool(position_res.get("ok")),
        "exchange_position_amt": str(position_amt),
        "position_direction_matches": direction_matches,
        "open_orders_check_ok": bool(open_orders_res.get("ok")),
        "resting_entry_order_count": len(resting),
        "resting_entry_cancel_response": cancel_response,
    }


def live_lane_guard(settings: dict[str, Any], intent: dict[str, Any]) -> dict[str, Any]:
    """2026-07-11 operator karari: kural motoru kokenli canli giris sadece 4h.

    Ikinci emniyet kemeri - birincil kapi run_decision_once allowed_timeframes.
    LLM kokenli planlar muaf (watch karari 2026-07-17'de ayrica verilecek).
    """
    cfg = settings.get("live_execution_policy") or {}
    if not cfg.get("enabled", False):
        return {"enabled": False, "allow": True, "reason": "policy_disabled"}
    allowed = {str(x).lower() for x in (cfg.get("rule_engine_allowed_timeframes") or ["4h"])}
    if intent_is_strategy_origin(intent):
        strategy_cfg = settings.get("strategy_v4_source") if isinstance(settings.get("strategy_v4_source"), dict) else {}
        strategy_allowed = {
            str(x).lower()
            for x in (strategy_cfg.get("allowed_timeframes") or [])
            if str(x or "").strip()
        }
        timeframe = str(intent.get("timeframe") or "").lower()
        if not strategy_cfg.get("enabled", False):
            return {
                "enabled": True,
                "allow": False,
                "reason": "strategy_v4_source_disabled",
            }
        if timeframe in strategy_allowed:
            return {
                "enabled": True,
                "allow": True,
                "reason": f"strategy_timeframe_allowed:{timeframe}",
                "allowed_timeframes": sorted(strategy_allowed),
            }
        return {
            "enabled": True,
            "allow": False,
            "reason": f"strategy_timeframe_not_allowed:{timeframe}",
            "allowed_timeframes": sorted(strategy_allowed),
        }
    if intent_is_llm_origin(intent):
        return {"enabled": True, "allow": True, "reason": "llm_lane_exempt"}
    timeframe = str(intent.get("timeframe") or "").lower()
    if timeframe in allowed:
        return {"enabled": True, "allow": True, "reason": f"rule_engine_timeframe_allowed:{timeframe}"}
    return {
        "enabled": True,
        "allow": False,
        "reason": f"rule_engine_timeframe_not_allowed:{timeframe}",
        "allowed_timeframes": sorted(allowed),
    }


def llm_trade_authority_guard(intent: dict[str, Any]) -> dict[str, Any]:
    plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
    candidate = intent.get("source_candidate") if isinstance(intent.get("source_candidate"), dict) else {}
    source_signal = plan.get("source_signal") if isinstance(plan.get("source_signal"), dict) else {}
    telemetry = plan.get("llm_telemetry") if isinstance(plan.get("llm_telemetry"), dict) else {}
    risk_profile = plan.get("risk_profile") if isinstance(plan.get("risk_profile"), dict) else {}

    is_llm = any(
        "llm" in str(value or "").lower()
        for value in (
            plan.get("source_layer"),
            plan.get("producer"),
            plan.get("v4_mirror_source"),
            plan.get("strategy_source"),
            plan.get("v4_quality_authority"),
            source_signal.get("source"),
            intent.get("execution_identity"),
            intent.get("source_plan_hash_version"),
        )
    )
    if not is_llm:
        return {"enabled": True, "allow": True, "reason": "not_llm_plan"}

    explicit = plan.get("llm_trade_authority_guard")
    if isinstance(explicit, dict) and explicit.get("allow") is False:
        return {
            "enabled": True,
            "allow": False,
            "reason": explicit.get("reason") or "llm_trade_authority_guard_disallow",
            "source_guard": explicit,
        }

    texts: list[str] = []
    for src in (intent, candidate, plan, telemetry, risk_profile):
        if not isinstance(src, dict):
            continue
        for key in (
            "reason",
            "policy_reasons",
            "quality_reasons",
            "invalidation",
            "no_trade_reasons",
            "summary",
            "entry_timing_label",
            "setup_type",
            "entry_style",
            "_lab_exploration_fallback",
        ):
            texts.extend(flatten_text(src.get(key)))
    lowered = "|".join(texts).lower()
    for token in sorted(LLM_NO_TRADE_AUTHORITY_TOKENS):
        if token in lowered:
            return {
                "enabled": True,
                "allow": False,
                "reason": f"llm_no_trade_authority:{token}",
                "forbidden_token": token,
                "forbidden_tokens": sorted(LLM_NO_TRADE_AUTHORITY_TOKENS),
                "v4_mirror_source": plan.get("v4_mirror_source"),
                "v4_quality_authority": plan.get("v4_quality_authority"),
                "execution_identity": intent.get("execution_identity"),
            }
    return {"enabled": True, "allow": True, "reason": "llm_trade_authority_ok"}



def active_recovery_positions(runtime: Path, settings: dict[str, Any]) -> list[dict[str, Any]]:
    reports = Path(settings.get("reports_dir") or ROOT / "reports")
    lifecycle = read_json(reports / "latest_lifecycle_reconcile.json", {})
    rows = lifecycle.get("positions") if isinstance(lifecycle, dict) else []
    out = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        state = str(row.get("state") or "")
        if state in {"EMERGENCY_STOP_ONLY", "OPEN_UNPROTECTED"}:
            out.append({
                "symbol": row.get("symbol"),
                "state": state,
                "side": row.get("side"),
                "state_reasons": row.get("state_reasons") or [],
                "updated_at": row.get("updated_at"),
            })
    return out


def perf_now_ms() -> int:
    return int(time.perf_counter() * 1000)



def parse_cache_time_for_submit(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None



def is_demo_degraded_hot_path(settings: dict[str, Any]) -> bool:
    demo_cfg = settings.get("demo_degraded_mode_candidate") if isinstance(settings.get("demo_degraded_mode_candidate"), dict) else {}
    return bool(
        settings.get("environment") == "binance_futures_demo"
        and demo_cfg.get("enabled") is True
        and demo_cfg.get("demo_only") is True
        and demo_cfg.get("live_allowed") is False
    )


def submit_exchange_cache_max_age_seconds(settings: dict[str, Any]) -> int:
    demo_hot_path = is_demo_degraded_hot_path(settings)
    demo_floor = int(settings.get("submit_exchange_cache_min_age_seconds_demo_degraded", 15) or 15)
    configured = settings.get("submit_exchange_cache_max_age_seconds")
    try:
        if configured is not None:
            value = max(1, int(configured))
            return max(value, demo_floor) if demo_hot_path else value
    except Exception:
        pass
    if demo_hot_path:
        return max(60, demo_floor)
    return 5


def lifecycle_exchange_cache_for_submit(runtime: Path, max_age_seconds: int = 5) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any]]:
    # Prefer fast hot-path snapshot. It is designed to run in parallel with decision.
    fast = exchange_cache_payload_for_submit(runtime / "fast_exchange_snapshot.json", max_age_seconds, source_kind="fast_exchange_snapshot")
    if fast[0] is not None and fast[1] is not None:
        return fast

    # Fallback to lifecycle cache from manage loop.
    return exchange_cache_payload_for_submit(runtime / "lifecycle_reconcile.json", max_age_seconds, source_kind="lifecycle_reconcile")


def exchange_cache_payload_for_submit(path: Path, max_age_seconds: int = 5, source_kind: str = "unknown") -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any]]:
    status: dict[str, Any] = {
        "enabled": True,
        "source_kind": source_kind,
        "path": str(path),
        "max_age_seconds": max_age_seconds,
        "used": False,
    }

    if not path.exists():
        status["reason"] = "cache_missing"
        return None, None, status

    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        status["reason"] = "cache_bad_json"
        status["error"] = str(exc)
        return None, None, status

    updated_raw = payload.get("updated_at") or payload.get("generated_at")
    updated_at = parse_cache_time_for_submit(updated_raw)
    now = datetime.now(timezone.utc)

    if not updated_at:
        status["reason"] = "cache_missing_updated_at"
        status["updated_at"] = updated_raw
        return None, None, status

    age = (now - updated_at).total_seconds()
    status["updated_at"] = updated_raw
    status["age_seconds"] = round(age, 3)

    if age < 0:
        status["reason"] = "cache_from_future"
        return None, None, status

    if age > max_age_seconds:
        status["reason"] = f"cache_stale_{round(age,3)}s_gt_{max_age_seconds}s"
        return None, None, status

    if source_kind == "fast_exchange_snapshot":
        pos_status = payload.get("position_risk") if isinstance(payload.get("position_risk"), dict) else {}
        order_status = payload.get("open_orders_status") if isinstance(payload.get("open_orders_status"), dict) else {}
        cache_ok = bool(payload.get("ok") and pos_status.get("ok") and order_status.get("ok"))
    else:
        exchange_status = payload.get("exchange_status") if isinstance(payload.get("exchange_status"), dict) else {}
        pos_status = exchange_status.get("position_risk") if isinstance(exchange_status.get("position_risk"), dict) else {}
        order_status = exchange_status.get("open_orders") if isinstance(exchange_status.get("open_orders"), dict) else {}
        cache_ok = bool(pos_status.get("ok") and order_status.get("ok"))

    if not cache_ok:
        status["reason"] = "cache_exchange_status_not_ok"
        status["position_risk_ok"] = pos_status.get("ok")
        status["open_orders_ok"] = order_status.get("ok")
        return None, None, status

    positions = payload.get("positions") if isinstance(payload.get("positions"), list) else []
    open_orders = payload.get("open_orders") if isinstance(payload.get("open_orders"), list) else []

    position_res = {
        "ok": True,
        "http_status": 200,
        "error": None,
        "data": positions,
        "cache_used": True,
        "cache_source": str(path),
        "cache_age_seconds": round(age, 3),
    }
    open_orders_res = {
        "ok": True,
        "http_status": 200,
        "error": None,
        "data": open_orders,
        "cache_used": True,
        "cache_source": str(path),
        "cache_age_seconds": round(age, 3),
    }

    status.update({
        "used": True,
        "reason": "cache_hit",
        "position_count": len(positions),
        "open_order_count": len(open_orders),
    })
    return position_res, open_orders_res, status



def load_prior_intent_dedupe_index(intent_path: Path) -> dict[str, set[Any]]:
    client_ids: set[str] = set()
    plan_keys: set[tuple[str, str, str, str]] = set()

    if not intent_path.exists():
        return {"client_ids": client_ids, "plan_keys": plan_keys}

    try:
        lines = intent_path.read_text(encoding="utf-8-sig", errors="ignore").splitlines()
    except Exception:
        return {"client_ids": client_ids, "plan_keys": plan_keys}

    for line in lines:
        if not line.strip():
            continue

        try:
            row = json.loads(line)
        except Exception:
            continue

        symbol = str(row.get("symbol") or "").upper()
        side = str(row.get("side") or "").lower()
        timeframe = str(row.get("timeframe") or "").lower()
        phash = str(row.get("plan_hash") or "")

        orders = row.get("orders") if isinstance(row.get("orders"), dict) else {}
        entry = orders.get("entry") if isinstance(orders.get("entry"), dict) else {}
        cid = str(entry.get("newClientOrderId") or row.get("newClientOrderId") or row.get("clientOrderId") or "")

        if cid:
            client_ids.add(cid)

        if symbol and side and timeframe and phash:
            plan_keys.add((symbol, side, timeframe, phash))

    return {"client_ids": client_ids, "plan_keys": plan_keys}



def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "v4_submit_entry_once",
        "submitted": False,
        "mode": settings.get("mode"),
        "environment": settings.get("environment"),
        "order_submit_enabled": settings.get("order_submit_enabled"),
    }

    perf_t0 = perf_now_ms()
    perf_steps: list[dict[str, Any]] = []

    def finalize_result(exit_code: int) -> int:
        result["perf_steps"] = perf_steps
        result["perf_total_ms"] = perf_now_ms() - perf_t0
        emit_chain_event(
            "submit_finished",
            chain_id=chain_id_from(result.get("intent") if isinstance(result.get("intent"), dict) else None),
            symbol=(result.get("intent") or {}).get("symbol") if isinstance(result.get("intent"), dict) else None,
            source_file="submit_entry_once.py",
            runtime_dir=runtime,
            status=result.get("status"),
            reasons=result.get("reasons"),
            submitted=result.get("submitted"),
            candidate_count=result.get("candidate_count"),
            submitted_count=result.get("submitted_count"),
            skipped_count=result.get("skipped_count"),
            exit_code=exit_code,
            perf_total_ms=result.get("perf_total_ms"),
        )
        atomic_write(runtime / "entry_submit_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return exit_code
    candidates = load_candidates(settings)
    emit_chain_event(
        "submit_started",
        source_file="submit_entry_once.py",
        runtime_dir=runtime,
        candidate_count=len(candidates),
        order_submit_enabled=settings.get("order_submit_enabled"),
    )
    perf_steps.append({"step": "load_candidates", "candidate_count": len(candidates), "ms_from_start": perf_now_ms() - perf_t0})
    if not candidates:
        result["status"] = "blocked"
        result["reasons"] = ["no_execution_candidate"]
        return finalize_result(2)

    recovery_positions = active_recovery_positions(runtime, settings)
    if recovery_positions:
        result["status"] = "blocked"
        result["reasons"] = ["active_recovery_position_blocks_new_entries"]
        result["candidate_count"] = len(candidates)
        result["recovery_positions"] = recovery_positions
        return finalize_result(2)

    if not settings.get("order_submit_enabled"):
        result["status"] = "prepared_blocked"
        result["reasons"] = ["order_submit_enabled_false"]
        result["candidate_count"] = len(candidates)
        return finalize_result(2)

    client = BinanceClient(settings)
    if not client.has_credentials():
        result["status"] = "blocked"
        result["reasons"] = ["missing_binance_api_credentials"]
        return finalize_result(2)

    cache_step_ms = perf_now_ms()
    submit_cache_max_age = submit_exchange_cache_max_age_seconds(settings)
    cached_position_res, cached_open_orders_res, exchange_cache_status = lifecycle_exchange_cache_for_submit(runtime, max_age_seconds=submit_cache_max_age)
    perf_steps.append({
        "step": "lifecycle_exchange_cache_lookup",
        "ms": perf_now_ms() - cache_step_ms,
        **exchange_cache_status,
    })

    demo_degraded_hot_path = is_demo_degraded_hot_path(settings)
    if cached_position_res is not None and cached_open_orders_res is not None:
        position_res = cached_position_res
        open_orders_res = cached_open_orders_res
        perf_steps.append({
            "step": "exchange_read_source",
            "source": "lifecycle_reconcile_cache",
            "cache_age_seconds": exchange_cache_status.get("age_seconds"),
        })
    else:
        if demo_degraded_hot_path:
            position_res = {"ok": False, "http_status": None, "error": {"code": "skipped_demo_degraded_hot_path", "msg": "positionRisk skipped in demo degraded mode"}}
            perf_steps.append({
                "step": "exchange_position_risk",
                "ms": 0,
                "ok": False,
                "http_status": None,
                "error": position_res.get("error"),
                "skipped": True,
                "reason": "demo_degraded_mode_direct_fallback",
            })
        else:
            step_ms = perf_now_ms()
            position_res = client.position_risk()
            perf_steps.append({
                "step": "exchange_position_risk",
                "ms": perf_now_ms() - step_ms,
                "ok": position_res.get("ok"),
                "http_status": position_res.get("http_status"),
                "error": position_res.get("error"),
            })

        step_ms = perf_now_ms()
        open_orders_res = client.open_orders()
        perf_steps.append({
            "step": "exchange_open_orders",
            "ms": perf_now_ms() - step_ms,
            "ok": open_orders_res.get("ok"),
            "http_status": open_orders_res.get("http_status"),
            "error": open_orders_res.get("error"),
        })
    account_fallback_status: dict[str, Any] | None = None
    fallback_open_positions: list[dict[str, Any]] = []

    demo_degraded_enabled = is_demo_degraded_hot_path(settings)
    if not position_res.get("ok") and not demo_degraded_enabled:
        fallback_open_positions, account_fallback_status = account_position_fallback_for_submit(client)
        if account_fallback_status.get("ok"):
            position_res = dict(position_res)
            position_res["fallback_ok"] = True
            position_res["fallback_source"] = "account_positions"
    elif not position_res.get("ok") and demo_degraded_enabled:
        account_fallback_status = {"ok": False, "source": "account_positions_fallback", "skipped": True, "reason": "demo_degraded_mode_direct_fallback"}


    demo_degraded_status: dict[str, Any] | None = None
    if not position_res.get("ok") and not (position_res.get("fallback_ok") and account_fallback_status and account_fallback_status.get("ok")):
        if demo_degraded_enabled:
            demo_degraded_status = {
                "enabled": True,
                "skipped": True,
                "reason": "skip_slow_demo_degraded_state_in_submit_hot_path",
                "cache_status": exchange_cache_status,
                "notes": "Signal-ready submit must not wait on demo_degraded_state_once.py; keep exchange state warm outside the submit path.",
            }
        else:
            demo_position_res, demo_degraded_status = demo_degraded_submit_fallback.pre_submit_state(runtime, settings)
            if demo_position_res is not None:
                position_res = demo_position_res

    result["pre_submit_exchange_check"] = {
        "position_risk": {
            "ok": position_res.get("ok"),
            "http_status": position_res.get("http_status"),
            "error": position_res.get("error"),
            "fallback_ok": position_res.get("fallback_ok"),
            "fallback_source": position_res.get("fallback_source"),
        },
        "account_positions_fallback": account_fallback_status,
        "demo_degraded_fallback": demo_degraded_status,
        "open_orders": {"ok": open_orders_res.get("ok"), "http_status": open_orders_res.get("http_status"), "error": open_orders_res.get("error")},
    }

    position_read_ok = bool(position_res.get("ok") or (position_res.get("fallback_ok") and account_fallback_status and account_fallback_status.get("ok")))
    if not position_read_ok or not open_orders_res.get("ok"):
        result["status"] = "blocked"
        result["reasons"] = ["pre_submit_exchange_read_failed"]
        return finalize_result(2)

    max_positions = int((settings.get("risk") or {}).get("max_open_positions", 5))
    current_positions = len(fallback_open_positions) if position_res.get("fallback_ok") else active_position_count(position_res)
    current_open_entries = open_entry_order_count(open_orders_res)
    result["pre_submit_exchange_check"]["open_position_count"] = current_positions
    result["pre_submit_exchange_check"]["open_entry_order_count"] = current_open_entries
    remaining_slots = max_positions - current_positions - current_open_entries
    result["pre_submit_exchange_check"]["remaining_slots"] = remaining_slots
    strategy_source_cfg = (
        settings.get("strategy_v4_source")
        if isinstance(settings.get("strategy_v4_source"), dict)
        else {}
    )
    dynamic_margin_cfg = (
        strategy_source_cfg.get("dynamic_margin")
        if isinstance(strategy_source_cfg.get("dynamic_margin"), dict)
        else {}
    )
    strategy_max_slots = int(dynamic_margin_cfg.get("max_concurrent_slots") or max_positions)
    strategy_remaining_slots = strategy_max_slots - current_positions - current_open_entries
    result["pre_submit_exchange_check"]["strategy_dynamic_margin"] = {
        "enabled": dynamic_margin_cfg.get("enabled") is True,
        "max_concurrent_slots": strategy_max_slots,
        "remaining_slots_conservative": strategy_remaining_slots,
        "counting_policy": "all_exchange_positions_plus_open_entries",
    }
    if remaining_slots <= 0:
        result["status"] = "blocked"
        result["reasons"] = [f"max_open_positions_reached_positions_{current_positions}_open_entries_{current_open_entries}_gte_{max_positions}"]
        return finalize_result(2)

    intent_path = Path(settings.get("order_intents_path") or runtime / "order_intents.jsonl")
    prior_intent_dedupe = load_prior_intent_dedupe_index(intent_path)
    prior_client_ids = prior_intent_dedupe.get("client_ids") or set()
    prior_plan_keys = prior_intent_dedupe.get("plan_keys") or set()

    submitted_rows: list[dict[str, Any]] = []
    skipped_rows: list[dict[str, Any]] = []
    seen_symbols: set[str] = set()
    active_symbol_tfs = active_symbol_timeframe_keys(settings)
    submit_exchange_symbol_status_cache: dict[str, dict[str, Any]] = {}
    latest_intent: dict[str, Any] | None = None
    account_margin_capacity_exhausted = False
    for candidate in candidates:
        if remaining_slots <= 0:
            skipped_rows.append({"symbol": candidate.get("symbol"), "engine": candidate.get("engine"), "reason": "remaining_slots_exhausted"})
            continue
        intent = build_intent(settings, candidate)
        symbol = str(intent["symbol"]).upper()
        timeframe = str(intent.get("timeframe") or "").lower()
        client_id = str(intent["orders"]["entry"].get("newClientOrderId") or "")
        row_base = {k: intent.get(k) for k in ("symbol", "side", "engine", "timeframe", "plan_hash", "entry_type", "notional_usdt", "effective_margin_usdt", "leverage", "margin_type", "dynamic_margin_sizing")}
        if intent_is_strategy_origin(intent) and strategy_remaining_slots <= 0:
            skipped_rows.append(
                {
                    **row_base,
                    "reason": "strategy_dynamic_margin_slots_exhausted",
                    "max_concurrent_slots": strategy_max_slots,
                }
            )
            continue
        structure_stop_validation = intent.get("structure_stop_validation") if isinstance(intent.get("structure_stop_validation"), dict) else {}
        lane_guard = live_lane_guard(settings, intent)
        row_base["live_lane_guard"] = lane_guard
        if not lane_guard.get("allow", True):
            skipped_rows.append({
                **row_base,
                "reason": lane_guard.get("reason") or "live_lane_policy_block",
                "failure_class": "live_lane_policy",
                "operation_class": "live_execution_policy",
            })
            seen_symbols.add(symbol)
            continue
        trade_authority = llm_trade_authority_guard(intent)
        row_base["llm_trade_authority_guard"] = trade_authority
        if not trade_authority.get("allow", True):
            record_quality_event(settings, ROOT, "entry_pre_submit_blocked", {
                "symbol": intent.get("symbol"),
                "engine": intent.get("engine"),
                "timeframe": intent.get("timeframe"),
                "side": intent.get("side"),
                "plan_hash": intent.get("plan_hash"),
                "execution_identity": intent.get("execution_identity"),
                "entry_type": intent.get("entry_type"),
                "notional_usdt": intent.get("notional_usdt"),
                "client_order_id": client_id,
                "reason": trade_authority.get("reason"),
                "llm_trade_authority_guard": trade_authority,
            })
            skipped_rows.append({
                **row_base,
                "reason": trade_authority.get("reason") or "llm_trade_authority_disallow",
                "failure_class": "llm_no_trade_authority",
                "operation_class": "source_authority_contract",
            })
            seen_symbols.add(symbol)
            continue

        plan_key = (
            symbol,
            str(intent.get("side") or "").lower(),
            timeframe,
            str(intent.get("plan_hash") or ""),
        )

        if structure_stop_validation.get("proof") == "fail":
            skipped_rows.append({
                **row_base,
                "reason": structure_stop_validation.get("reason") or "structure_stop_validation_failed",
                "structure_stop_validation": structure_stop_validation,
            })
            seen_symbols.add(symbol)
            continue

        if account_margin_capacity_exhausted:
            skipped_rows.append({
                **row_base,
                "reason": "account_margin_capacity_exhausted_after_submit_failure",
                "failure_class": "binance_insufficient_margin_cycle_guard",
            })
            seen_symbols.add(symbol)
            continue

        if client_id and client_id in prior_client_ids:
            skipped_rows.append({
                **row_base,
                "reason": f"duplicate_prior_client_order_id_{client_id}",
                "duplicate_guard": "prior_order_intents_client_id",
            })
            seen_symbols.add(symbol)
            continue

        if plan_key in prior_plan_keys:
            skipped_rows.append({
                **row_base,
                "reason": "duplicate_prior_plan_hash_symbol_side_timeframe",
                "duplicate_guard": "prior_order_intents_plan_key",
                "plan_key": {
                    "symbol": plan_key[0],
                    "side": plan_key[1],
                    "timeframe": plan_key[2],
                    "plan_hash": plan_key[3],
                },
            })
            seen_symbols.add(symbol)
            continue
        loss_cap = intent.get("max_loss_cap_adjustment") if isinstance(intent.get("max_loss_cap_adjustment"), dict) else {}
        pro_scalp_skip_reason = should_skip_pro_scalp_small_risk(intent, settings)
        if pro_scalp_skip_reason:
            skipped_rows.append({
                **row_base,
                "reason": pro_scalp_skip_reason,
                "risk_multiplier": intent.get("risk_multiplier"),
                "raw_risk_multiplier": intent.get("raw_risk_multiplier"),
                "fingerprint_risk_adjustment": intent.get("fingerprint_risk_adjustment"),
                "sentiment_risk_adjustment": intent.get("sentiment_risk_adjustment"),
            })
            seen_symbols.add(symbol)
            continue
        stop_cap_experiment = intent.get("negative_stop_cap_experiment") if isinstance(intent.get("negative_stop_cap_experiment"), dict) else {}
        if loss_cap.get("enabled") and loss_cap.get("max_leverage") == 0 and not (
            stop_cap_experiment.get("active") or stop_cap_experiment.get("risk_reduction_active")
        ):
            skipped_rows.append({**row_base, "reason": "max_loss_cap_below_min_leverage", "max_loss_cap_adjustment": loss_cap})
            seen_symbols.add(symbol)
            continue
        if symbol in seen_symbols:
            skipped_rows.append({**row_base, "reason": "symbol_already_attempted_this_cycle"})
            continue
        if has_symbol_position(position_res, symbol):
            skipped_rows.append({**row_base, "reason": f"symbol_position_already_open_{symbol}"})
            seen_symbols.add(symbol)
            continue
        if (symbol, timeframe) in active_symbol_tfs:
            skipped_rows.append({**row_base, "reason": f"symbol_timeframe_position_already_tracked_{symbol}_{timeframe}"})
            seen_symbols.add(symbol)
            continue
        if has_symbol_open_order(open_orders_res, symbol, client_id):
            skipped_rows.append({**row_base, "reason": f"symbol_entry_order_already_open_{symbol}"})
            seen_symbols.add(symbol)
            continue
        cooldown_reason = reentry_cooldown_reason(settings, intent)
        if cooldown_reason:
            skipped_rows.append({**row_base, "reason": cooldown_reason})
            seen_symbols.add(symbol)
            continue
        exchange_cooldown_reason = exchange_recent_loss_fill_cooldown_reason(client, settings, intent)
        if exchange_cooldown_reason:
            skipped_rows.append({**row_base, "reason": exchange_cooldown_reason})
            seen_symbols.add(symbol)
            continue

        pre_submit_book = orderbook_snapshot(settings, intent["symbol"], intent.get("notional_usdt"), limit=10)
        symbol_rules = load_symbol_rules(settings).get(symbol, {})
        public_demo_rebase = apply_public_demo_rebase(
            settings,
            intent,
            pre_submit_book,
            symbol_rules,
        )
        row_base["public_demo_rebase"] = public_demo_rebase
        if not public_demo_rebase.get("ok"):
            skipped_rows.append({
                **row_base,
                "reason": public_demo_rebase.get("reason") or "public_demo_rebase_failed",
                "failure_class": "public_demo_execution_geometry_unavailable",
            })
            seen_symbols.add(symbol)
            continue
        bounded_ioc = intent_is_bounded_ioc(intent)
        submit_price_adjustment = (
            limit_price_submit_adjustment(settings, intent, pre_submit_book)
            if bounded_ioc
            else None
        )
        if bounded_ioc and submit_price_adjustment.get("reason") != "bounded_ioc_price_applied":
            skipped_rows.append({
                **row_base,
                "reason": submit_price_adjustment.get("reason") or "bounded_ioc_price_adjustment_failed",
                "submit_price_adjustment": submit_price_adjustment,
            })
            seen_symbols.add(symbol)
            continue
        quality_guard = pre_submit_market_quality_guard(settings, intent, pre_submit_book)
        if not quality_guard.get("ok"):
            record_quality_event(settings, ROOT, "entry_pre_submit_blocked", {
                "symbol": intent.get("symbol"),
                "engine": intent.get("engine"),
                "timeframe": intent.get("timeframe"),
                "side": intent.get("side"),
                "plan_hash": intent.get("plan_hash"),
                "entry_type": intent.get("entry_type"),
                "notional_usdt": intent.get("notional_usdt"),
                "client_order_id": client_id,
                "reason": quality_guard.get("reason"),
                "checks": quality_guard.get("checks"),
                "orderbook_at_submit": pre_submit_book,
            })
            skipped_rows.append({**row_base, "reason": quality_guard.get("reason"), "pre_submit_market_quality_guard": quality_guard})
            seen_symbols.add(symbol)
            continue

        ioc_economics = strategy_ioc_economics_preflight(settings, intent)
        row_base["strategy_ioc_economics_preflight"] = ioc_economics
        if not ioc_economics.get("ok"):
            skipped_rows.append({
                **row_base,
                "reason": ioc_economics.get("reason"),
                "strategy_ioc_economics_preflight": ioc_economics,
            })
            seen_symbols.add(symbol)
            continue

        cap_entry_preflight = max_loss_cap_entry_preflight(settings, intent, pre_submit_book)
        if not cap_entry_preflight.get("ok"):
            record_quality_event(settings, ROOT, "entry_pre_submit_blocked", {
                "symbol": intent.get("symbol"),
                "engine": intent.get("engine"),
                "timeframe": intent.get("timeframe"),
                "side": intent.get("side"),
                "plan_hash": intent.get("plan_hash"),
                "entry_type": intent.get("entry_type"),
                "notional_usdt": intent.get("notional_usdt"),
                "client_order_id": client_id,
                "reason": cap_entry_preflight.get("reason"),
                "max_loss_cap_entry_preflight": cap_entry_preflight,
                "orderbook_at_submit": pre_submit_book,
            })
            skipped_rows.append({**row_base, "reason": cap_entry_preflight.get("reason"), "max_loss_cap_entry_preflight": cap_entry_preflight})
            seen_symbols.add(symbol)
            continue

        if not bounded_ioc:
            submit_price_adjustment = limit_price_submit_adjustment(settings, intent, pre_submit_book)
        row_base["submit_price_adjustment"] = submit_price_adjustment

        target_margin_type = str(intent["margin_type"]).upper()

        # This check intentionally runs before gateway margin/leverage readiness:
        # non-TRADING symbols must be blocked before a doomed Binance submit.
        exchange_symbol_preflight = submit_exchange_symbol_status_preflight(client, symbol, submit_exchange_symbol_status_cache)
        row_base["submit_exchange_symbol_preflight"] = exchange_symbol_preflight
        if not exchange_symbol_preflight.get("ready"):
            skipped_rows.append({
                **row_base,
                "reason": exchange_symbol_preflight.get("reason") or "submit_exchange_symbol_not_ready",
                "failure_class": "submit_exchange_symbol_not_ready",
                "operation_class": "exchange_symbol_not_open_for_entry",
                "submit_exchange_symbol_preflight": exchange_symbol_preflight,
            })
            seen_symbols.add(symbol)
            continue

        gateway_preflight = gateway_symbol_settings_preflight(runtime, symbol, target_margin_type, int(intent["leverage"]))
        row_base["gateway_symbol_settings_preflight"] = gateway_preflight

        if not gateway_preflight.get("ready"):
            skipped_rows.append({
                **row_base,
                "reason": gateway_preflight.get("reason") or "gateway_symbol_settings_not_ready",
                "failure_class": "gateway_symbol_settings_not_ready",
                "operation_class": "execution_infrastructure_not_ready",
                "gateway_symbol_settings_preflight": gateway_preflight,
            })
            seen_symbols.add(symbol)
            continue

        prepared_settings = {
            "ready": True,
            "reason": "gateway_symbol_settings_ready",
            "source": "gateway_symbol_settings_state",
            "gateway_symbol_settings_preflight": gateway_preflight,
        }

        symbol_settings_required = bool(settings.get("symbol_settings_required_for_submit", False))
        hotpath_fallback_enabled = bool(settings.get("symbol_settings_hotpath_fallback_enabled", True))
        demo_unverified_submit_allowed = False

        if symbol_settings_required and not prepared_settings.get("ready") and not hotpath_fallback_enabled and not demo_unverified_submit_allowed:
            skipped_rows.append({
                **row_base,
                "reason": "symbol_not_prepared_for_target_leverage",
                "failure_class": "execution_symbol_settings_not_ready",
                "operation_class": "execution_infrastructure_not_ready",
                "prepared_settings": prepared_settings,
            })
            seen_symbols.add(symbol)
            continue

        if prepared_settings.get("ready") or (demo_unverified_submit_allowed and not prepared_settings.get("ready")):
            prepared_source = "symbol_settings_state" if prepared_settings.get("ready") else "demo_unverified_symbol_settings_bypass"
            margin = {"ok": True, "prepared": bool(prepared_settings.get("ready")), "source": prepared_source, "state": prepared_settings}
            margin_verify = {
                "target": target_margin_type,
                "actual": target_margin_type if prepared_settings.get("ready") else None,
                "ok": True,
                "fallback_reason": prepared_source,
                "prepared_settings": prepared_settings,
                "demo_unverified_submit_allowed": demo_unverified_submit_allowed,
            }
            leverage = {
                "ok": True,
                "prepared": bool(prepared_settings.get("ready")),
                "source": prepared_source,
                "state": prepared_settings,
                "target_leverage": int(intent["leverage"]),
                "demo_unverified_submit_allowed": demo_unverified_submit_allowed,
            }
        else:
            margin = client.set_margin_type(intent["symbol"], target_margin_type)

            margin_error = margin.get("error") if isinstance(margin.get("error"), dict) else {}
            if margin_error.get("code") == -1121:
                skipped_rows.append({
                    **row_base,
                    "reason": "margin_set_invalid_symbol",
                    "failure_class": "unsupported_symbol_in_current_exchange_environment",
                    "margin_response": margin,
                    "prepared_settings": prepared_settings,
                })
                seen_symbols.add(symbol)
                continue

            margin_check_res = client.position_risk(symbol)
            actual_margin_type = margin_type_for_symbol(margin_check_res, symbol)

            # Binance Futures demo can return set_margin_type success while positionRisk is unavailable.
            margin_verify_fallback_reason = None
            if target_margin_type == "ISOLATED" and not actual_margin_type and margin.get("already_set"):
                actual_margin_type = "ISOLATED"
                margin_verify_fallback_reason = "margin_already_set_response_accepts_target_isolated"

            demo_degraded_margin_accept = bool(
                settings.get("environment") == "binance_futures_demo"
                and isinstance(settings.get("demo_degraded_mode_candidate"), dict)
                and settings.get("demo_degraded_mode_candidate", {}).get("enabled") is True
                and settings.get("demo_degraded_mode_candidate", {}).get("demo_only") is True
                and settings.get("demo_degraded_mode_candidate", {}).get("live_allowed") is False
            )
            margin_set_ok_for_demo = bool(
                margin.get("ok") is True
                or margin.get("already_set") is True
                or (
                    isinstance(margin.get("error"), dict)
                    and margin.get("error", {}).get("code") == -4046
                )
            )
            if (
                target_margin_type == "ISOLATED"
                and not actual_margin_type
                and demo_degraded_margin_accept
                and margin_set_ok_for_demo
            ):
                actual_margin_type = "ISOLATED"
                margin_verify_fallback_reason = "demo_degraded_accepts_set_margin_response_when_positionRisk_marginType_unknown"

            margin_verify = {
                "target": target_margin_type,
                "actual": actual_margin_type,
                "ok": margin_check_res.get("ok"),
                "http_status": margin_check_res.get("http_status"),
                "error": margin_check_res.get("error"),
                "fallback_reason": margin_verify_fallback_reason,
                "demo_degraded_margin_accept": demo_degraded_margin_accept,
                "margin_set_ok_for_demo": margin_set_ok_for_demo,
                "prepared_settings": prepared_settings,
            }
            if target_margin_type == "ISOLATED" and actual_margin_type != "ISOLATED":
                skipped_rows.append({**row_base, "reason": f"margin_type_not_isolated_actual_{actual_margin_type or 'unknown'}", "margin_response": margin, "margin_verify": margin_verify, "prepared_settings": prepared_settings})
                seen_symbols.add(symbol)
                continue


            leverage = client.set_leverage(intent["symbol"], int(intent["leverage"]))
            if not leverage.get("ok"):
                skipped_rows.append({
                    **row_base,
                    "reason": "leverage_set_failed_or_unknown_no_entry_submit",
                    "failure_class": "pre_submit_leverage_not_confirmed",
                    "leverage_response": leverage,
                    "prepared_settings": prepared_settings,
                })
                append_jsonl(runtime / "order_submit_failures.jsonl", {
                    "created_at": utc_now(),
                    "action": "v4_submit_entry_once",
                    "symbol": intent.get("symbol"),
                    "side": intent.get("side"),
                    "engine": intent.get("engine"),
                    "timeframe": intent.get("timeframe"),
                    "plan_hash": intent.get("plan_hash"),
                    "execution_identity": intent.get("execution_identity"),
                    "entry_type": intent.get("entry_type"),
                    "notional_usdt": intent.get("notional_usdt"),
                    "leverage": intent.get("leverage"),
                    "margin_type": intent.get("margin_type"),
                    "client_order_id": client_id,
                    "request": intent["orders"]["entry"],
                    "margin_response": margin,
                    "margin_verify": margin_verify,
                    "leverage_response": leverage,
                    "prepared_settings": prepared_settings,
                    "failure_class": "pre_submit_leverage_not_confirmed",
                    "reason": "leverage_set_failed_or_unknown_no_entry_submit",
                })
                seen_symbols.add(symbol)
                continue

        emit_chain_event(
            "submit_called",
            chain_id=chain_id_from(intent),
            symbol=symbol,
            source_file="submit_entry_once.py",
            runtime_dir=runtime,
            side=intent.get("side"),
            engine=intent.get("engine"),
            timeframe=intent.get("timeframe"),
            plan_hash=intent.get("plan_hash"),
            client_order_id=client_id,
            entry_type=intent.get("entry_type"),
            notional_usdt=intent.get("notional_usdt"),
            leverage=intent.get("leverage"),
        )
        submit_started_ms = epoch_ms()
        submit_book = pre_submit_book
        submit = client.submit_order(intent["orders"]["entry"])
        submit_ack_ms = epoch_ms()
        submit_latency_ms = submit_ack_ms - submit_started_ms
        emit_chain_event(
            "submit_response_received",
            chain_id=chain_id_from(intent),
            symbol=symbol,
            source_file="submit_entry_once.py",
            runtime_dir=runtime,
            ok=bool(submit.get("ok")),
            http_status=submit.get("http_status"),
            response_status=(submit.get("data") or {}).get("status") if isinstance(submit.get("data"), dict) else None,
            order_id=(submit.get("data") or {}).get("orderId") if isinstance(submit.get("data"), dict) else None,
            client_order_id=client_id,
            submit_latency_ms=submit_latency_ms,
        )
        record_quality_event(settings, ROOT, "entry_submit_ack", {
            "symbol": intent.get("symbol"),
            "engine": intent.get("engine"),
            "timeframe": intent.get("timeframe"),
            "side": intent.get("side"),
            "plan_hash": intent.get("plan_hash"),
            "entry_type": intent.get("entry_type"),
            "notional_usdt": intent.get("notional_usdt"),
            "client_order_id": client_id,
            "submit_started_ms": submit_started_ms,
            "submit_ack_ms": submit_ack_ms,
            "submit_latency_ms": submit_latency_ms,
            "request": intent["orders"]["entry"],
            "response_ok": bool(submit.get("ok")),
            "response_http_status": submit.get("http_status"),
            "response_status": (submit.get("data") or {}).get("status") if isinstance(submit.get("data"), dict) else None,
            "order_id": (submit.get("data") or {}).get("orderId") if isinstance(submit.get("data"), dict) else None,
            "orderbook_at_submit": submit_book,
        })
        failure_reason, failure_class = submit_failure_reason(submit)
        ack_outcome = classify_ioc_submit_response(intent, submit)
        intent_persisted_on_ack = False
        if submit.get("ok") and ack_outcome.get("is_bounded_ioc"):
            intent = {
                **intent,
                "ioc_submit_outcome": {
                    **ack_outcome,
                    "reconciliation_source": "submit_ack_write_ahead",
                },
                "exchange_submit_response": {
                    "status": (submit.get("data") or {}).get("status"),
                    "orderId": (submit.get("data") or {}).get("orderId"),
                    "executedQty": (submit.get("data") or {}).get("executedQty"),
                    "origQty": (submit.get("data") or {}).get("origQty"),
                },
            }
            append_jsonl(intent_path, intent)
            atomic_write(runtime / "latest_order_intent.json", intent)
            latest_intent = intent
            intent_persisted_on_ack = True
        ioc_outcome = reconcile_ioc_submit_outcome(client, intent, submit)
        attempt_recorded = bool(submit.get("ok") or ioc_outcome.get("terminal"))
        submitted_rows.append({
            **row_base,
            "request": intent["orders"]["entry"],
            "submitted": bool(submit.get("ok")),
            "attempt_recorded": attempt_recorded,
            "status": "submitted_ack" if submit.get("ok") else "submit_failed",
            "reason": failure_reason,
            "failure_class": failure_class,
            "ioc_outcome": ioc_outcome,
            "protection_required": ioc_outcome.get("protection_required"),
            "submit_price_adjustment": submit_price_adjustment,
            "margin_response": margin,
            "margin_verify": margin_verify,
            "leverage_response": leverage,
            "response": submit,
            "submit_latency_ms": submit_latency_ms,
            "orderbook_at_submit": submit_book,
        })
        seen_symbols.add(symbol)
        if attempt_recorded:
            if ioc_outcome.get("is_bounded_ioc"):
                intent = {
                    **intent,
                    "ioc_submit_outcome": ioc_outcome,
                    "exchange_submit_response": {
                        "status": (submit.get("data") or {}).get("status"),
                        "orderId": (submit.get("data") or {}).get("orderId"),
                        "executedQty": (submit.get("data") or {}).get("executedQty"),
                        "origQty": (submit.get("data") or {}).get("origQty"),
                    },
                }
            if not intent_persisted_on_ack:
                append_jsonl(intent_path, intent)
            atomic_write(runtime / "latest_order_intent.json", intent)
            latest_intent = intent
            if ioc_outcome.get("protection_required"):
                remaining_slots -= 1
                if intent_is_strategy_origin(intent):
                    strategy_remaining_slots -= 1
        if not submit.get("ok"):
            if failure_reason == "submit_failed_insufficient_margin":
                account_margin_capacity_exhausted = True
            append_jsonl(runtime / "order_submit_failures.jsonl", {
                "created_at": utc_now(),
                "action": "v4_submit_entry_once",
                "symbol": intent.get("symbol"),
                "side": intent.get("side"),
                "engine": intent.get("engine"),
                "timeframe": intent.get("timeframe"),
                "plan_hash": intent.get("plan_hash"),
                "execution_identity": intent.get("execution_identity"),
                "entry_type": intent.get("entry_type"),
                "notional_usdt": intent.get("notional_usdt"),
                "leverage": intent.get("leverage"),
                "margin_type": intent.get("margin_type"),
                "client_order_id": client_id,
                "request": intent["orders"]["entry"],
                "response": submit,
                "submit_latency_ms": submit_latency_ms,
                "submit_price_adjustment": submit_price_adjustment,
                "margin_response": margin,
                "margin_verify": margin_verify,
                "leverage_response": leverage,
                "orderbook_at_submit": submit_book,
                "failure_class": "submit_failed_no_order_intent_written",
                "submit_failure_reason": failure_reason,
                "submit_failure_class": failure_class,
            })

    result.update({
        "status": "submitted_ack" if any(row.get("submitted") for row in submitted_rows) else "blocked",
        "submitted": any(row.get("submitted") for row in submitted_rows),
        "candidate_count": len(candidates),
        "submitted_count": sum(1 for row in submitted_rows if row.get("submitted")),
        "protection_required": any(row.get("protection_required") for row in submitted_rows),
        "protected_fill_count": sum(1 for row in submitted_rows if row.get("protection_required")),
        "attempted_count": len(submitted_rows),
        "skipped_count": len(skipped_rows),
        "remaining_slots_after": remaining_slots,
        "account_margin_capacity_exhausted": account_margin_capacity_exhausted,
        "submissions": submitted_rows,
        "skipped": skipped_rows,
    })
    if not result["submitted"] and submitted_rows:
        result["reasons"] = sorted({str(row.get("reason")) for row in submitted_rows if row.get("reason")})
    if latest_intent:
        result["intent"] = {k: latest_intent.get(k) for k in ("symbol", "side", "engine", "timeframe", "plan_hash", "entry_type", "notional_usdt", "leverage", "margin_type")}
        result["request"] = latest_intent["orders"]["entry"]
    return finalize_result(0 if result["submitted"] else 2)


if __name__ == "__main__":
    raise SystemExit(main())

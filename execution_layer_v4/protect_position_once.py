#!/usr/bin/env python3
from __future__ import annotations

import json
import hashlib
import sys
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from binance_client import BinanceClient  # noqa: E402
from protection_client_ids import protection_client_id  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                except Exception:
                    continue
                if isinstance(item, dict):
                    rows.append(item)
    except Exception:
        return []
    return rows


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def manual_stop_overrides(settings: dict[str, Any] | None = None) -> dict[str, Any]:
    settings = settings or {}
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    payload = read_json(runtime / "manual_stop_overrides.json", {})
    rows = payload.get("overrides") if isinstance(payload, dict) else {}
    return rows if isinstance(rows, dict) else {}


def manual_stop_override_for(settings: dict[str, Any] | None, symbol: str) -> dict[str, Any]:
    row = manual_stop_overrides(settings).get(str(symbol or "").upper())
    return row if isinstance(row, dict) and row.get("enabled", True) else {}


def _age_seconds(value: Any) -> float | None:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - parsed).total_seconds())
    except Exception:
        return None


def trail_policy_status(
    intent: dict[str, Any],
    settings: dict[str, Any] | None,
) -> dict[str, Any]:
    settings = settings or {}
    plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
    policy_id = str(plan.get("exit_policy_id") or "fixed_tp_v1")
    if policy_id != "profit_lock_trail_v1":
        return {"active": False, "policy_id": policy_id, "reason": "fixed_tp_policy"}

    mirror_cfg = settings.get("profit_lock_mirror") if isinstance(settings.get("profit_lock_mirror"), dict) else {}
    cfg = mirror_cfg.get("strategy_trail") if isinstance(mirror_cfg.get("strategy_trail"), dict) else {}
    strategy_version = str(plan.get("strategy_version") or plan.get("strategy_source") or "")
    allowlist = {str(value) for value in (cfg.get("strategy_versions") or [])}
    checks = {
        "enabled": cfg.get("enabled") is True,
        "validated": cfg.get("validated") is True,
        "strategy_allowed": strategy_version in allowlist,
        "stop_updates_enabled": settings.get("apply_stop_update_enabled") is True
        and mirror_cfg.get("apply_stop_update") is True,
    }
    failed = next((name for name, passed in checks.items() if not passed), None)
    if failed:
        return {
            "active": False,
            "policy_id": policy_id,
            "reason": f"trail_{failed}_fallback_fixed_tp",
            "checks": checks,
        }

    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    mirror = read_json(runtime / "profit_lock_mirror.json", {})
    age = _age_seconds(mirror.get("updated_at")) if isinstance(mirror, dict) else None
    max_age = float(cfg.get("manager_stale_seconds") or 150)
    if age is None or age > max_age:
        return {
            "active": False,
            "policy_id": policy_id,
            "reason": "trail_manager_stale_fallback_fixed_tp",
            "manager_age_seconds": age,
            "manager_stale_seconds": max_age,
            "checks": checks,
        }
    return {
        "active": True,
        "policy_id": policy_id,
        "reason": "trail_policy_healthy",
        "manager_age_seconds": age,
        "manager_stale_seconds": max_age,
        "checks": checks,
    }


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


def round_price(value: Decimal, tick: Decimal, direction: str) -> Decimal:
    if tick <= 0:
        return value
    rounding = ROUND_UP if direction == "up" else ROUND_DOWN
    return (value / tick).to_integral_value(rounding=rounding) * tick


def fmt(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def side_from_amt(amount: Decimal) -> str:
    if amount > 0:
        return "long"
    if amount < 0:
        return "short"
    return ""


def expected_close_side(side: str) -> str:
    if side == "long":
        return "SELL"
    if side == "short":
        return "BUY"
    return ""


def load_symbol_rules(settings: dict[str, Any]) -> dict[str, dict[str, Decimal]]:
    payload = read_json(Path(settings.get("exchange_info_cache_path") or ""), {})
    out: dict[str, dict[str, Decimal]] = {}
    for row in payload.get("symbols") or []:
        if not isinstance(row, dict) or not row.get("symbol"):
            continue
        filters = {f.get("filterType"): f for f in row.get("filters") or [] if isinstance(f, dict)}
        lot = filters.get("LOT_SIZE") or {}
        market_lot = filters.get("MARKET_LOT_SIZE") or lot
        out[str(row["symbol"]).upper()] = {
            "step_size": dec(market_lot.get("stepSize") or lot.get("stepSize"), "0"),
            "min_qty": dec(market_lot.get("minQty") or lot.get("minQty"), "0"),
            "tick_size": dec((filters.get("PRICE_FILTER") or {}).get("tickSize"), "0"),
        }
    return out


def split_tp_quantities(settings: dict[str, Any], intent: dict[str, Any], matched: dict[str, Any]) -> tuple[str, str]:
    symbol = str(intent.get("symbol") or "").upper()
    plan = intent.get("source_plan") or {}
    amount = abs(dec((matched.get("position") or {}).get("positionAmt")))
    rules = load_symbol_rules(settings).get(symbol, {})
    step = rules.get("step_size", Decimal("0"))
    min_qty = rules.get("min_qty", Decimal("0"))
    pct1 = dec(plan.get("partial_tp1_pct"), "0.5")
    qty1 = floor_step(amount * pct1, step)
    qty2 = floor_step(amount - qty1, step)
    if qty1 < min_qty <= amount:
        qty1 = min_qty
        qty2 = floor_step(amount - qty1, step)
    if qty2 < min_qty and amount > qty1:
        qty2 = floor_step(amount - qty1, step)
    return fmt(qty1), fmt(qty2)


def protection_plan(intent: dict[str, Any], settings: dict[str, Any] | None = None) -> dict[str, Any]:
    plan = intent.get("source_plan") or {}
    side = str(intent.get("side") or plan.get("side") or "").lower()
    exit_side = "SELL" if side == "long" else "BUY"
    symbol = intent.get("symbol")
    plan_hash = str(intent.get("plan_hash") or "")
    override = manual_stop_override_for(settings, str(symbol or ""))
    stop_price = override.get("stopPrice") or override.get("stop") or plan.get("initial_stop") or plan.get("stop")
    stop_client_prefix = str(override.get("client_prefix") or "v4stop")
    stop_close_position = bool(override.get("closePosition")) if override else False
    stop_id = (
        protection_client_id(stop_client_prefix, symbol, plan_hash[:12])
        if override
        else protection_client_id("v4stop", symbol, plan_hash[:12])
    )
    trail_status = trail_policy_status(intent, settings)
    tp_type = (plan.get('tp_order_type','TAKE_PROFIT_MARKET')
               if intent.get('engine') == 'cpc_successor_entry_v2' else 'TAKE_PROFIT_MARKET')
    if tp_type not in {'TAKE_PROFIT_MARKET','TAKE_PROFIT'}:
        raise ValueError('successor_tp_order_type_invalid')
    return {
        "symbol": symbol,
        "plan_hash": plan_hash,
        "engine": intent.get("engine"),
        "timeframe": intent.get("timeframe"),
        "exit_policy_status": trail_status,
        "no_fixed_tp": bool(trail_status.get("active")),
        "stop_loss": {
            "symbol": symbol,
            "side": exit_side,
            "type": "STOP_MARKET",
            "stopPrice": stop_price,
            "reduceOnly": True,
            "closePosition": stop_close_position,
            "newClientOrderId": stop_id,
        },
        "take_profit_1": {
            "symbol": symbol,
            "side": exit_side,
            "type": tp_type,
            "stopPrice": plan.get("tp1"),
            **({"price": plan.get("tp1"), "timeInForce": "GTC"} if tp_type == "TAKE_PROFIT" else {}),
            "reduceOnly": True,
            "partial_pct": plan.get("partial_tp1_pct", 0.5),
            "newClientOrderId": protection_client_id("v4tp1", symbol, plan_hash[:12]),
        },
        "take_profit_2": {
            "symbol": symbol,
            "side": exit_side,
            "type": "TAKE_PROFIT_MARKET",
            "stopPrice": plan.get("tp2"),
            "reduceOnly": True,
            "partial_pct": plan.get("partial_tp2_pct", 0.5),
            "newClientOrderId": protection_client_id("v4tp2", symbol, plan_hash[:12]),
        },
        "profit_lock_plan": {
            "break_even_after_tp1": plan.get("break_even_after_tp1"),
            "break_even_stop": plan.get("break_even_stop"),
            "trailing_enabled": plan.get("trailing_enabled"),
            "trailing_after": plan.get("trailing_after"),
            "trailing_mode": plan.get("trailing_mode"),
            "trailing_swing_lookback": plan.get("trailing_swing_lookback"),
            "trailing_atr_mult": plan.get("trailing_atr_mult"),
        },
    }


def max_loss_cap_config(settings: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("max_loss_cap") if isinstance(settings.get("max_loss_cap"), dict) else {}
    risk = settings.get("risk") if isinstance(settings.get("risk"), dict) else {}
    mirror = settings.get("profit_lock_mirror") if isinstance(settings.get("profit_lock_mirror"), dict) else {}
    loss_lock = mirror.get("loss_stop_lock") if isinstance(mirror.get("loss_stop_lock"), dict) else {}
    source = "max_loss_cap"
    if loss_lock:
        enabled = loss_lock.get("enabled", True)
        max_loss = dec(loss_lock.get("lock_loss_usdt"), "0")
        source = "profit_lock_mirror.loss_stop_lock.lock_loss_usdt"
    else:
        enabled = cfg.get("enabled")
        if enabled is None:
            enabled = risk.get("max_loss_cap_enabled", False)
        max_loss = dec(cfg.get("max_loss_usdt", risk.get("max_loss_usdt", "0")))
    fee_buffer = dec(cfg.get("fee_buffer_usdt", "0"))
    return {
        "enabled": bool(enabled) and max_loss > 0,
        "max_loss_usdt": max_loss,
        "fee_buffer_usdt": fee_buffer,
        "effective_price_risk_usdt": max(Decimal("0"), max_loss - fee_buffer),
        "source": source,
    }


def position_amount(row: dict[str, Any]) -> Decimal:
    position = row.get("position") if isinstance(row.get("position"), dict) else {}
    return abs(dec(position.get("positionAmt") or row.get("positionAmt")))


def live_position_side(row: dict[str, Any]) -> str:
    position = row.get("position") if isinstance(row.get("position"), dict) else {}
    return side_from_amt(dec(position.get("positionAmt") or row.get("positionAmt")))


def position_entry(row: dict[str, Any]) -> Decimal:
    position = row.get("position") if isinstance(row.get("position"), dict) else {}
    return dec(position.get("entryPrice") or row.get("entryPrice"))


def stop_loss_usdt(side: str, entry: Decimal, stop: Decimal, amount: Decimal) -> Decimal:
    if entry <= 0 or stop <= 0 or amount <= 0:
        return Decimal("0")
    if side == "short":
        return max(Decimal("0"), (stop - entry) * amount)
    return max(Decimal("0"), (entry - stop) * amount)


def current_mark(row: dict[str, Any]) -> Decimal:
    position = row.get("position") if isinstance(row.get("position"), dict) else {}
    return dec(position.get("markPrice") or row.get("markPrice") or position.get("entryPrice") or row.get("entryPrice"))


def open_pnl_usdt(row: dict[str, Any]) -> Decimal:
    position = row.get("position") if isinstance(row.get("position"), dict) else {}
    return dec(position.get("unRealizedProfit") or position.get("unrealizedProfit") or row.get("unRealizedProfit") or row.get("unrealizedProfit"))


def stop_would_immediately_trigger(side: str, stop: Decimal, mark: Decimal) -> bool:
    if stop <= 0 or mark <= 0:
        return False
    return (side == "short" and stop <= mark) or (side == "long" and stop >= mark)


def tp_would_immediately_trigger(side: str, target: Decimal, mark: Decimal) -> bool:
    if target <= 0 or mark <= 0:
        return False
    return (side == "short" and target >= mark) or (side == "long" and target <= mark)


def market_close_request(matched: dict[str, Any]) -> dict[str, Any]:
    symbol = str(matched.get("symbol") or (matched.get("plan_snapshot") or {}).get("symbol") or "").upper()
    amount = dec((matched.get("position") or {}).get("positionAmt") or matched.get("positionAmt"))
    close_side = "BUY" if amount < 0 else "SELL"
    qty = fmt(abs(amount))
    return {
        "symbol": symbol,
        "side": close_side,
        "type": "MARKET",
        "quantity": qty,
        "reduceOnly": "true",
        "positionSide": "BOTH",
        "newClientOrderId": f"v4capclose_{symbol}_{datetime.now(timezone.utc).strftime('%H%M%S')}"[:36],
    }


def aggressive_reduce_only_limit_close(
    client: BinanceClient,
    settings: dict[str, Any],
    matched: dict[str, Any],
    mark: Decimal,
    reason: str,
) -> dict[str, Any]:
    symbol = str(matched.get("symbol") or (matched.get("plan_snapshot") or {}).get("symbol") or "").upper()
    side = str(matched.get("side") or (matched.get("plan_snapshot") or {}).get("side") or "").lower()
    amount = position_amount(matched)
    rules = load_symbol_rules(settings).get(symbol, {})
    tick = rules.get("tick_size", Decimal("0"))
    if not symbol or side not in {"long", "short"} or mark <= 0 or amount <= 0:
        return {"ok": False, "reason": "invalid_tp_immediate_limit_context", "symbol": symbol}
    close_side = "SELL" if side == "long" else "BUY"
    raw_price = mark * (Decimal("0.98") if close_side == "SELL" else Decimal("1.02"))
    price = round_price(raw_price, tick, "down" if close_side == "SELL" else "up")
    request = {
        "symbol": symbol,
        "side": close_side,
        "type": "LIMIT",
        "timeInForce": "GTC",
        "quantity": fmt(amount),
        "price": fmt(price),
        "reduceOnly": "true",
        "positionSide": "BOTH",
        "newClientOrderId": protection_client_id("v4tplim", symbol, datetime.now(timezone.utc).strftime('%H%M%S')),
    }
    submit = client.submit_order(request)
    return {
        "ok": bool(submit.get("ok")),
        "reason": reason,
        "mark": fmt(mark),
        "request": request,
        "submit": submit,
    }


def close_if_tp_already_crossed(
    client: BinanceClient,
    settings: dict[str, Any],
    matched: dict[str, Any],
    request: dict[str, Any],
    submit_response: dict[str, Any],
) -> dict[str, Any] | None:
    side = str(matched.get("side") or (matched.get("plan_snapshot") or {}).get("side") or "").lower()
    amount = position_amount(matched)
    mark = current_mark(matched)
    target = dec(request.get("stopPrice") or request.get("triggerPrice"))
    open_pnl = open_pnl_usdt(matched)
    if amount <= 0 or not tp_would_immediately_trigger(side, target, mark):
        return None
    if open_pnl < 0:
        return None
    close_request = market_close_request(matched)
    if not close_request.get("symbol") or close_request.get("quantity") in ("", "0"):
        return {
            "ok": False,
            "status": "tp_immediate_close_not_submitted",
            "reason": "missing_symbol_or_quantity",
            "target": fmt(target),
            "mark": fmt(mark),
            "open_pnl_usdt": fmt(open_pnl),
            "submit_response": submit_response,
        }
    close_submit = client.submit_order(close_request)
    fallback_limit_close = None
    if not close_submit.get("ok"):
        fallback_limit_close = aggressive_reduce_only_limit_close(
            client=client,
            settings=settings,
            matched=matched,
            mark=mark,
            reason="tp_immediate_market_failed_limit_close",
        )
    cancelled_old_stops = []
    if close_submit.get("ok") or (isinstance(fallback_limit_close, dict) and fallback_limit_close.get("ok")):
        cancelled_old_stops = cancel_old_stop_orders(client, str(close_request.get("symbol") or ""), matched, "")
    return {
        "ok": bool(close_submit.get("ok") or (isinstance(fallback_limit_close, dict) and fallback_limit_close.get("ok"))),
        "status": "tp_immediate_close_submitted" if close_submit.get("ok") or (isinstance(fallback_limit_close, dict) and fallback_limit_close.get("ok")) else "tp_immediate_close_failed",
        "reason": "take_profit_already_crossed_order_would_immediately_trigger",
        "target": fmt(target),
        "mark": fmt(mark),
        "open_pnl_usdt": fmt(open_pnl),
        "request": close_request,
        "submit_response": submit_response,
        "close_submit": close_submit,
        "fallback_limit_close": fallback_limit_close,
        "cancelled_old_stops": cancelled_old_stops,
    }


def emergency_close_if_cap_breached(
    client: BinanceClient,
    settings: dict[str, Any],
    matched: dict[str, Any],
    plan: dict[str, Any],
    submit_response: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    cap = max_loss_cap_config(settings)
    if not cap["enabled"]:
        return None
    side = str(matched.get("side") or (matched.get("plan_snapshot") or {}).get("side") or "").lower()
    amount = position_amount(matched)
    entry = position_entry(matched)
    mark = current_mark(matched)
    stop = dec((plan.get("stop_loss") or {}).get("stopPrice"))
    open_pnl = open_pnl_usdt(matched)
    loss_now = max(Decimal("0"), -open_pnl)
    cap_limit = cap["effective_price_risk_usdt"]
    if amount <= 0 or entry <= 0 or cap_limit <= 0:
        return None
    if loss_now < cap_limit and not stop_would_immediately_trigger(side, stop, mark):
        return None
    if loss_now < cap_limit:
        return None
    request = market_close_request(matched)
    if not request.get("symbol") or request.get("quantity") in ("", "0"):
        return {
            "ok": False,
            "status": "emergency_close_not_submitted",
            "reason": "missing_symbol_or_quantity",
            "open_loss_usdt": fmt(loss_now),
            "effective_price_risk_usdt": fmt(cap_limit),
        }
    close_submit = client.submit_order(request)
    return {
        "ok": bool(close_submit.get("ok")),
        "status": "emergency_market_close_submitted" if close_submit.get("ok") else "emergency_market_close_failed",
        "reason": "max_loss_cap_already_breached_stop_would_immediately_trigger",
        "open_loss_usdt": fmt(loss_now),
        "effective_price_risk_usdt": fmt(cap_limit),
        "entry": fmt(entry),
        "mark": fmt(mark),
        "planned_stop": fmt(stop),
        "submit_response": submit_response,
        "request": request,
        "close_submit": close_submit,
    }


def capped_stop_price(settings: dict[str, Any], matched: dict[str, Any], planned_stop: Any) -> tuple[Decimal, dict[str, Any]]:
    cap = max_loss_cap_config(settings)
    side = str(matched.get("side") or (matched.get("plan_snapshot") or {}).get("side") or "").lower()
    entry = position_entry(matched)
    amount = position_amount(matched)
    planned = dec(planned_stop)
    original_loss = stop_loss_usdt(side, entry, planned, amount)
    meta = {
        "enabled": cap["enabled"],
        "side": side,
        "entry_price": fmt(entry) if entry > 0 else None,
        "amount": fmt(amount) if amount > 0 else None,
        "planned_stop": fmt(planned) if planned > 0 else None,
        "planned_loss_usdt": fmt(original_loss),
        "max_loss_usdt": fmt(cap["max_loss_usdt"]),
        "fee_buffer_usdt": fmt(cap["fee_buffer_usdt"]),
        "effective_price_risk_usdt": fmt(cap["effective_price_risk_usdt"]),
        "source": cap.get("source"),
        "capped": False,
        "capped_stop": None,
    }
    if not cap["enabled"] or entry <= 0 or amount <= 0 or planned <= 0 or cap["effective_price_risk_usdt"] <= 0:
        return planned, meta
    max_distance = cap["effective_price_risk_usdt"] / amount
    if side == "short":
        capped = entry + max_distance
        if planned > capped:
            meta["capped"] = True
            meta["capped_stop"] = fmt(capped)
            return capped, meta
    else:
        capped = entry - max_distance
        if capped > 0 and planned < capped:
            meta["capped"] = True
            meta["capped_stop"] = fmt(capped)
            return capped, meta
    return planned, meta


def apply_max_loss_cap(settings: dict[str, Any], matched: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    stop = plan.get("stop_loss") if isinstance(plan.get("stop_loss"), dict) else {}
    capped, meta = capped_stop_price(settings, matched, stop.get("stopPrice"))
    if meta.get("capped"):
        stop["stopPrice"] = fmt(capped)
        stop["newClientOrderId"] = f"v4cap_{plan.get('symbol')}_{str(plan.get('plan_hash') or '')[:12]}"
    plan["max_loss_cap"] = meta
    return plan


def round_trigger_prices(settings: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    symbol = str(plan.get("symbol") or "").upper()
    tick = load_symbol_rules(settings).get(symbol, {}).get("tick_size", Decimal("0"))
    for key in ("stop_loss", "take_profit_1", "take_profit_2"):
        order = plan.get(key)
        if not isinstance(order, dict):
            continue
        price = dec(order.get("stopPrice"))
        if price > 0:
            order["stopPrice"] = fmt(floor_step(price, tick))
            if order.get("type") == "TAKE_PROFIT":
                order["price"] = order["stopPrice"]
    return plan


def stop_orders(row: dict[str, Any]) -> list[dict[str, Any]]:
    protection = row.get("protection") if isinstance(row.get("protection"), dict) else {}
    return [x for x in protection.get("stop_orders") or [] if isinstance(x, dict)]


def stop_order_trigger(row: dict[str, Any]) -> Decimal:
    return dec(row.get("triggerPrice") or row.get("stopPrice") or row.get("price"))


def stop_protects_target(side: str, stop_price: Decimal, target_stop: Decimal, tick_size: Decimal = Decimal("0")) -> bool:
    if stop_price <= 0 or target_stop <= 0:
        return False
    tolerance = tick_size if tick_size > 0 else Decimal("0")
    if side == "long":
        return stop_price + tolerance >= target_stop
    if side == "short":
        return stop_price - tolerance <= target_stop
    return False


def has_stop_protecting_target(settings: dict[str, Any], matched: dict[str, Any], target_stop: Decimal) -> bool:
    side = str(matched.get("side") or (matched.get("plan_snapshot") or {}).get("side") or "").lower()
    symbol = str(matched.get("symbol") or (matched.get("plan_snapshot") or {}).get("symbol") or "").upper()
    tick = load_symbol_rules(settings).get(symbol, {}).get("tick_size", Decimal("0"))
    return any(stop_protects_target(side, stop_order_trigger(order), target_stop, tick) for order in stop_orders(matched))


def max_loss_cap_violation(settings: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    cap = max_loss_cap_config(settings)
    if not cap["enabled"]:
        return {"violates": False, "reason": "max_loss_cap_disabled"}
    side = str(row.get("side") or (row.get("plan_snapshot") or {}).get("side") or "").lower()
    entry = position_entry(row)
    amount = position_amount(row)
    if entry <= 0 or amount <= 0:
        return {"violates": False, "reason": "missing_position_entry_or_amount"}
    losses = []
    for order in stop_orders(row):
        trigger = stop_order_trigger(order)
        loss = stop_loss_usdt(side, entry, trigger, amount)
        losses.append({
            "clientAlgoId": order.get("clientAlgoId"),
            "algoId": order.get("algoId"),
            "triggerPrice": fmt(trigger) if trigger > 0 else None,
            "loss_usdt": fmt(loss),
        })
    if not losses:
        return {"violates": True, "reason": "missing_stop_order", "losses": []}
    worst = max((dec(x.get("loss_usdt")) for x in losses), default=Decimal("0"))
    limit = cap["effective_price_risk_usdt"]
    return {
        "violates": worst > limit,
        "reason": "stop_loss_above_max_loss_cap" if worst > limit else "within_max_loss_cap",
        "worst_loss_usdt": fmt(worst),
        "effective_price_risk_usdt": fmt(limit),
        "max_loss_usdt": fmt(cap["max_loss_usdt"]),
        "losses": losses,
    }


def existing_client_ids(matched: dict[str, Any]) -> set[str]:
    protection = matched.get("protection") if isinstance(matched.get("protection"), dict) else {}
    ids: set[str] = set()
    for key in ("stop_orders", "tp_orders", "other_orders"):
        for row in protection.get(key) or []:
            cid = row.get("clientOrderId") or row.get("newClientOrderId") or row.get("clientAlgoId")
            if cid:
                ids.add(str(cid))
    return ids


def strategy_trail_exit_owner(
    row: dict[str, Any],
    settings: dict[str, Any] | None,
) -> bool:
    settings = settings or {}
    plan = row.get("plan_snapshot") if isinstance(row.get("plan_snapshot"), dict) else {}
    mirror_cfg = settings.get("profit_lock_mirror") if isinstance(settings.get("profit_lock_mirror"), dict) else {}
    trail_cfg = mirror_cfg.get("strategy_trail") if isinstance(mirror_cfg.get("strategy_trail"), dict) else {}
    strategy_version = str(plan.get("strategy_version") or plan.get("strategy_source") or "")
    return bool(
        str(plan.get("exit_policy_id") or "") == "profit_lock_trail_v1"
        and trail_cfg.get("enabled") is True
        and trail_cfg.get("validated") is True
        and strategy_version in {str(value) for value in (trail_cfg.get("strategy_versions") or [])}
        and settings.get("apply_stop_update_enabled") is True
        and mirror_cfg.get("apply_stop_update") is True
    )


def protection_complete(
    row: dict[str, Any],
    settings: dict[str, Any] | None = None,
) -> bool:
    protection = row.get("protection") if isinstance(row.get("protection"), dict) else {}
    stop_present = int(protection.get("stop_count") or 0) >= 1
    if strategy_trail_exit_owner(row, settings):
        return stop_present
    return stop_present and int(protection.get("tp_count") or 0) >= 1


def stop_qty_covers_position(row: dict[str, Any]) -> bool:
    amount = position_amount(row)
    if amount <= 0:
        return True
    for order in stop_orders(row):
        if str(order.get("closePosition")).lower() == "true" or order.get("closePosition") is True:
            return True
        qty = dec(order.get("quantity") or order.get("origQty") or order.get("origQuantity"), "0")
        if qty >= amount:
            return True
    return False


def has_manual_structure_stop(row: dict[str, Any]) -> bool:
    for order in stop_orders(row):
        cid = str(order.get("clientAlgoId") or order.get("clientOrderId") or "")
        if cid.startswith("v4stop_struct_"):
            return True
    return False


def stop_matches_manual_override(row: dict[str, Any], override: dict[str, Any]) -> bool:
    target = dec(override.get("stopPrice") or override.get("stop"), "0")
    if target <= 0:
        return False
    for order in stop_orders(row):
        if dec(order.get("triggerPrice") or order.get("stopPrice"), "0") != target:
            continue
        if override.get("closePosition") and not (str(order.get("closePosition")).lower() == "true" or order.get("closePosition") is True):
            continue
        return True
    return False


def needs_protection_repair(row: dict[str, Any], settings: dict[str, Any] | None = None) -> bool:
    state = str(row.get("state") or "")
    reasons = {str(x) for x in (row.get("state_reasons") or [])}
    symbol = str(row.get("symbol") or ((row.get("position") or {}).get("symbol") if isinstance(row.get("position"), dict) else "") or "").upper()
    override = manual_stop_override_for(settings, symbol)
    has_override = bool(override)
    if state == "OPEN_UNPROTECTED":
        return True
    if state == "EMERGENCY_STOP_ONLY":
        return True
    if has_override and not stop_matches_manual_override(row, override):
        return True
    if "stop_worse_than_plan" in reasons and not (has_manual_structure_stop(row) or has_override):
        return True
    if protection_complete(row, settings) and not stop_qty_covers_position(row):
        return True
    if settings is not None and max_loss_cap_violation(settings, row).get("violates"):
        return True
    return not protection_complete(row, settings)


def load_intent_map(settings: dict[str, Any], runtime: Path) -> dict[tuple[str, str], dict[str, Any]]:
    path = Path(settings.get("order_intents_path") or runtime / "order_intents.jsonl")
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for intent in read_jsonl(path):
        symbol = str(intent.get("symbol") or "").upper()
        phash = str(intent.get("plan_hash") or "")
        if symbol and phash:
            out[(symbol, phash)] = intent
            out[(symbol, phash[:12])] = intent
    return out


def intent_for_position(row: dict[str, Any], intent_map: dict[tuple[str, str], dict[str, Any]]) -> dict[str, Any] | None:
    plan = row.get("plan_snapshot") if isinstance(row.get("plan_snapshot"), dict) else {}
    symbol = str(row.get("symbol") or plan.get("symbol") or "").upper()
    phash = str(plan.get("plan_hash") or row.get("plan_hash") or "")
    if symbol and phash and (symbol, phash) in intent_map:
        return intent_map[(symbol, phash)]
    if symbol and phash[:12] and (symbol, phash[:12]) in intent_map:
        return intent_map[(symbol, phash[:12])]
    if not symbol or not plan:
        return None
    return {
        "created_at": row.get("updated_at") or utc_now(),
        "version": "execution_v4_order_intent_rebuilt_from_position_state",
        "symbol": symbol,
        "side": row.get("side") or plan.get("side"),
        "engine": row.get("engine") or plan.get("engine"),
        "timeframe": row.get("timeframe") or plan.get("timeframe"),
        "plan_hash": phash or str(plan.get("source_plan_hash") or symbol),
        "source_plan": plan,
    }


def normalize_intent_to_live_side(intent: dict[str, Any], matched: dict[str, Any]) -> dict[str, Any]:
    live_side = live_position_side(matched)
    if live_side not in {"long", "short"}:
        return intent
    out = dict(intent)
    plan = dict(out.get("source_plan") or {})
    intent_side = str(out.get("side") or plan.get("side") or "").lower()
    if intent_side and intent_side != live_side:
        out["_protection_side_repaired_from_live_position"] = True
        out["_original_intent_side"] = intent_side
        plan["_original_plan_side"] = str(plan.get("side") or "")
        plan["_protection_side_repaired_from_live_position"] = True
        plan["side"] = live_side
        # A mismatched plan's TP levels belong to the opposite trade thesis.
        # Keep only the stop for emergency protection; do not synthesize profit targets.
        plan["tp1"] = None
        plan["tp2"] = None
    out["side"] = live_side
    out["source_plan"] = plan
    return out


def algo_request(request: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "symbol": request.get("symbol"),
        "side": request.get("side"),
        "type": request.get("type"),
        "triggerPrice": request.get("stopPrice"),
        "workingType": request.get("workingType"),
        "clientAlgoId": request.get("newClientOrderId"),
        "positionSide": "BOTH",
    }
    if request.get("quantity") is not None:
        payload["quantity"] = request.get("quantity")
    if request.get("reduceOnly") is not None and not request.get("closePosition"):
        payload["reduceOnly"] = "true" if request.get("reduceOnly") else "false"
    if request.get("closePosition") is not None:
        payload["closePosition"] = "true" if request.get("closePosition") else "false"
    # Conditional LIMIT children require a price; market protections must
    # remain market orders. No default/global TP policy is changed here.
    if request.get("type") in {"STOP", "TAKE_PROFIT"}:
        payload["price"] = request.get("price")
        payload["timeInForce"] = request.get("timeInForce", "GTC")
    return {k: v for k, v in payload.items() if v not in (None, "")}


def standard_conditional_request(request: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "symbol": request.get("symbol"),
        "side": request.get("side"),
        "type": request.get("type"),
        "stopPrice": request.get("stopPrice"),
        "workingType": request.get("workingType"),
        "newClientOrderId": request.get("newClientOrderId"),
        "positionSide": "BOTH",
    }
    if request.get("quantity") is not None:
        payload["quantity"] = request.get("quantity")
    if request.get("reduceOnly") is not None and not request.get("closePosition"):
        payload["reduceOnly"] = "true" if request.get("reduceOnly") else "false"
    if request.get("closePosition") is not None:
        payload["closePosition"] = "true" if request.get("closePosition") else "false"
    if request.get("type") in {"STOP", "TAKE_PROFIT"}:
        payload["price"] = request.get("price")
        payload["timeInForce"] = request.get("timeInForce", "GTC")
    return {k: v for k, v in payload.items() if v not in (None, "")}


def submit_protection_order(client: BinanceClient, request: dict[str, Any]) -> dict[str, Any]:
    transport = "algo_order"
    algo_payload = algo_request(request)
    response = client.submit_algo_order(algo_payload)
    if response.get("ok"):
        return {
            "ok": True,
            "transport": transport,
            "request": algo_payload,
            "response": response,
        }
    err = response.get("error") if isinstance(response.get("error"), dict) else {}
    if err.get("code") == -4116:
        return {
            "ok": False,
            "transport": transport,
            "request": algo_payload,
            "response": response,
            "requires_reconcile": True,
            "reason": "client_order_id_duplicate_requires_exchange_verification",
        }
    # Binance Futures demo currently rejects /fapi/v1/algoOrder with a bare 403
    # while accepting standard conditional STOP_MARKET/TAKE_PROFIT_MARKET orders.
    # Fallback keeps newly opened positions protected instead of waiting for a
    # separate manual intervention.
    if response.get("http_status") == 403:
        standard_payload = standard_conditional_request(request)
        fallback = client.submit_order(standard_payload)
        return {
            "ok": bool(fallback.get("ok")),
            "transport": "standard_conditional_order",
            "request": standard_payload,
            "response": fallback,
            "primary": {
                "transport": transport,
                "request": algo_payload,
                "response": response,
            },
        }
    return {
        "ok": False,
        "transport": transport,
        "request": algo_payload,
        "response": response,
    }


def cancel_old_stop_orders(client: BinanceClient, symbol: str, matched: dict[str, Any], new_stop_id: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for order in stop_orders(matched):
        client_id = str(order.get("clientAlgoId") or order.get("clientOrderId") or "")
        algo_id = order.get("algoId")
        if client_id == new_stop_id:
            continue
        response = client.cancel_algo_order(symbol=symbol, algo_id=int(algo_id)) if algo_id else client.cancel_algo_order(symbol=symbol, client_algo_id=client_id)
        if not response.get("ok") and client_id:
            response = client.cancel_algo_order(symbol=symbol, client_algo_id=client_id)
        rows.append({
            "clientAlgoId": client_id or None,
            "algoId": algo_id,
            "triggerPrice": order.get("triggerPrice") or order.get("stopPrice"),
            "cancel_response": response,
            "ok": bool(response.get("ok")),
        })
    return rows


def cancel_wrong_side_protection_orders(client: BinanceClient, matched: dict[str, Any]) -> list[dict[str, Any]]:
    symbol = str(matched.get("symbol") or (matched.get("plan_snapshot") or {}).get("symbol") or "").upper()
    expected_side = expected_close_side(live_position_side(matched) or str(matched.get("side") or "").lower())
    protection = matched.get("protection") if isinstance(matched.get("protection"), dict) else {}
    rows: list[dict[str, Any]] = []
    if not symbol or not expected_side:
        return rows
    for key in ("stop_orders", "tp_orders", "other_orders", "wrong_side_orders"):
        for order in protection.get(key) or []:
            if not isinstance(order, dict):
                continue
            client_id = str(order.get("clientAlgoId") or order.get("clientOrderId") or "")
            order_side = str(order.get("side") or "").upper()
            if order_side == expected_side:
                continue
            if not client_id.startswith(("v4stop_", "v4tp1_", "v4tp2_", "v4pl_", "v4ls_", "v4cap_", "v4stopfix_")):
                continue
            algo_id = order.get("algoId")
            response = client.cancel_algo_order(symbol=symbol, algo_id=int(algo_id)) if algo_id else client.cancel_algo_order(symbol=symbol, client_algo_id=client_id)
            if not response.get("ok") and client_id:
                response = client.cancel_algo_order(symbol=symbol, client_algo_id=client_id)
            rows.append({
                "clientAlgoId": client_id or None,
                "algoId": algo_id,
                "side": order_side,
                "expected_side": expected_side,
                "triggerPrice": order.get("triggerPrice") or order.get("stopPrice"),
                "cancel_response": response,
                "ok": bool(response.get("ok")),
            })
    return rows


def submit_protection(settings: dict[str, Any], intent: dict[str, Any], matched: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    from successor_management_hold_v1 import management_hold
    hold=management_hold(settings,matched,ROOT/'runtime')
    if hold is not None:
        return dict(ok=False,submitted=False,management_hold=hold,reason=hold['reason'])
    client = BinanceClient(settings)
    if not client.has_credentials():
        return {"ok": False, "reason": "missing_binance_api_credentials"}

    cancelled_wrong_side_orders = cancel_wrong_side_protection_orders(client, matched)
    qty1, qty2 = split_tp_quantities(settings, intent, matched)
    amount = abs(dec((matched.get("position") or {}).get("positionAmt")))
    stop_qty = fmt(amount)
    working_type = settings.get("working_type", "MARK_PRICE")
    existing = existing_client_ids(matched)
    stop_request = {**plan["stop_loss"], "workingType": working_type}
    if not stop_request.get("closePosition"):
        stop_request["quantity"] = stop_qty
    stop_repair = False
    stop_repair_reason = None
    stop_target = dec(stop_request.get("stopPrice"), "0")
    if "stop_worse_than_plan" in {str(x) for x in (matched.get("state_reasons") or [])}:
        stop_repair = not has_stop_protecting_target(settings, matched, stop_target)
        if stop_repair:
            stop_repair_reason = "stop_worse_than_plan"
    if not stop_repair and not stop_qty_covers_position(matched):
        stop_repair = True
        stop_repair_reason = "stop_qty_below_position"
        repair_side = str(matched.get("side") or (matched.get("plan_snapshot") or {}).get("side") or "").lower()
        best_existing = Decimal("0")
        for order in stop_orders(matched):
            trig = stop_order_trigger(order)
            if trig <= 0:
                continue
            if best_existing <= 0:
                best_existing = trig
            elif repair_side == "long":
                best_existing = max(best_existing, trig)
            elif repair_side == "short":
                best_existing = min(best_existing, trig)
        if best_existing > 0 and stop_target > 0 and (
            (repair_side == "long" and best_existing > stop_target)
            or (repair_side == "short" and best_existing < stop_target)
        ):
            stop_request["stopPrice"] = fmt(best_existing)
    if stop_repair:
        raw = "|".join([
            str(stop_request.get("symbol") or ""),
            str(intent.get("plan_hash") or ""),
            str(stop_request.get("stopPrice") or ""),
            str(datetime.now(timezone.utc).timestamp()),
        ])
        stop_request["newClientOrderId"] = f"v4stopfix_{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:18]}"[:36]
    new_stop_id = str(stop_request.get("newClientOrderId") or "")
    requests = [("stop_loss", stop_request)]
    if not plan.get("no_fixed_tp"):
        requests.extend(
            [
                ("take_profit_1", {**plan["take_profit_1"], "quantity": qty1, "workingType": working_type}),
                ("take_profit_2", {**plan["take_profit_2"], "quantity": qty2, "workingType": working_type}),
            ]
        )
    responses = []
    submitted = 0
    skipped = 0
    emergency_close: dict[str, Any] | None = None
    cap_meta = plan.get("max_loss_cap") if isinstance(plan.get("max_loss_cap"), dict) else {}
    cap_repair = bool(cap_meta.get("capped"))
    cap_stop_submitted = False
    for name, request in requests:
        client_id = str(request.get("newClientOrderId") or "")
        trigger = dec(request.get("stopPrice"), "0")
        if trigger <= 0:
            responses.append({"name": name, "skipped": True, "reason": "missing_or_invalid_trigger_price", "request": request})
            skipped += 1
            continue
        if client_id and client_id in existing and not (name == "stop_loss" and stop_repair):
            responses.append({"name": name, "skipped": True, "reason": "client_order_already_exists", "client_id": client_id})
            skipped += 1
            continue
        if request.get("quantity") == "0":
            responses.append({"name": name, "skipped": True, "reason": "zero_quantity_after_rounding", "request": request})
            skipped += 1
            continue
        submitted_order = submit_protection_order(client, request)
        responses.append({"name": name, **submitted_order})
        if submitted_order.get("ok"):
            submitted += 1
            if name == "stop_loss":
                cap_stop_submitted = True
        elif name == "stop_loss":
            err = submitted_order.get("response", {}).get("error") if isinstance(submitted_order.get("response"), dict) else {}
            if isinstance(err, dict) and err.get("code") == -2021:
                emergency_close = emergency_close_if_cap_breached(client, settings, matched, plan, submitted_order)
                if emergency_close:
                    responses.append({"name": "emergency_market_close", **emergency_close})
                    if emergency_close.get("ok"):
                        submitted += 1
                        break
        elif name.startswith("take_profit"):
            err = submitted_order.get("response", {}).get("error") if isinstance(submitted_order.get("response"), dict) else {}
            if isinstance(err, dict) and err.get("code") == -2021:
                emergency_close = close_if_tp_already_crossed(client, settings, matched, request, submitted_order)
                if emergency_close:
                    responses.append({"name": "tp_immediate_market_close", **emergency_close})
                    if emergency_close.get("ok"):
                        submitted += 1
                        break
    cancelled_old_stops: list[dict[str, Any]] = []
    if (cap_repair or stop_repair) and cap_stop_submitted and new_stop_id:
        cancelled_old_stops = cancel_old_stop_orders(client, str(intent.get("symbol") or ""), matched, new_stop_id)
    ok = bool(emergency_close and emergency_close.get("ok")) or all((row.get("skipped") or row.get("response", {}).get("ok")) for row in responses)
    return {
        "ok": ok,
        "submitted_count": submitted,
        "skipped_count": skipped,
        "responses": responses,
        "max_loss_cap": cap_meta,
        "stop_repair": stop_repair,
        "stop_repair_reason": stop_repair_reason,
        "emergency_close": emergency_close,
        "cancelled_old_stops": cancelled_old_stops,
        "cancelled_wrong_side_orders": cancelled_wrong_side_orders,
    }


def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "v4_protect_position_once",
        "submitted": False,
        "order_submit_enabled": settings.get("order_submit_enabled"),
        "apply_stop_update_enabled": settings.get("apply_stop_update_enabled"),
    }
    state = read_json(runtime / "positions_state.json", {})
    positions = state.get("positions") if isinstance(state, dict) else []
    open_positions = [row for row in positions or [] if isinstance(row, dict) and row.get("position_open")]
    manageable_states = {"OPEN_UNPROTECTED", "EMERGENCY_STOP_ONLY"}
    targets = [
        row for row in open_positions
        if needs_protection_repair(row, settings)
        and (
            str(row.get("state") or "") in manageable_states
            or max_loss_cap_violation(settings, row).get("violates")
            or manual_stop_override_for(settings, str(row.get("symbol") or ""))
            or not stop_qty_covers_position(row)
        )
    ]
    intent_map = load_intent_map(settings, runtime)
    if not targets:
        result["status"] = "prepared_blocked"
        result["reasons"] = ["no_unprotected_open_position"]
        result["open_position_count"] = len(open_positions)
        atomic_write(runtime / "protect_position_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2
    if not settings.get("order_submit_enabled"):
        result["status"] = "prepared_blocked"
        result["reasons"] = ["order_submit_enabled_false"]
        atomic_write(runtime / "protect_position_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2
    rows: list[dict[str, Any]] = []
    plans: list[dict[str, Any]] = []
    for matched in targets:
        intent = intent_for_position(matched, intent_map)
        if not intent:
            rows.append({"symbol": matched.get("symbol"), "ok": False, "reason": "missing_intent_or_plan_snapshot"})
            continue
        intent = normalize_intent_to_live_side(intent, matched)
        plan = apply_max_loss_cap(settings, matched, protection_plan(intent, settings))
        plan = round_trigger_prices(settings, plan)
        plans.append(plan)
        submitted = submit_protection(settings, intent, matched, plan)
        rows.append({
            "symbol": intent.get("symbol"),
            "plan_hash": intent.get("plan_hash"),
            "state": matched.get("state"),
            "state_reasons": matched.get("state_reasons"),
            "max_loss_cap_violation": max_loss_cap_violation(settings, matched),
            "ok": bool(submitted.get("ok")),
            "protection_plan": plan,
            "protection_submit": submitted,
        })
    if plans:
        atomic_write(runtime / "latest_protection_plan.json", plans[-1])
        atomic_write(runtime / "latest_protection_plans.json", plans)
    result["submitted"] = any(row.get("ok") for row in rows)
    result["status"] = "submitted_or_present" if result["submitted"] else "submit_failed"
    result["open_position_count"] = len(open_positions)
    result["target_count"] = len(targets)
    result["results"] = rows
    atomic_write(runtime / "protect_position_result.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["submitted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

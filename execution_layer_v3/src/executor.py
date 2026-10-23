from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from .binance_client import BinanceClient
from .io_utils import append_jsonl, atomic_write_json, read_json, utc_now
from .plan_reader import load_tradeable_plans, plan_age_seconds
from .symbol_rules import as_decimal, build_symbol_index, quantity_from_notional, validate_symbol


def _side_to_order_side(side: str) -> str | None:
    s = (side or "").lower()
    if s == "long":
        return "BUY"
    if s == "short":
        return "SELL"
    return None


def _protective_sides(side: str) -> tuple[str, str] | tuple[None, None]:
    s = (side or "").lower()
    if s == "long":
        return "SELL", "SELL"
    if s == "short":
        return "BUY", "BUY"
    return None, None


def _entry_window_seconds(settings: dict[str, Any], timeframe: str) -> float:
    windows = settings.get("entry_window_seconds_by_timeframe") or {}
    tf = str(timeframe or "").lower()
    if tf in windows:
        return float(windows[tf])
    if tf.endswith("m"):
        return 60.0
    if tf.endswith("h"):
        return 300.0
    return float(settings.get("max_plan_age_seconds", 300))


def _max_plan_age_seconds(settings: dict[str, Any], timeframe: str) -> float:
    windows = settings.get("max_plan_age_seconds_by_timeframe") or {}
    tf = str(timeframe or "").lower()
    if tf in windows:
        return float(windows[tf])
    return float(settings.get("max_plan_age_seconds", 300))


def _timeframe_seconds(timeframe: str) -> int | None:
    tf = str(timeframe or "").lower().strip()
    try:
        if tf.endswith("m"):
            return int(tf[:-1]) * 60
        if tf.endswith("h"):
            return int(tf[:-1]) * 3600
    except ValueError:
        return None
    return None


def _candle_phase_seconds(dt: datetime | None, timeframe: str) -> int | None:
    seconds = _timeframe_seconds(timeframe)
    if dt is None or not seconds:
        return None
    return int(dt.timestamp()) % seconds


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    return None


def _max_entry_adverse_drift_pct(settings: dict[str, Any], timeframe: str) -> Decimal | None:
    windows = settings.get("max_entry_adverse_drift_pct_by_timeframe") or {}
    tf = str(timeframe or "").lower()
    value = windows.get(tf, settings.get("max_entry_adverse_drift_pct"))
    if value is None:
        return None
    pct = as_decimal(value, "0")
    if pct <= 0:
        return None
    return pct


def _current_mark_prices(client: BinanceClient, symbols: set[str]) -> dict[str, Decimal]:
    if not symbols:
        return {}
    result = client.public_get("/fapi/v1/premiumIndex")
    if not result.get("ok") or not isinstance(result.get("data"), list):
        return {}
    wanted = {s.upper() for s in symbols}
    prices: dict[str, Decimal] = {}
    for row in result["data"]:
        symbol = str(row.get("symbol") or "").upper()
        if symbol in wanted:
            price = as_decimal(row.get("markPrice"), "0")
            if price > 0:
                prices[symbol] = price
    return prices


def _entry_adverse_drift_pct(side: str, planned_entry: Decimal, current_price: Decimal) -> Decimal | None:
    if planned_entry <= 0 or current_price <= 0:
        return None
    raw = ((current_price - planned_entry) / planned_entry) * Decimal("100")
    return raw if side == "long" else -raw


def _timeframe_cooldown_minutes(risk: dict[str, Any], timeframe: str) -> int:
    cooldowns = risk.get("cooldown_minutes_after_close_by_timeframe") or {}
    tf = str(timeframe or "").lower()
    if tf in cooldowns:
        return int(cooldowns[tf])
    if tf.endswith("m"):
        return int(risk.get("default_intraday_cooldown_minutes_after_close", 180))
    if tf.endswith("h"):
        return int(risk.get("default_swing_cooldown_minutes_after_close", 600))
    return 0


def _closed_position_cooldowns(runtime: Path, now: datetime, risk: dict[str, Any]) -> dict[str, dict[str, Any]]:
    path = runtime / "closed_positions.jsonl"
    cooldowns: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return cooldowns

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        symbol = str(row.get("symbol") or "").upper()
        timeframe = str(row.get("timeframe") or "").lower()
        closed_at = _parse_time(row.get("closed_at") or row.get("archived_at"))
        minutes = _timeframe_cooldown_minutes(risk, timeframe)
        if not symbol or not closed_at or minutes <= 0:
            continue
        expires_at = closed_at.timestamp() + minutes * 60
        if now.timestamp() >= expires_at:
            continue
        previous = cooldowns.get(symbol)
        if previous and previous["expires_at"].timestamp() >= expires_at:
            continue
        cooldowns[symbol] = {
            "symbol": symbol,
            "timeframe": timeframe,
            "closed_at": closed_at,
            "expires_at": datetime.fromtimestamp(expires_at, timezone.utc),
            "minutes": minutes,
            "plan_hash": row.get("plan_hash"),
            "close_reason": row.get("close_reason"),
        }
    return cooldowns


def _private_snapshot(client: BinanceClient, settings: dict[str, Any]) -> dict[str, Any]:
    if not settings.get("private_read_enabled", True):
        return {"enabled": False, "ok": None, "positions": [], "open_orders": []}

    position_result = client.signed_get("/fapi/v3/positionRisk")
    order_result = client.signed_get("/fapi/v1/openOrders")
    positions: list[dict[str, Any]] = []
    open_orders: list[dict[str, Any]] = []

    if position_result.get("ok") and isinstance(position_result.get("data"), list):
        for row in position_result["data"]:
            amount = as_decimal(row.get("positionAmt"), "0")
            if amount != 0:
                positions.append(
                    {
                        "symbol": row.get("symbol"),
                        "positionAmt": row.get("positionAmt"),
                        "entryPrice": row.get("entryPrice"),
                        "unRealizedProfit": row.get("unRealizedProfit"),
                        "positionSide": row.get("positionSide"),
                    }
                )
    if order_result.get("ok") and isinstance(order_result.get("data"), list):
        for row in order_result["data"]:
            open_orders.append(
                {
                    "symbol": row.get("symbol"),
                    "orderId": row.get("orderId"),
                    "side": row.get("side"),
                    "type": row.get("type"),
                    "status": row.get("status"),
                    "reduceOnly": row.get("reduceOnly"),
                }
            )

    return {
        "enabled": True,
        "ok": bool(position_result.get("ok")) and bool(order_result.get("ok")),
        "position_endpoint": {
            "ok": bool(position_result.get("ok")),
            "http_status": position_result.get("http_status"),
            "error": position_result.get("error"),
        },
        "open_orders_endpoint": {
            "ok": bool(order_result.get("ok")),
            "http_status": order_result.get("http_status"),
            "error": order_result.get("error"),
        },
        "positions": positions,
        "open_orders": open_orders,
    }


def _reject(plan: dict[str, Any], reasons: list[str]) -> dict[str, Any]:
    return {
        "plan_hash": plan.get("_v3_plan_hash"),
        "symbol": plan.get("symbol"),
        "side": plan.get("side"),
        "engine": plan.get("engine"),
        "timeframe": plan.get("timeframe"),
        "state": "REJECTED",
        "reasons": reasons,
    }


def _intent(plan: dict[str, Any], quantity: str, notional: Decimal, settings: dict[str, Any], risk: dict[str, Any]) -> dict[str, Any]:
    entry_side = _side_to_order_side(str(plan.get("side", "")))
    stop_side, tp_side = _protective_sides(str(plan.get("side", "")))
    return {
        "intent_version": "execution_layer_v3_order_intent_v1",
        "created_at": utc_now(),
        "mode": settings.get("mode"),
        "environment": settings.get("environment"),
        "plan_hash": plan.get("_v3_plan_hash"),
        "source_time": plan.get("_v3_source_time"),
        "symbol": plan.get("symbol"),
        "strategy": {
            "engine": plan.get("engine"),
            "timeframe": plan.get("timeframe"),
            "side": plan.get("side"),
            "score": plan.get("score"),
            "confidence": plan.get("confidence"),
        },
        "risk": {
            "margin_usdt": risk.get("margin_usdt_per_trade"),
            "leverage": risk.get("leverage"),
            "notional_usdt": str(notional),
        },
        "orders": {
            "entry": {
                "type": settings.get("default_order_type", "MARKET"),
                "side": entry_side,
                "quantity": quantity,
            },
            "stop_loss": {
                "type": "STOP_MARKET",
                "side": stop_side,
                "quantity": quantity,
                "stopPrice": plan.get("stop"),
                "workingType": settings.get("working_type", "MARK_PRICE"),
                "reduceOnly": True,
            },
            "take_profit_1": {
                "type": "TAKE_PROFIT_MARKET",
                "side": tp_side,
                "quantity": quantity,
                "stopPrice": plan.get("tp1"),
                "workingType": settings.get("working_type", "MARK_PRICE"),
                "reduceOnly": True,
            },
            "take_profit_2": {
                "type": "TAKE_PROFIT_MARKET",
                "side": tp_side,
                "quantity": quantity,
                "stopPrice": plan.get("tp2"),
                "workingType": settings.get("working_type", "MARK_PRICE"),
                "reduceOnly": True,
            },
        },
        "source_plan": {
            "entry": plan.get("entry"),
            "stop": plan.get("stop"),
            "tp1": plan.get("tp1"),
            "tp2": plan.get("tp2"),
            "partial_tp1_pct": plan.get("partial_tp1_pct"),
            "partial_tp2_pct": plan.get("partial_tp2_pct"),
            "break_even_after_tp1": plan.get("break_even_after_tp1"),
            "break_even_stop": plan.get("break_even_stop"),
            "trailing_enabled": plan.get("trailing_enabled"),
            "trailing_after": plan.get("trailing_after"),
            "trailing_mode": plan.get("trailing_mode"),
            "trailing_swing_lookback": plan.get("trailing_swing_lookback"),
            "trailing_atr_mult": plan.get("trailing_atr_mult"),
            "risk_level": plan.get("risk_level"),
            "policy_reasons": plan.get("policy_reasons", []),
        },
    }


def run_cycle(root: Path) -> dict[str, Any]:
    settings = read_json(root / "config" / "settings.json", default={})
    risk = read_json(root / "config" / "risk_policy.json", default={})
    runtime = Path(settings.get("runtime_dir") or root / "runtime")
    runtime.mkdir(parents=True, exist_ok=True)

    client = BinanceClient(settings)
    exchange_info = client.exchange_info(
        settings["exchange_info_cache_path"],
        int(settings.get("exchange_info_cache_seconds", 7200)),
    )
    private_snapshot = _private_snapshot(client, settings)
    open_position_symbols = {row.get("symbol") for row in private_snapshot.get("positions", [])}
    open_order_symbols = {row.get("symbol") for row in private_snapshot.get("open_orders", [])}
    symbol_index = build_symbol_index(exchange_info)
    source_meta, plans = load_tradeable_plans(settings["signal_tradeable_plans_path"])
    current_prices = _current_mark_prices(
        client,
        {str(plan.get("symbol") or "").upper() for plan in plans},
    )
    previous_state = read_json(runtime / "state.json", default={}) or {}
    processed = set(previous_state.get("processed_plan_hashes") or [])

    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    intents: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    cooldowns = _closed_position_cooldowns(runtime, now, risk)

    symbol_seen: set[str] = set()
    for plan in plans:
        reasons: list[str] = []
        symbol = str(plan.get("symbol") or "").upper()
        side = str(plan.get("side") or "").lower()
        timeframe = str(plan.get("timeframe") or "")
        age = plan_age_seconds(plan, now)

        if not symbol:
            reasons.append("missing_symbol")
        if plan.get("_v3_plan_hash") in processed:
            skipped.append(
                {
                    "plan_hash": plan.get("_v3_plan_hash"),
                    "symbol": symbol,
                    "side": side,
                    "engine": plan.get("engine"),
                    "timeframe": plan.get("timeframe"),
                    "state": "SKIPPED_ALREADY_PROCESSED",
                }
            )
            continue
        if age is None:
            reasons.append("missing_source_time")
        elif age > _max_plan_age_seconds(settings, timeframe):
            reasons.append(f"stale_plan_age_seconds_{int(age)}")
        if age is not None:
            entry_window = _entry_window_seconds(settings, timeframe)
            if age > entry_window:
                reasons.append(f"entry_window_expired_{int(age)}s_gt_{int(entry_window)}s")
            source_time = _parse_time(plan.get("_v3_source_time"))
            source_phase = _candle_phase_seconds(source_time, timeframe)
            submit_phase = _candle_phase_seconds(now, timeframe)
            if source_phase is not None and source_phase > entry_window:
                reasons.append(f"source_candle_phase_expired_{source_phase}s_gt_{int(entry_window)}s")
            if submit_phase is not None and submit_phase > entry_window:
                reasons.append(f"submit_candle_phase_expired_{submit_phase}s_gt_{int(entry_window)}s")
        if side not in {"long", "short"}:
            reasons.append(f"unsupported_side_{side}")
        if side == "long" and not risk.get("allow_long", True):
            reasons.append("long_disabled_by_risk_policy")
        if side == "short" and not risk.get("allow_short", True):
            reasons.append("short_disabled_by_risk_policy")
        if symbol in set(risk.get("symbol_blocklist") or []):
            reasons.append("symbol_blocklisted")
        allowlist = set(risk.get("symbol_allowlist") or [])
        if allowlist and symbol not in allowlist:
            reasons.append("symbol_not_in_allowlist")
        if float(plan.get("confidence") or 0) < float(risk.get("minimum_confidence", 0)):
            reasons.append("confidence_below_minimum")
        if float(plan.get("score") or 0) < float(risk.get("minimum_score", 0)):
            reasons.append("score_below_minimum")
        if settings.get("single_symbol_per_cycle", True) and symbol in symbol_seen:
            reasons.append("duplicate_symbol_in_cycle")
        symbol_seen.add(symbol)
        if symbol in open_position_symbols:
            reasons.append("symbol_has_open_exchange_position")
        if symbol in open_order_symbols:
            reasons.append("symbol_has_open_exchange_order")
        cooldown = cooldowns.get(symbol)
        if cooldown:
            remaining = int((cooldown["expires_at"] - now).total_seconds() // 60) + 1
            reasons.append(
                f"symbol_cooldown_after_close_{cooldown['timeframe']}_{remaining}m_remaining"
            )
        if private_snapshot.get("positions") and len(private_snapshot["positions"]) >= int(risk.get("max_open_positions", 1)):
            reasons.append("max_open_positions_reached")

        rule = symbol_index.get(symbol)
        reasons.extend(validate_symbol(symbol, rule))

        entry_price = as_decimal(plan.get("entry"), "0")
        current_price = current_prices.get(symbol)
        max_drift = _max_entry_adverse_drift_pct(settings, timeframe)
        adverse_drift = _entry_adverse_drift_pct(side, entry_price, current_price or Decimal("0"))
        if current_price is None:
            reasons.append("missing_current_mark_price")
        elif max_drift is not None and adverse_drift is not None and adverse_drift > max_drift:
            reasons.append(
                f"entry_adverse_drift_pct_{adverse_drift.quantize(Decimal('0.0001'))}_gt_{max_drift}%"
            )
        notional = as_decimal(risk.get("margin_usdt_per_trade"), "0") * as_decimal(risk.get("leverage"), "1")
        max_notional = as_decimal(risk.get("max_notional_usdt"), "0")
        min_notional = as_decimal(risk.get("min_notional_usdt"), "0")
        if max_notional and notional > max_notional:
            reasons.append("notional_above_policy_max")
        if min_notional and notional < min_notional:
            reasons.append("notional_below_policy_min")

        quantity = "0"
        if rule:
            quantity, quantity_reasons = quantity_from_notional(notional, entry_price, rule)
            reasons.extend(quantity_reasons)

        if reasons:
            rejected.append(_reject(plan, reasons))
            continue

        intent = _intent(plan, quantity, notional, settings, risk)
        accepted.append(
            {
                "plan_hash": plan.get("_v3_plan_hash"),
                "symbol": symbol,
                "side": side,
                "engine": plan.get("engine"),
                "timeframe": plan.get("timeframe"),
                "state": "ORDER_INTENT_BUILT",
                "quantity": quantity,
                "notional_usdt": str(notional),
                "source_candle_phase_seconds": _candle_phase_seconds(
                    _parse_time(plan.get("_v3_source_time")),
                    timeframe,
                ),
                "submit_candle_phase_seconds": _candle_phase_seconds(now, timeframe),
                "planned_entry": str(entry_price),
                "current_mark_price": str(current_price) if current_price is not None else None,
                "entry_adverse_drift_pct": str(adverse_drift) if adverse_drift is not None else None,
                "max_entry_adverse_drift_pct": str(max_drift) if max_drift is not None else None,
            }
        )
        intents.append(intent)
        if len(intents) >= int(settings.get("max_plans_per_cycle", 3)):
            break

    for intent in intents:
        append_jsonl(runtime / "order_intents.jsonl", intent)
        append_jsonl(
            runtime / "ledger.jsonl",
            {
                "created_at": utc_now(),
                "event": "ORDER_INTENT_BUILT",
                "plan_hash": intent["plan_hash"],
                "symbol": intent["symbol"],
                "mode": settings.get("mode"),
            },
        )

    new_processed = list(processed | {item["plan_hash"] for item in accepted if item.get("plan_hash")})
    state = {
        "updated_at": utc_now(),
        "version": "execution_layer_v3_state_v1",
        "mode": settings.get("mode"),
        "source": {
            "tradeable_plans_path": settings.get("signal_tradeable_plans_path"),
            "source_meta": source_meta,
            "plans_read": len(plans),
        },
        "exchange": {
            "exchange_info_symbols": len(symbol_index),
            "exchange_info_cached_at": exchange_info.get("_v3_cached_at"),
            "base_url": settings.get("base_url"),
            "public_base_url": settings.get("public_base_url"),
            "private_snapshot_ok": private_snapshot.get("ok"),
            "open_position_count": len(private_snapshot.get("positions", [])),
            "open_order_count": len(private_snapshot.get("open_orders", [])),
            "open_positions": private_snapshot.get("positions", []),
            "open_orders": private_snapshot.get("open_orders", []),
        },
        "cooldowns": {
            symbol: {
                "timeframe": item["timeframe"],
                "closed_at": item["closed_at"].isoformat(),
                "expires_at": item["expires_at"].isoformat(),
                "minutes": item["minutes"],
                "plan_hash": item.get("plan_hash"),
                "close_reason": item.get("close_reason"),
            }
            for symbol, item in sorted(cooldowns.items())
        },
        "summary": {
            "accepted_count": len(accepted),
            "rejected_count": len(rejected),
            "skipped_count": len(skipped),
            "intent_count": len(intents),
            "allow_order_submit": bool(settings.get("allow_order_submit")),
        },
        "accepted": accepted,
        "rejected": rejected[:50],
        "skipped": skipped[:50],
        "processed_plan_hashes": new_processed[-500:],
    }
    health = {
        "updated_at": state["updated_at"],
        "ok": True,
        "mode": settings.get("mode"),
        "plans_read": len(plans),
        "intent_count": len(intents),
        "accepted_symbols": [item["symbol"] for item in accepted],
        "rejected_count": len(rejected),
        "skipped_count": len(skipped),
        "exchange_info_symbols": len(symbol_index),
        "private_snapshot_ok": private_snapshot.get("ok"),
        "open_position_count": len(private_snapshot.get("positions", [])),
        "open_order_count": len(private_snapshot.get("open_orders", [])),
        "submit_enabled": bool(settings.get("allow_order_submit")),
    }
    atomic_write_json(runtime / "state.json", state)
    atomic_write_json(runtime / "health.json", health)
    return state

#!/usr/bin/env python3
"""Event-driven paper grid core.

This module has no network or filesystem dependencies. The live runner owns
Binance streams and persistence; tests feed deterministic market events here.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from typing import Any, Callable


EventSink = Callable[[dict[str, Any]], None]
ENGINE_VERSION = "grid_tracker_event_v2_candidate_v2_20260713"


def utc_iso(timestamp_ms: int) -> str:
    return datetime.fromtimestamp(timestamp_ms / 1000.0, tz=timezone.utc).isoformat()


def parse_iso_ms(value: str) -> int:
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def advice_id(candidate: dict[str, Any], generated_at: str) -> str:
    advice = candidate.get("advice") or {}
    payload = {
        "symbol": candidate.get("symbol"),
        "generated_at": generated_at,
        "mode": candidate.get("grid_mode"),
        "levels": advice.get("grid_levels"),
        "stop_lower": advice.get("stop_lower"),
        "stop_upper": advice.get("stop_upper"),
        "per_level_notional": advice.get("per_level_notional_usdt"),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "gadv2_" + hashlib.sha256(raw).hexdigest()[:20]


def new_state() -> dict[str, Any]:
    return {
        "schema_version": "grid_tracking_v2",
        "engine_version": ENGINE_VERSION,
        "candidate_source": "grid_candidates_v2",
        "updated_at": None,
        "active": [],
        "closed": [],
        "closed_advice_ids": [],
        "last_candidate_generated_at": None,
        "last_admission_generated_at": None,
        "admission": {"status": "not_checked", "rows": []},
        "data_quality": {"status": "bootstrapping", "gap_count": 0, "last_error": None},
    }


def candidate_score(candidate: dict[str, Any]) -> float:
    scores = candidate.get("scores") if isinstance(candidate.get("scores"), dict) else {}
    return float(scores.get("opportunity_score", candidate.get("risk_score", 0.0)) or 0.0)


def _finite_positive(value: Any) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError("expected finite positive value")
    return number


def _quantize(value: float, increment: float | None, rounding: str = ROUND_DOWN) -> float:
    if not increment or increment <= 0:
        return value
    raw = Decimal(str(value))
    step = Decimal(str(increment))
    units = (raw / step).to_integral_value(rounding=rounding)
    return float(units * step)


def _event(record: dict[str, Any], event_type: str, timestamp_ms: int, **payload: Any) -> dict[str, Any]:
    return {
        "schema_version": "grid_order_event_v2",
        "engine_version": ENGINE_VERSION,
        "event_type": event_type,
        "event_time": utc_iso(timestamp_ms),
        "event_time_ms": timestamp_ms,
        "record_id": record["record_id"],
        "advice_id": record["advice_id"],
        "symbol": record["symbol"],
        **payload,
    }


def _order(
    record: dict[str, Any], side: str, level_index: int, quantity: float,
    timestamp_ms: int, role: str, parent_fill_id: str | None = None,
) -> dict[str, Any]:
    sequence = int(record.get("next_order_sequence") or 1)
    record["next_order_sequence"] = sequence + 1
    return {
        "order_id": f"{record['record_id']}_o{sequence}",
        "side": side,
        "level_index": level_index,
        "price": float(record["levels"][level_index]),
        "quantity": round(quantity, 12),
        "filled_qty": 0.0,
        "remaining_qty": round(quantity, 12),
        "status": "open",
        "role": role,
        "parent_fill_id": parent_fill_id,
        "placed_at_ms": timestamp_ms,
    }


def build_record(
    candidate: dict[str, Any], generated_at: str, reference_price: float,
    timestamp_ms: int, config: dict[str, Any], emit: EventSink,
) -> dict[str, Any]:
    advice = candidate.get("advice") or {}
    symbol = str(candidate["symbol"]).upper()
    mode = candidate.get("grid_mode") or "neutral"
    if mode not in set(config.get("allowed_modes") or ["neutral"]):
        raise ValueError(f"unsupported grid mode: {mode}")
    rules = (config.get("symbol_rules") or {}).get(symbol, {})
    if config.get("require_symbol_rules") and not rules:
        raise ValueError(f"missing Binance symbol rules for {symbol}")
    tick_size = float(rules.get("tick_size") or 0.0)
    quantity_step = float(rules.get("quantity_step") or 0.0)
    min_quantity = float(rules.get("min_quantity") or 0.0)
    min_notional = float(rules.get("min_notional") or 0.0)
    levels = sorted({
        _quantize(_finite_positive(value), tick_size, ROUND_HALF_UP)
        for value in advice["grid_levels"]
    })
    if len(levels) < 3:
        raise ValueError("grid needs at least three unique levels")
    reference_price = _finite_positive(reference_price)
    band_low = _finite_positive(advice["grid_lower"])
    band_high = _finite_positive(advice["grid_upper"])
    stop_lower = _finite_positive(advice["stop_lower"])
    stop_upper = _finite_positive(advice["stop_upper"])
    if not (stop_lower < band_low <= reference_price <= band_high < stop_upper):
        raise ValueError("reference price must be inside grid band and stop envelope")

    adv_id = advice_id(candidate, generated_at)
    record = {
        "schema_version": "grid_record_v2",
        "engine_version": ENGINE_VERSION,
        "record_id": adv_id,
        "advice_id": adv_id,
        "advice_generated_at": generated_at,
        "symbol": symbol,
        "mode": mode,
        "risk_score": candidate.get("risk_score"),
        "opportunity_score": candidate_score(candidate),
        "candidate_schema_version": "grid_candidates_v2",
        "live_admission": candidate.get("live_admission") or {},
        "status": "active",
        "started_at": utc_iso(timestamp_ms),
        "started_at_ms": timestamp_ms,
        "closed_at": None,
        "close_reason": None,
        "reference_price": reference_price,
        "band_low": band_low,
        "band_high": band_high,
        "stop_lower": stop_lower,
        "stop_upper": stop_upper,
        "levels": levels,
        "per_level_notional_usdt": _finite_positive(advice["per_level_notional_usdt"]),
        "suggested_notional_usdt": _finite_positive(advice.get("suggested_notional_usdt") or 200.0),
        "margin_budget_usdt": advice.get("margin_budget_usdt"),
        "suggested_leverage": advice.get("suggested_leverage"),
        "symbol_rules": {
            "tick_size": tick_size,
            "quantity_step": quantity_step,
            "min_quantity": min_quantity,
            "min_notional": min_notional,
        },
        "orders": [],
        "lots": [],
        "next_order_sequence": 1,
        "next_fill_sequence": 1,
        "next_lot_sequence": 1,
        "realized_grid_pnl_usdt": 0.0,
        "unrealized_pnl_usdt": 0.0,
        "fees_paid_usdt": 0.0,
        "funding_pnl_usdt": 0.0,
        "total_net_pnl_usdt": 0.0,
        "completed_round_trips": 0,
        "completed_qty": 0.0,
        "mark_price": reference_price,
        "last_trade_price": reference_price,
        "last_trade_id": None,
        "last_event_time_ms": timestamp_ms,
        "current_funding_rate": None,
        "next_funding_time_ms": None,
        "last_funding_time_ms": None,
        "bid_price": None,
        "ask_price": None,
        "spread_bps": None,
        "max_spread_bps": 0.0,
        "mfe_total_pnl_usdt": 0.0,
        "mae_total_pnl_usdt": 0.0,
        "buy_hold_pnl_usdt": 0.0,
        "no_trade_pnl_usdt": 0.0,
        "blocked_candidate_epochs": 0,
        "candidate_status": "eligible",
        "candidate_reason": candidate.get("reason"),
        "data_quality": "ok",
        "gap_count": 0,
        "last_valuation_event_ms": 0,
    }

    per_level = record["per_level_notional_usdt"]
    for index, level in enumerate(levels):
        quantity = _quantize(per_level / level, quantity_step, ROUND_DOWN)
        if quantity <= 0 or quantity < min_quantity or quantity * level < min_notional:
            continue
        if level < reference_price:
            record["orders"].append(_order(record, "BUY", index, quantity, timestamp_ms, "initial"))
        elif level > reference_price:
            record["orders"].append(_order(record, "SELL", index, quantity, timestamp_ms, "initial"))

    if not any(order["side"] == "BUY" for order in record["orders"]):
        raise ValueError("neutral grid has no valid buy orders after symbol-rule quantization")
    if not any(order["side"] == "SELL" for order in record["orders"]):
        raise ValueError("neutral grid has no valid sell orders after symbol-rule quantization")

    emit(_event(record, "advice_admitted", timestamp_ms,
                reference_price=reference_price, mode=record["mode"], levels=levels,
                per_level_notional_usdt=per_level, order_count=len(record["orders"]),
                candidate_source="grid_candidates_v2", live_admission=record["live_admission"]))
    for order in record["orders"]:
        emit(_event(record, "order_placed", timestamp_ms, order=order.copy()))
    return record


def admit_candidates(
    state: dict[str, Any], candidates_doc: dict[str, Any], marks: dict[str, float],
    timestamp_ms: int, config: dict[str, Any], emit: EventSink,
) -> list[dict[str, Any]]:
    generated_at = str(candidates_doc.get("generated_at") or "")
    if not candidates_doc.get("ok") or not generated_at:
        return []
    age_seconds = max(0.0, (timestamp_ms - parse_iso_ms(generated_at)) / 1000.0)
    if age_seconds > float(config["candidate_max_age_seconds"]):
        return []

    eligible = [
        row for row in (candidates_doc.get("candidates") or [])
        if row.get("grid_eligible") and isinstance(row.get("advice"), dict)
    ]
    eligible.sort(key=candidate_score, reverse=True)
    active_symbols = {row["symbol"] for row in state.get("active") or [] if row.get("status") == "active"}
    capacity = max(0, int(config["top_n"]) - len(active_symbols))
    if capacity == 0:
        return []
    closed_ids = set(state.get("closed_advice_ids") or [])
    admitted: list[dict[str, Any]] = []
    for candidate in eligible:
        if len(admitted) >= capacity:
            break
        symbol = str(candidate.get("symbol") or "").upper()
        if not symbol or symbol in active_symbols:
            continue
        admission = candidate.get("live_admission") if isinstance(candidate.get("live_admission"), dict) else {}
        if config.get("require_live_admission") and admission.get("status") != "accepted":
            continue
        adv_id = advice_id(candidate, generated_at)
        if adv_id in closed_ids:
            continue
        mark = marks.get(symbol)
        if mark is None:
            continue
        try:
            record = build_record(candidate, generated_at, mark, timestamp_ms, config, emit)
        except (KeyError, TypeError, ValueError):
            continue
        state.setdefault("active", []).append(record)
        active_symbols.add(symbol)
        admitted.append(record)
    return admitted


def process_book_ticker(record: dict[str, Any], bid: float, ask: float, timestamp_ms: int) -> None:
    if record.get("status") != "active" or bid <= 0 or ask < bid:
        return
    record["bid_price"] = bid
    record["ask_price"] = ask
    mid = (bid + ask) / 2.0
    spread = ((ask - bid) / mid * 10000.0) if mid > 0 else 0.0
    record["spread_bps"] = round(spread, 6)
    record["max_spread_bps"] = round(max(float(record.get("max_spread_bps") or 0.0), spread), 6)
    record["last_event_time_ms"] = max(int(record.get("last_event_time_ms") or 0), timestamp_ms)


def _new_lot(record: dict[str, Any], side: str, quantity: float, price: float, fill_id: str) -> dict[str, Any]:
    sequence = int(record.get("next_lot_sequence") or 1)
    record["next_lot_sequence"] = sequence + 1
    return {
        "lot_id": f"{record['record_id']}_l{sequence}",
        "side": side,
        "quantity": round(quantity, 12),
        "entry_price": price,
        "entry_fill_id": fill_id,
    }


def _apply_position_fill(record: dict[str, Any], side: str, quantity: float, price: float, fill_id: str) -> None:
    remaining = quantity
    opposing = "SHORT" if side == "BUY" else "LONG"
    opened = "LONG" if side == "BUY" else "SHORT"
    for lot in list(record["lots"]):
        if remaining <= 1e-12 or lot["side"] != opposing:
            continue
        close_qty = min(remaining, float(lot["quantity"]))
        if opposing == "LONG":
            pnl = (price - float(lot["entry_price"])) * close_qty
        else:
            pnl = (float(lot["entry_price"]) - price) * close_qty
        record["realized_grid_pnl_usdt"] += pnl
        record["completed_qty"] += close_qty
        lot["quantity"] = round(float(lot["quantity"]) - close_qty, 12)
        remaining -= close_qty
        if lot["quantity"] <= 1e-12:
            record["lots"].remove(lot)
            record["completed_round_trips"] += 1
    if remaining > 1e-12:
        record["lots"].append(_new_lot(record, opened, remaining, price, fill_id))


def _place_replacement(
    record: dict[str, Any], source_order: dict[str, Any], quantity: float,
    timestamp_ms: int, fill_id: str, emit: EventSink,
) -> None:
    index = int(source_order["level_index"])
    if source_order["side"] == "BUY":
        target_index, target_side = index + 1, "SELL"
    else:
        target_index, target_side = index - 1, "BUY"
    if target_index < 0 or target_index >= len(record["levels"]):
        return
    order = _order(record, target_side, target_index, quantity, timestamp_ms, "replacement", fill_id)
    record["orders"].append(order)
    emit(_event(record, "order_placed", timestamp_ms, order=order.copy()))


def _apply_order_fill(
    record: dict[str, Any], order: dict[str, Any], quantity: float,
    timestamp_ms: int, market_trade: dict[str, Any], config: dict[str, Any], emit: EventSink,
) -> None:
    sequence = int(record.get("next_fill_sequence") or 1)
    record["next_fill_sequence"] = sequence + 1
    fill_id = f"{record['record_id']}_f{sequence}"
    quantity = min(quantity, float(order["remaining_qty"]))
    fill_price = float(order["price"])
    order["filled_qty"] = round(float(order["filled_qty"]) + quantity, 12)
    order["remaining_qty"] = round(max(0.0, float(order["quantity"]) - float(order["filled_qty"])), 12)
    order["status"] = "filled" if order["remaining_qty"] <= 1e-12 else "partial"
    fee = quantity * fill_price * float(config["maker_fee_rate"])
    record["fees_paid_usdt"] += fee
    _apply_position_fill(record, str(order["side"]), quantity, fill_price, fill_id)
    emit(_event(record, "order_fill", timestamp_ms, fill_id=fill_id,
                order_id=order["order_id"], side=order["side"], quantity=quantity,
                fill_price=fill_price, fee_usdt=fee, liquidity="maker",
                market_trade_id=int(market_trade["t"]),
                market_trade_price=float(market_trade["p"]),
                market_trade_quantity=float(market_trade["q"]),
                market_buyer_is_maker=bool(market_trade["m"]),
                trade_volume_participation_rate=float(config["trade_volume_participation_rate"]),
                order_status=order["status"]))
    _place_replacement(record, order, quantity, timestamp_ms, fill_id, emit)


def process_trade(
    record: dict[str, Any], trade: dict[str, Any], config: dict[str, Any], emit: EventSink,
) -> None:
    if record.get("status") != "active":
        return
    trade_id = int(trade.get("t") if trade.get("t") is not None else trade["a"])
    timestamp_ms = int(trade.get("T") or trade.get("E"))
    last_id = record.get("last_trade_id")
    if last_id is not None and trade_id <= int(last_id):
        return
    if last_id is not None and trade_id > int(last_id) + 1:
        record["gap_count"] = int(record.get("gap_count") or 0) + 1
        record["data_quality"] = "degraded_gap"
        emit(_event(record, "trade_gap", timestamp_ms,
                    expected_id=int(last_id) + 1, received_id=trade_id))

    trade_price = _finite_positive(trade["p"])
    trade_qty = _finite_positive(trade["q"])
    buyer_is_maker = bool(trade["m"])
    maker_side = "BUY" if buyer_is_maker else "SELL"
    available_qty = trade_qty * float(config["trade_volume_participation_rate"])
    eligible = [
        order for order in record["orders"]
        if order["status"] in {"open", "partial"}
        and order["side"] == maker_side
        and int(order["placed_at_ms"]) < timestamp_ms
        and ((maker_side == "BUY" and trade_price <= float(order["price"]))
             or (maker_side == "SELL" and trade_price >= float(order["price"])))
    ]
    eligible.sort(key=lambda order: float(order["price"]), reverse=(maker_side == "BUY"))
    for order in eligible:
        if available_qty <= 1e-12:
            break
        fill_qty = min(float(order["remaining_qty"]), available_qty)
        fill_qty = _quantize(fill_qty, float(record["symbol_rules"].get("quantity_step") or 0.0), ROUND_DOWN)
        if fill_qty <= 0:
            continue
        _apply_order_fill(record, order, fill_qty, timestamp_ms, trade, config, emit)
        available_qty -= fill_qty

    record["last_trade_id"] = trade_id
    record["last_trade_price"] = trade_price
    record["last_event_time_ms"] = max(int(record.get("last_event_time_ms") or 0), timestamp_ms)
    _valuation(record, float(record.get("mark_price") or trade_price))


def _position_quantities(record: dict[str, Any]) -> tuple[float, float, float]:
    long_qty = sum(float(lot["quantity"]) for lot in record["lots"] if lot["side"] == "LONG")
    short_qty = sum(float(lot["quantity"]) for lot in record["lots"] if lot["side"] == "SHORT")
    return long_qty, short_qty, long_qty - short_qty


def _valuation(record: dict[str, Any], mark_price: float) -> None:
    unrealized = 0.0
    for lot in record["lots"]:
        qty = float(lot["quantity"])
        entry = float(lot["entry_price"])
        unrealized += (mark_price - entry) * qty if lot["side"] == "LONG" else (entry - mark_price) * qty
    record["unrealized_pnl_usdt"] = round(unrealized, 8)
    record["realized_grid_pnl_usdt"] = round(float(record["realized_grid_pnl_usdt"]), 8)
    record["fees_paid_usdt"] = round(float(record["fees_paid_usdt"]), 8)
    record["funding_pnl_usdt"] = round(float(record["funding_pnl_usdt"]), 8)
    total = (float(record["realized_grid_pnl_usdt"]) + unrealized
             - float(record["fees_paid_usdt"]) + float(record["funding_pnl_usdt"]))
    record["total_net_pnl_usdt"] = round(total, 8)
    record["mfe_total_pnl_usdt"] = round(max(float(record.get("mfe_total_pnl_usdt") or 0.0), total), 8)
    record["mae_total_pnl_usdt"] = round(min(float(record.get("mae_total_pnl_usdt") or 0.0), total), 8)
    notional = float(record["suggested_notional_usdt"])
    record["buy_hold_pnl_usdt"] = round(notional * (mark_price - float(record["reference_price"]))
                                                  / float(record["reference_price"]), 8)


def apply_funding(
    record: dict[str, Any], funding_rate: float, mark_price: float,
    funding_time_ms: int, emit: EventSink,
) -> None:
    if record.get("last_funding_time_ms") is not None and funding_time_ms <= int(record["last_funding_time_ms"]):
        return
    _, _, net_qty = _position_quantities(record)
    payment = -net_qty * mark_price * funding_rate
    record["funding_pnl_usdt"] += payment
    record["last_funding_time_ms"] = funding_time_ms
    emit(_event(record, "funding_applied", funding_time_ms, funding_rate=funding_rate,
                mark_price=mark_price, net_quantity=net_qty, funding_pnl_usdt=payment))


def force_close(
    record: dict[str, Any], mark_price: float, timestamp_ms: int,
    reason: str, config: dict[str, Any], emit: EventSink,
) -> None:
    if record.get("status") != "active":
        return
    slippage = float(config["forced_exit_slippage_bps"]) / 10000.0
    taker_fee = float(config["taker_fee_rate"])
    for lot in list(record["lots"]):
        qty = float(lot["quantity"])
        if lot["side"] == "LONG":
            exit_price = mark_price * (1.0 - slippage)
            realized = (exit_price - float(lot["entry_price"])) * qty
            side = "SELL"
        else:
            exit_price = mark_price * (1.0 + slippage)
            realized = (float(lot["entry_price"]) - exit_price) * qty
            side = "BUY"
        fee = qty * exit_price * taker_fee
        record["realized_grid_pnl_usdt"] += realized
        record["fees_paid_usdt"] += fee
        emit(_event(record, "forced_exit_fill", timestamp_ms, lot_id=lot["lot_id"],
                    side=side, quantity=qty, mark_price=mark_price, exit_price=exit_price,
                    realized_pnl_usdt=realized, fee_usdt=fee, reason=reason))
    record["lots"] = []
    for order in record["orders"]:
        if order["status"] in {"open", "partial"}:
            order["status"] = "cancelled"
    record["status"] = "closed"
    record["closed_at"] = utc_iso(timestamp_ms)
    record["close_reason"] = reason
    record["mark_price"] = mark_price
    _valuation(record, mark_price)
    emit(_event(record, "record_closed", timestamp_ms, reason=reason,
                realized_grid_pnl_usdt=record["realized_grid_pnl_usdt"],
                fees_paid_usdt=record["fees_paid_usdt"],
                funding_pnl_usdt=record["funding_pnl_usdt"],
                final_total_net_pnl_usdt=record["total_net_pnl_usdt"]))


def process_mark_price(
    record: dict[str, Any], mark: dict[str, Any], config: dict[str, Any], emit: EventSink,
) -> None:
    if record.get("status") != "active":
        return
    timestamp_ms = int(mark.get("E") or mark.get("event_time_ms"))
    mark_price = _finite_positive(mark.get("p") or mark.get("mark_price"))
    funding_rate = float(mark.get("r") or mark.get("funding_rate") or 0.0)
    next_funding = int(mark.get("T") or mark.get("next_funding_time_ms") or 0)
    previous_next = record.get("next_funding_time_ms")
    previous_rate = record.get("current_funding_rate")
    if previous_next and previous_rate is not None and timestamp_ms >= int(previous_next):
        apply_funding(record, float(previous_rate), mark_price, int(previous_next), emit)
    record["mark_price"] = mark_price
    record["current_funding_rate"] = funding_rate
    if next_funding > timestamp_ms:
        record["next_funding_time_ms"] = next_funding
    record["last_event_time_ms"] = max(int(record.get("last_event_time_ms") or 0), timestamp_ms)
    _valuation(record, mark_price)

    valuation_interval_ms = int(float(config["valuation_event_interval_seconds"]) * 1000)
    if timestamp_ms - int(record.get("last_valuation_event_ms") or 0) >= valuation_interval_ms:
        long_qty, short_qty, net_qty = _position_quantities(record)
        emit(_event(record, "valuation", timestamp_ms, mark_price=mark_price,
                    realized_grid_pnl_usdt=record["realized_grid_pnl_usdt"],
                    unrealized_pnl_usdt=record["unrealized_pnl_usdt"],
                    fees_paid_usdt=record["fees_paid_usdt"], funding_pnl_usdt=record["funding_pnl_usdt"],
                    total_net_pnl_usdt=record["total_net_pnl_usdt"], long_qty=long_qty,
                    short_qty=short_qty, net_qty=net_qty, spread_bps=record.get("spread_bps"),
                    mfe_usdt=record["mfe_total_pnl_usdt"], mae_usdt=record["mae_total_pnl_usdt"]))
        record["last_valuation_event_ms"] = timestamp_ms

    age_days = (timestamp_ms - int(record["started_at_ms"])) / 86400000.0
    if mark_price <= float(record["stop_lower"]):
        force_close(record, mark_price, timestamp_ms, "stop_lower_break", config, emit)
    elif mark_price >= float(record["stop_upper"]):
        force_close(record, mark_price, timestamp_ms, "stop_upper_break", config, emit)
    elif age_days >= float(config["max_track_days"]):
        force_close(record, mark_price, timestamp_ms, "max_track_days", config, emit)


def sync_candidate_status(
    state: dict[str, Any], candidates_doc: dict[str, Any], timestamp_ms: int,
    config: dict[str, Any], emit: EventSink,
) -> None:
    by_symbol = {str(row.get("symbol") or "").upper(): row for row in candidates_doc.get("candidates") or []}
    hard_prefixes = tuple(str(value) for value in config.get("hard_exit_reason_prefixes") or [])
    threshold = int(config["blocked_candidate_epochs_to_exit"])
    for record in state.get("active") or []:
        if record.get("status") != "active":
            continue
        candidate = by_symbol.get(record["symbol"])
        reason = "candidate_absent" if candidate is None else str(candidate.get("reason") or "unknown")
        eligible = bool(candidate and candidate.get("grid_eligible"))
        hard = reason == "candidate_absent" or reason.startswith(hard_prefixes)
        if eligible:
            record["blocked_candidate_epochs"] = 0
            record["candidate_status"] = "eligible"
            record["candidate_reason"] = reason
            continue
        record["candidate_status"] = "blocked"
        record["candidate_reason"] = reason
        if hard:
            record["blocked_candidate_epochs"] = int(record.get("blocked_candidate_epochs") or 0) + 1
        if hard and int(record["blocked_candidate_epochs"]) >= threshold and record.get("mark_price"):
            force_close(record, float(record["mark_price"]), timestamp_ms,
                        f"candidate_policy:{reason}", config, emit)


def compact_state(state: dict[str, Any], timestamp_ms: int, closed_keep: int) -> None:
    active: list[dict[str, Any]] = []
    closed = list(state.get("closed") or [])
    closed_ids = list(state.get("closed_advice_ids") or [])
    for record in state.get("active") or []:
        if record.get("status") == "closed":
            closed.append(record)
            if record["advice_id"] not in closed_ids:
                closed_ids.append(record["advice_id"])
        else:
            active.append(record)
    state["active"] = active
    state["closed"] = closed[-closed_keep:]
    state["closed_advice_ids"] = closed_ids[-closed_keep * 2:]
    state["updated_at"] = utc_iso(timestamp_ms)


def validate_record(record: dict[str, Any], tolerance: float = 1e-6) -> list[str]:
    errors: list[str] = []
    expected = (float(record.get("realized_grid_pnl_usdt") or 0.0)
                + float(record.get("unrealized_pnl_usdt") or 0.0)
                - float(record.get("fees_paid_usdt") or 0.0)
                + float(record.get("funding_pnl_usdt") or 0.0))
    if abs(expected - float(record.get("total_net_pnl_usdt") or 0.0)) > tolerance:
        errors.append("total_net_pnl_invariant")
    for order in record.get("orders") or []:
        if float(order.get("remaining_qty") or 0.0) < -tolerance:
            errors.append(f"negative_order_remaining:{order.get('order_id')}")
        if abs(float(order.get("quantity") or 0.0)
               - float(order.get("filled_qty") or 0.0)
               - float(order.get("remaining_qty") or 0.0)) > tolerance:
            errors.append(f"order_quantity_invariant:{order.get('order_id')}")
    if any(float(lot.get("quantity") or 0.0) <= 0 for lot in record.get("lots") or []):
        errors.append("non_positive_lot_quantity")
    if record.get("status") == "closed" and record.get("lots"):
        errors.append("closed_record_has_open_lots")
    return errors


def summarize_data_quality(state: dict[str, Any]) -> dict[str, Any]:
    quality = dict(state.get("data_quality") or {})
    active = state.get("active") or []
    degraded = sorted(
        record["symbol"] for record in active
        if str(record.get("data_quality") or "").startswith("degraded")
    )
    quality["record_gap_count"] = sum(int(record.get("gap_count") or 0) for record in active)
    quality["degraded_symbols"] = degraded
    if degraded and quality.get("status") != "degraded_reconnecting":
        quality.setdefault("transport_status", quality.get("status"))
        quality["status"] = "degraded_record_gaps"
    elif not degraded and quality.get("status") == "degraded_record_gaps":
        quality["status"] = quality.get("transport_status") or "ok_trade_ws_mark_rest"
    return quality


def performance_snapshot(state: dict[str, Any], timestamp_ms: int) -> dict[str, Any]:
    active = state.get("active") or []
    closed = state.get("closed") or []
    errors = [
        {"record_id": record["record_id"], "errors": problems}
        for record in [*active, *closed]
        if (problems := validate_record(record))
    ]
    closed_totals = [float(record.get("total_net_pnl_usdt") or 0.0) for record in closed]
    return {
        "schema_version": "grid_performance_v2",
        "engine_version": ENGINE_VERSION,
        "updated_at": utc_iso(timestamp_ms),
        "mode": "paper_public_market_data_no_orders",
        "data_quality": summarize_data_quality(state),
        "active_count": len(active),
        "completed_count": len(closed),
        "promotion_gate": {"target_samples": 200, "current": len(closed)},
        "active_total_net_pnl_usdt": round(sum(float(r.get("total_net_pnl_usdt") or 0.0) for r in active), 6),
        "closed_total_net_pnl_usdt": round(sum(closed_totals), 6),
        "closed_expectancy_usdt": round(sum(closed_totals) / len(closed_totals), 6) if closed_totals else 0.0,
        "closed_success_rate_pct": round(100.0 * sum(value > 0 for value in closed_totals) / len(closed_totals), 2) if closed_totals else 0.0,
        "invariant_errors": errors,
        "active": [{
            key: record.get(key) for key in (
                "record_id", "symbol", "mode", "risk_score", "opportunity_score", "started_at", "candidate_status",
                "candidate_reason", "mark_price", "realized_grid_pnl_usdt", "unrealized_pnl_usdt",
                "fees_paid_usdt", "funding_pnl_usdt", "total_net_pnl_usdt", "completed_round_trips",
                "mfe_total_pnl_usdt", "mae_total_pnl_usdt", "buy_hold_pnl_usdt", "spread_bps",
                "max_spread_bps", "data_quality", "gap_count")
        } for record in active],
        "recent_closed": [{
            key: record.get(key) for key in (
                "record_id", "symbol", "mode", "started_at", "closed_at", "close_reason",
                "realized_grid_pnl_usdt", "fees_paid_usdt", "funding_pnl_usdt",
                "total_net_pnl_usdt", "completed_round_trips", "mfe_total_pnl_usdt",
                "mae_total_pnl_usdt", "buy_hold_pnl_usdt", "data_quality")
        } for record in closed[-20:]],
    }

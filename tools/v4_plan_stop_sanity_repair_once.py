#!/usr/bin/env python3
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from pathlib import Path
from typing import Any

ROOT = Path("/srv/ai-server/trading")
V4 = ROOT / "execution_layer_v4"
sys.path.insert(0, str(V4 / "src"))

from binance_client import BinanceClient  # noqa: E402


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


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


def fmt(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def symbol_rules() -> dict[str, dict[str, Decimal]]:
    exchange = read_json(V4 / "runtime/exchange_info.json", {})
    rules: dict[str, dict[str, Decimal]] = {}
    for row in exchange.get("symbols", []) if isinstance(exchange, dict) else []:
        symbol = row.get("symbol")
        if not symbol:
            continue
        tick = Decimal("0")
        step = Decimal("0")
        for item in row.get("filters", []):
            if item.get("filterType") == "PRICE_FILTER":
                tick = dec(item.get("tickSize"), "0")
            elif item.get("filterType") == "LOT_SIZE":
                step = dec(item.get("stepSize"), "0")
        rules[str(symbol)] = {"tick": tick, "step": step}
    return rules


def open_position_rows() -> list[dict[str, Any]]:
    state = read_json(V4 / "runtime/positions_state.json", {})
    rows: list[dict[str, Any]] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if value.get("position_open") and value.get("symbol"):
                rows.append(value)
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(state)
    unique: dict[str, dict[str, Any]] = {}
    for row in rows:
        unique[str(row.get("symbol") or "").upper()] = row
    return list(unique.values())


def best_current_stop(side: str, mark: Decimal, stop_orders: list[dict[str, Any]]) -> tuple[Decimal, dict[str, Any] | None]:
    best = Decimal("0")
    best_order: dict[str, Any] | None = None
    for order in stop_orders:
        trigger = dec(order.get("triggerPrice") or order.get("stopPrice") or order.get("price"), "0")
        if trigger <= 0:
            continue
        if best <= 0:
            best, best_order = trigger, order
        elif side == "long" and trigger > best and trigger < mark:
            best, best_order = trigger, order
        elif side == "short" and trigger < best and trigger > mark:
            best, best_order = trigger, order
    return best, best_order


def main() -> int:
    settings = read_json(V4 / "config/settings.json", {})
    client = BinanceClient(settings)
    rules = symbol_rules()
    results: list[dict[str, Any]] = []

    for row in open_position_rows():
        symbol = str(row.get("symbol") or "").upper()
        side = str(row.get("side") or "").lower()
        position = row.get("position") if isinstance(row.get("position"), dict) else {}
        plan = row.get("plan_snapshot") if isinstance(row.get("plan_snapshot"), dict) else {}
        mark = dec(position.get("markPrice") or position.get("entryPrice"), "0")
        qty = abs(dec(position.get("positionAmt"), "0"))
        plan_stop = dec(plan.get("stop") or plan.get("original_stop"), "0")
        if not symbol or side not in {"long", "short"} or mark <= 0 or qty <= 0 or plan_stop <= 0:
            results.append({"symbol": symbol, "ok": False, "action": "skip", "reason": "invalid_context"})
            continue

        tick = rules.get(symbol, {}).get("tick", Decimal("0"))
        step = rules.get(symbol, {}).get("step", Decimal("0"))
        new_stop = floor_step(plan_stop, tick) if side == "long" else ceil_step(plan_stop, tick)
        quantity = floor_step(qty, step)
        if quantity <= 0:
            results.append({"symbol": symbol, "ok": False, "action": "skip", "reason": "zero_quantity"})
            continue
        if (side == "long" and new_stop >= mark) or (side == "short" and new_stop <= mark):
            results.append({
                "symbol": symbol,
                "ok": False,
                "action": "skip",
                "reason": "plan_stop_not_protective_vs_mark",
                "side": side,
                "mark": str(mark),
                "new_stop": str(new_stop),
            })
            continue

        open_algo = client.open_algo_orders(symbol)
        if not open_algo.get("ok"):
            results.append({"symbol": symbol, "ok": False, "action": "skip", "reason": "open_algo_read_failed", "open_algo": open_algo})
            continue
        algo_rows = open_algo.get("data") if isinstance(open_algo.get("data"), list) else []
        stop_orders = [
            item for item in algo_rows
            if str(item.get("orderType") or "").upper() == "STOP_MARKET"
            and str(item.get("reduceOnly")).lower() in {"true", "1"}
        ]
        current_stop, _ = best_current_stop(side, mark, stop_orders)
        improves = (new_stop > current_stop) if side == "long" else (current_stop <= 0 or new_stop < current_stop)
        if not improves:
            results.append({
                "symbol": symbol,
                "ok": True,
                "action": "none",
                "reason": "current_stop_already_tighter_or_equal",
                "side": side,
                "mark": str(mark),
                "current_stop": str(current_stop),
                "new_stop": str(new_stop),
            })
            continue

        distance = abs(new_stop - current_stop) if current_stop > 0 else Decimal("999")
        min_distance = max(tick * Decimal("3"), mark * Decimal("0.0005"))
        if current_stop > 0 and distance < min_distance:
            results.append({
                "symbol": symbol,
                "ok": True,
                "action": "none",
                "reason": "difference_too_small",
                "current_stop": str(current_stop),
                "new_stop": str(new_stop),
            })
            continue

        client_id = "v4fix_" + hashlib.sha1(f"{symbol}|{new_stop}|{utc_now()}".encode()).hexdigest()[:24]
        request = {
            "symbol": symbol,
            "side": "SELL" if side == "long" else "BUY",
            "type": "STOP_MARKET",
            "triggerPrice": fmt(new_stop),
            "workingType": settings.get("working_type") or "MARK_PRICE",
            "clientAlgoId": client_id,
            "positionSide": "BOTH",
            "quantity": fmt(quantity),
            "reduceOnly": "true",
        }
        submit = client.submit_algo_order(request)
        verify = client.open_algo_orders(symbol)
        verified = False
        new_order: dict[str, Any] | None = None
        if verify.get("ok") and isinstance(verify.get("data"), list):
            for item in verify["data"]:
                trigger = dec(item.get("triggerPrice") or item.get("stopPrice") or item.get("price"), "0")
                if str(item.get("orderType") or "").upper() == "STOP_MARKET" and (
                    item.get("clientAlgoId") == client_id or abs(trigger - new_stop) <= max(tick, Decimal("0"))
                ):
                    verified = True
                    new_order = item
                    break
        cancels = []
        if verified:
            for order in stop_orders:
                if new_order and (
                    order.get("algoId") == new_order.get("algoId")
                    or order.get("clientAlgoId") == new_order.get("clientAlgoId")
                ):
                    continue
                if order.get("algoId"):
                    cancels.append(client.cancel_algo_order(symbol, algo_id=int(order["algoId"])))
                elif order.get("clientAlgoId"):
                    cancels.append(client.cancel_algo_order(symbol, client_algo_id=str(order["clientAlgoId"])))
        results.append({
            "symbol": symbol,
            "ok": bool(submit.get("ok") and verified),
            "action": "repair_submit",
            "side": side,
            "mark": str(mark),
            "old_stop": str(current_stop),
            "new_stop": fmt(new_stop),
            "request": request,
            "submit": submit,
            "verified": verified,
            "new_order": new_order,
            "cancel_old": cancels,
        })

    report = {"created_at": utc_now(), "mode": "plan_stop_sanity_repair_once", "results": results}
    write_json(V4 / "runtime/plan_stop_sanity_repair_result.json", report)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

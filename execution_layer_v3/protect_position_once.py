#!/usr/bin/env python3
from __future__ import annotations

import json
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from pathlib import Path
from typing import Any

from src.binance_client import BinanceClient
from src.io_utils import append_jsonl, atomic_write_json, read_json, utc_now
from src.symbol_rules import as_decimal, build_symbol_index, format_decimal, round_down_to_step


def _latest_intent(path: Path, symbol: str, plan_hash: str) -> dict[str, Any] | None:
    latest = None
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("symbol") == symbol and row.get("plan_hash") == plan_hash:
            latest = row
    return latest


def _round_price(value: Decimal, tick: Decimal, direction: str) -> str:
    if tick <= 0:
        return format_decimal(value)
    rounding = ROUND_UP if direction == "up" else ROUND_DOWN
    rounded = (value / tick).to_integral_value(rounding=rounding) * tick
    return format_decimal(rounded)


def _partial_qty(position_amt: Decimal, pct: Decimal, step: Decimal) -> str:
    qty = abs(position_amt) * pct
    return format_decimal(round_down_to_step(qty, step))


def main() -> int:
    root = Path(__file__).resolve().parent
    settings = read_json(root / "config" / "settings.json", default={})
    runtime = Path(settings.get("runtime_dir") or root / "runtime")
    entry = read_json(runtime / "entry_submit_result.json", default={}) or {}
    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "protect_position_once",
        "submitted": False,
    }

    if not entry.get("submitted"):
        result["status"] = "blocked"
        result["reasons"] = ["entry_not_submitted"]
        atomic_write_json(runtime / "protect_position_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    symbol = (entry.get("intent") or {}).get("symbol")
    plan_hash = (entry.get("intent") or {}).get("plan_hash")
    intent = _latest_intent(runtime / "order_intents.jsonl", symbol, plan_hash)
    if not intent:
        result["status"] = "blocked"
        result["reasons"] = ["matching_intent_not_found"]
        atomic_write_json(runtime / "protect_position_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    client = BinanceClient(settings)
    exchange_info = client.exchange_info(
        settings["exchange_info_cache_path"],
        int(settings.get("exchange_info_cache_seconds", 7200)),
    )
    symbol_rule = build_symbol_index(exchange_info).get(symbol) or {}
    tick_size = as_decimal((symbol_rule.get("rules") or {}).get("tick_size"), "0")
    pos = client.signed_get("/fapi/v3/positionRisk")
    open_orders = client.signed_get("/fapi/v1/openOrders", {"symbol": symbol})
    open_algo_orders = client.signed_get("/fapi/v1/openAlgoOrders", {"symbol": symbol})
    if not pos.get("ok") or not open_orders.get("ok"):
        result["status"] = "blocked"
        result["reasons"] = ["private_read_failed"]
        result["position_response"] = pos
        result["open_orders_response"] = open_orders
        atomic_write_json(runtime / "protect_position_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2
    if not open_algo_orders.get("ok"):
        result["status"] = "blocked"
        result["reasons"] = ["open_algo_read_failed"]
        result["open_algo_response"] = open_algo_orders
        atomic_write_json(runtime / "protect_position_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    position = None
    for row in pos.get("data") or []:
        if row.get("symbol") == symbol and float(row.get("positionAmt") or 0) != 0:
            position = row
            break
    if not position:
        result["status"] = "blocked"
        result["reasons"] = ["no_open_position"]
        atomic_write_json(runtime / "protect_position_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2
    if open_orders.get("data"):
        result["status"] = "blocked"
        result["reasons"] = ["symbol_already_has_open_orders"]
        result["open_orders"] = open_orders.get("data")
        atomic_write_json(runtime / "protect_position_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2
    if open_algo_orders.get("data"):
        result["status"] = "blocked"
        result["reasons"] = ["symbol_already_has_open_algo_orders"]
        result["open_algo_orders"] = open_algo_orders.get("data")
        atomic_write_json(runtime / "protect_position_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    stop = intent["orders"]["stop_loss"]
    tp1 = intent["orders"]["take_profit_1"]
    tp2 = intent["orders"].get("take_profit_2") or {}
    position_amt = as_decimal(position.get("positionAmt"), "0")
    source_plan = intent.get("source_plan") or {}
    partial_tp1_pct = as_decimal(source_plan.get("partial_tp1_pct"), "0.5")
    partial_tp2_pct = as_decimal(source_plan.get("partial_tp2_pct"), "0.5")
    step_size = as_decimal((symbol_rule.get("rules") or {}).get("market_step_size") or (symbol_rule.get("rules") or {}).get("step_size"), "0")
    price_direction_stop = "up" if position_amt < 0 else "down"
    price_direction_tp = "down" if position_amt < 0 else "up"
    stop_trigger = _round_price(as_decimal(stop["stopPrice"]), tick_size, price_direction_stop)
    tp_trigger = _round_price(as_decimal(tp1["stopPrice"]), tick_size, price_direction_tp)
    tp2_trigger = _round_price(as_decimal(tp2.get("stopPrice")), tick_size, price_direction_tp)
    tp1_qty = _partial_qty(position_amt, partial_tp1_pct, step_size)
    tp2_qty = _partial_qty(position_amt, partial_tp2_pct, step_size)
    stop_params = {
        "symbol": symbol,
        "side": stop["side"],
        "positionSide": "BOTH",
        "algoType": "CONDITIONAL",
        "type": stop["type"],
        "triggerPrice": stop_trigger,
        "closePosition": "true",
        "workingType": "CONTRACT_PRICE",
        "clientAlgoId": f"v3stop_{symbol}_{plan_hash[:12]}",
    }
    tp_params = {
        "symbol": symbol,
        "side": tp1["side"],
        "positionSide": "BOTH",
        "algoType": "CONDITIONAL",
        "type": tp1["type"],
        "quantity": tp1_qty,
        "triggerPrice": tp_trigger,
        "workingType": "CONTRACT_PRICE",
        "reduceOnly": "true",
        "clientAlgoId": f"v3tp1_{symbol}_{plan_hash[:12]}",
    }
    tp2_params = {
        "symbol": symbol,
        "side": tp2.get("side") or tp1["side"],
        "positionSide": "BOTH",
        "algoType": "CONDITIONAL",
        "type": tp2.get("type") or "TAKE_PROFIT_MARKET",
        "quantity": tp2_qty,
        "triggerPrice": tp2_trigger,
        "workingType": "CONTRACT_PRICE",
        "reduceOnly": "true",
        "clientAlgoId": f"v3tp2_{symbol}_{plan_hash[:12]}",
    }
    stop_resp = client.submit_algo_order(stop_params)
    tp_resp = client.submit_algo_order(tp_params) if stop_resp.get("ok") else {"ok": False, "skipped": "stop_submit_failed"}
    tp2_resp = client.submit_algo_order(tp2_params) if tp_resp.get("ok") else {"ok": False, "skipped": "tp1_submit_failed"}

    result.update(
        {
            "status": "protected" if stop_resp.get("ok") and tp_resp.get("ok") and tp2_resp.get("ok") else "protect_failed",
            "submitted": bool(stop_resp.get("ok") and tp_resp.get("ok") and tp2_resp.get("ok")),
            "symbol": symbol,
            "plan_hash": plan_hash,
            "position": {
                "positionAmt": position.get("positionAmt"),
                "entryPrice": position.get("entryPrice"),
                "positionSide": position.get("positionSide"),
            },
            "profit_lock_plan": {
                "partial_tp1_pct": str(partial_tp1_pct),
                "partial_tp2_pct": str(partial_tp2_pct),
                "break_even_after_tp1": source_plan.get("break_even_after_tp1"),
                "break_even_stop": source_plan.get("break_even_stop"),
                "trailing_enabled": source_plan.get("trailing_enabled"),
                "trailing_after": source_plan.get("trailing_after"),
                "trailing_mode": source_plan.get("trailing_mode"),
            },
            "requests": {"stop_loss": stop_params, "take_profit_1": tp_params, "take_profit_2": tp2_params},
            "responses": {"stop_loss": stop_resp, "take_profit_1": tp_resp, "take_profit_2": tp2_resp},
        }
    )
    atomic_write_json(runtime / "protect_position_result.json", result)
    append_jsonl(
        runtime / "ledger.jsonl",
        {
            "created_at": utc_now(),
            "event": "POSITION_PROTECTION_PLACED" if result["submitted"] else "POSITION_PROTECTION_FAILED",
            "symbol": symbol,
            "plan_hash": plan_hash,
        },
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["submitted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

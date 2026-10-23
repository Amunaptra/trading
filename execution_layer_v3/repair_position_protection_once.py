#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from pathlib import Path
from typing import Any

from src.binance_client import BinanceClient
from src.io_utils import append_jsonl, atomic_write_json, read_json, utc_now
from src.symbol_rules import as_decimal, build_symbol_index, format_decimal, round_down_to_step


def _round_price(value: Decimal, tick: Decimal, direction: str) -> str:
    if tick <= 0:
        return format_decimal(value)
    rounding = ROUND_UP if direction == "up" else ROUND_DOWN
    return format_decimal((value / tick).to_integral_value(rounding=rounding) * tick)


def _partial_qty(position_amt: Decimal, pct: Decimal, step: Decimal) -> str:
    return format_decimal(round_down_to_step(abs(position_amt) * pct, step))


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


def _exchange_position(client: BinanceClient, symbol: str) -> dict[str, Any] | None:
    res = client.signed_get("/fapi/v2/positionRisk", {"symbol": symbol})
    if not res.get("ok"):
        return None
    for row in res.get("data") or []:
        if row.get("symbol") == symbol and as_decimal(row.get("positionAmt"), "0") != 0:
            return row
    return {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", required=True)
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parent
    settings = read_json(root / "config" / "settings.json", default={}) or {}
    runtime = Path(settings.get("runtime_dir") or root / "runtime")
    symbol = args.symbol.upper()
    state = read_json(runtime / "positions" / symbol / "state.json", default={}) or {}
    plan = state.get("plan_snapshot") or {}
    plan_hash = state.get("plan_hash")
    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "repair_position_protection_once",
        "symbol": symbol,
        "plan_hash": plan_hash,
        "submitted": False,
    }

    if not state.get("position_open"):
        result["status"] = "blocked"
        result["reasons"] = ["position_not_open"]
        atomic_write_json(runtime / "positions" / symbol / "repair_position_protection_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2
    if not plan_hash or not plan:
        result["status"] = "blocked"
        result["reasons"] = ["missing_plan_hash_or_plan_snapshot"]
        atomic_write_json(runtime / "positions" / symbol / "repair_position_protection_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    client = BinanceClient(settings)
    live_position = _exchange_position(client, symbol)
    if live_position is None:
        result["status"] = "blocked"
        result["reasons"] = ["live_position_verify_failed"]
        atomic_write_json(runtime / "positions" / symbol / "repair_position_protection_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2
    if not live_position:
        result["status"] = "blocked"
        result["reasons"] = ["live_position_not_open"]
        atomic_write_json(runtime / "positions" / symbol / "repair_position_protection_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    open_algos = client.signed_get("/fapi/v1/openAlgoOrders", {"symbol": symbol})
    if not open_algos.get("ok"):
        result["status"] = "blocked"
        result["reasons"] = ["open_algo_read_failed"]
        result["open_algo_response"] = open_algos
        atomic_write_json(runtime / "positions" / symbol / "repair_position_protection_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2
    open_algo_orders = open_algos.get("data") or []
    existing_stop = next((o for o in open_algo_orders if o.get("orderType") == "STOP_MARKET"), None)
    existing_tp1 = next((o for o in open_algo_orders if "tp1" in str(o.get("clientAlgoId", "")).lower()), None)
    existing_tp2 = next((o for o in open_algo_orders if "tp2" in str(o.get("clientAlgoId", "")).lower()), None)

    exchange_info = client.exchange_info(settings["exchange_info_cache_path"], int(settings.get("exchange_info_cache_seconds", 7200)))
    rule = build_symbol_index(exchange_info).get(symbol) or {}
    rules = rule.get("rules") or {}
    tick_size = as_decimal(rules.get("tick_size"), "0")
    step_size = as_decimal(rules.get("market_step_size") or rules.get("step_size"), "0")
    position = live_position
    position_amt = as_decimal(position.get("positionAmt"), "0")
    if position_amt == 0:
        result["status"] = "blocked"
        result["reasons"] = ["zero_position_amt"]
        atomic_write_json(runtime / "positions" / symbol / "repair_position_protection_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    side = "BUY" if position_amt < 0 else "SELL"
    price_direction_stop = "up" if position_amt < 0 else "down"
    price_direction_tp = "down" if position_amt < 0 else "up"
    reconcile = read_json(runtime / "positions" / symbol / "reconcile_result.json", default={}) or {}
    recommended_stop = ((reconcile.get("profit_lock") or {}).get("recommended_stop_update") or {}).get("new_stop")
    stop_trigger = _round_price(
        as_decimal(recommended_stop or plan.get("stop") or plan.get("initial_stop")),
        tick_size,
        price_direction_stop,
    )
    tp1_trigger = _round_price(as_decimal(plan.get("tp1")), tick_size, price_direction_tp)
    tp2_trigger = _round_price(as_decimal(plan.get("tp2")), tick_size, price_direction_tp)
    tp1_qty = _partial_qty(position_amt, Decimal("0.5"), step_size)
    tp2_qty = _partial_qty(position_amt, Decimal("0.5"), step_size)
    suffix = plan_hash[:12]
    intent = _latest_intent(runtime / "order_intents.jsonl", symbol, str(plan_hash)) or {}
    initial_qty = as_decimal(((intent.get("orders") or {}).get("entry") or {}).get("quantity"), "0")
    partial_tp1_pct = as_decimal(plan.get("partial_tp1_pct"), "0")
    tp1_already_filled = False
    if initial_qty > 0 and partial_tp1_pct > 0:
        expected_after_tp1 = initial_qty * (Decimal("1") - partial_tp1_pct)
        tp1_already_filled = abs(position_amt) <= expected_after_tp1 * Decimal("1.01")

    stop_params = {
        "symbol": symbol,
        "side": side,
        "positionSide": "BOTH",
        "algoType": "CONDITIONAL",
        "type": "STOP_MARKET",
        "triggerPrice": stop_trigger,
        "closePosition": "true",
        "workingType": "CONTRACT_PRICE",
        "clientAlgoId": f"v3repair_stop_{symbol}_{suffix}",
    }
    tp1_params = {
        "symbol": symbol,
        "side": side,
        "positionSide": "BOTH",
        "algoType": "CONDITIONAL",
        "type": "TAKE_PROFIT_MARKET",
        "quantity": tp1_qty,
        "triggerPrice": tp1_trigger,
        "workingType": "CONTRACT_PRICE",
        "reduceOnly": "true",
        "clientAlgoId": f"v3repair_tp1_{symbol}_{suffix}",
    }
    tp2_params = {
        "symbol": symbol,
        "side": side,
        "positionSide": "BOTH",
        "algoType": "CONDITIONAL",
        "type": "TAKE_PROFIT_MARKET",
        "quantity": tp2_qty,
        "triggerPrice": tp2_trigger,
        "workingType": "CONTRACT_PRICE",
        "reduceOnly": "true",
        "clientAlgoId": f"v3repair_tp2_{symbol}_{suffix}",
    }

    stop_resp = {"ok": True, "skipped": "stop_already_exists", "order": existing_stop}
    tp1_resp = {"ok": True, "skipped": "tp1_already_exists", "order": existing_tp1}
    tp2_resp = {"ok": True, "skipped": "tp2_already_exists", "order": existing_tp2}
    if not existing_stop:
        stop_resp = client.submit_algo_order(stop_params)
    if not existing_tp1 and tp1_already_filled:
        tp1_resp = {"ok": True, "skipped": "tp1_already_filled"}
    if not existing_tp1 and not tp1_already_filled:
        tp1_resp = client.submit_algo_order(tp1_params)
    if not existing_tp2:
        tp2_resp = client.submit_algo_order(tp2_params)

    missing = [
        name
        for name, existing in (("stop", existing_stop), ("tp1", existing_tp1), ("tp2", existing_tp2))
        if not existing and not (name == "tp1" and tp1_already_filled)
    ]
    ok = bool(stop_resp.get("ok") and tp1_resp.get("ok") and tp2_resp.get("ok"))
    result.update(
        {
            "status": "protected_repaired" if ok and missing else "ok_no_missing_protection" if ok else "repair_failed",
            "submitted": bool(ok and missing),
            "missing_before_repair": missing,
            "tp1_already_filled": tp1_already_filled,
            "open_algo_orders_before_repair": open_algo_orders,
            "requests": {"stop_loss": stop_params, "take_profit_1": tp1_params, "take_profit_2": tp2_params},
            "responses": {"stop_loss": stop_resp, "take_profit_1": tp1_resp, "take_profit_2": tp2_resp},
        }
    )
    atomic_write_json(runtime / "positions" / symbol / "repair_position_protection_result.json", result)
    append_jsonl(
        runtime / "ledger.jsonl",
        {
            "created_at": utc_now(),
            "event": "POSITION_PROTECTION_REPAIRED" if ok else "POSITION_PROTECTION_REPAIR_FAILED",
            "symbol": symbol,
            "plan_hash": plan_hash,
        },
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

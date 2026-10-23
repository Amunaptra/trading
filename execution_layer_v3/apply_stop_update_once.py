#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from decimal import ROUND_DOWN, ROUND_UP, Decimal
from pathlib import Path
from typing import Any

from src.binance_client import BinanceClient
from src.io_utils import append_jsonl, atomic_write_json, read_json, utc_now
from src.symbol_rules import as_decimal, build_symbol_index, format_decimal


def _round_price(value: Decimal, tick: Decimal, direction: str) -> str:
    if tick <= 0:
        return format_decimal(value)
    rounding = ROUND_UP if direction == "up" else ROUND_DOWN
    return format_decimal((value / tick).to_integral_value(rounding=rounding) * tick)


def _exchange_position(client: BinanceClient, symbol: str) -> dict[str, Any] | None:
    res = client.signed_get("/fapi/v2/positionRisk", {"symbol": symbol})
    if not res.get("ok"):
        return None
    for row in res.get("data") or []:
        if row.get("symbol") == symbol and as_decimal(row.get("positionAmt"), "0") != 0:
            return row
    return {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--symbol")
    args, _ = parser.parse_known_args(argv)

    root = Path(__file__).resolve().parent
    settings = read_json(root / "config" / "settings.json", default={})
    runtime = Path(settings.get("runtime_dir") or root / "runtime")
    reconcile_path = runtime / "reconcile_result.json"
    if args.symbol:
        scoped = runtime / "positions" / args.symbol / "reconcile_result.json"
        if scoped.exists():
            reconcile_path = scoped
    reconcile = read_json(reconcile_path, default={}) or {}
    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "apply_stop_update_once",
        "submitted": False,
        "mode": "single_recommended_stop_update",
    }

    if reconcile.get("mode") != "read_only":
        result["status"] = "blocked"
        result["reasons"] = ["reconcile_result_missing_or_invalid"]
        atomic_write_json(runtime / "apply_stop_update_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    recommendation = ((reconcile.get("profit_lock") or {}).get("recommended_stop_update") or {})
    if not recommendation:
        result["status"] = "blocked"
        result["reasons"] = ["no_recommended_stop_update"]
        atomic_write_json(runtime / "apply_stop_update_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    symbol = reconcile.get("symbol")
    plan_hash = reconcile.get("plan_hash")
    position = reconcile.get("position") or {}
    protection = reconcile.get("protection") or {}
    stop_algo = protection.get("stop_algo") or {}
    if not symbol or not plan_hash:
        result["status"] = "blocked"
        result["reasons"] = ["missing_symbol_or_plan_hash"]
        atomic_write_json(runtime / "apply_stop_update_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    side = "SELL" if position.get("side") == "long" else "BUY"
    new_stop = recommendation.get("new_stop")
    if not new_stop:
        result["status"] = "blocked"
        result["reasons"] = ["missing_recommended_new_stop"]
        atomic_write_json(runtime / "apply_stop_update_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    client = BinanceClient(settings)
    live_position = _exchange_position(client, str(symbol))
    if live_position is None:
        result.update(
            {
                "status": "blocked",
                "reasons": ["live_position_verify_failed"],
                "symbol": symbol,
                "plan_hash": plan_hash,
            }
        )
        atomic_write_json(runtime / "apply_stop_update_result.json", result)
        atomic_write_json(runtime / "positions" / str(symbol) / "apply_stop_update_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2
    if not live_position:
        result.update(
            {
                "status": "blocked",
                "reasons": ["live_position_not_open"],
                "symbol": symbol,
                "plan_hash": plan_hash,
            }
        )
        atomic_write_json(runtime / "apply_stop_update_result.json", result)
        atomic_write_json(runtime / "positions" / str(symbol) / "apply_stop_update_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    exchange_info = client.exchange_info(
        settings["exchange_info_cache_path"],
        int(settings.get("exchange_info_cache_seconds", 7200)),
    )
    rule = build_symbol_index(exchange_info).get(str(symbol)) or {}
    tick_size = as_decimal((rule.get("rules") or {}).get("tick_size"), "0")
    price_direction = "down" if position.get("side") == "long" else "up"
    rounded_new_stop = _round_price(as_decimal(new_stop), tick_size, price_direction)

    cancel: dict[str, Any] = {"ok": True, "skipped": "no_existing_stop_algo"}
    if stop_algo:
        cancel = client.cancel_algo_order(
            symbol=symbol,
            algo_id=stop_algo.get("algoId"),
            client_algo_id=stop_algo.get("clientAlgoId"),
        )
    if stop_algo and not cancel.get("ok"):
        result.update(
            {
                "status": "cancel_failed",
                "submitted": False,
                "symbol": symbol,
                "plan_hash": plan_hash,
                "recommendation": recommendation,
                "cancel_response": cancel,
            }
        )
        atomic_write_json(runtime / "apply_stop_update_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 1

    new_client_id = f"v3su_{symbol}_{plan_hash[:6]}_{int(time.time()) % 1000000}"
    payload: dict[str, Any] = {
        "symbol": symbol,
        "side": side,
        "positionSide": "BOTH",
        "algoType": "CONDITIONAL",
        "type": "STOP_MARKET",
        "triggerPrice": rounded_new_stop,
        "closePosition": "true",
        "workingType": "CONTRACT_PRICE",
        "clientAlgoId": new_client_id,
    }
    submit = client.submit_algo_order(payload)
    result.update(
        {
            "status": ("stop_updated" if stop_algo else "stop_created_from_recommendation")
            if submit.get("ok")
            else "new_stop_submit_failed",
            "submitted": bool(submit.get("ok")),
            "symbol": symbol,
            "plan_hash": plan_hash,
            "recommendation": recommendation,
            "old_stop_algo": {
                "algoId": stop_algo.get("algoId"),
                "clientAlgoId": stop_algo.get("clientAlgoId"),
                "triggerPrice": stop_algo.get("triggerPrice"),
            },
            "new_stop_request": payload,
            "rounded_new_stop": rounded_new_stop,
            "cancel_response": cancel,
            "submit_response": submit,
        }
    )
    atomic_write_json(runtime / "apply_stop_update_result.json", result)
    if symbol:
        atomic_write_json(runtime / "positions" / str(symbol) / "apply_stop_update_result.json", result)
    append_jsonl(
        runtime / "ledger.jsonl",
        {
            "created_at": utc_now(),
            "event": "STOP_UPDATE_APPLIED" if result["submitted"] else "STOP_UPDATE_FAILED",
            "symbol": symbol,
            "plan_hash": plan_hash,
            "reason": recommendation.get("reason"),
            "new_stop": rounded_new_stop,
            "raw_new_stop": new_stop,
            "created_missing_stop": bool(result["submitted"] and not stop_algo),
        },
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["submitted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

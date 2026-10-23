#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from binance_client import BinanceClient  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal("0")


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fmt(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def exchange_filters(client: BinanceClient, symbol: str) -> tuple[Decimal, Decimal]:
    res = client.public_get("/fapi/v1/exchangeInfo", {"symbol": symbol})
    data = res.get("data") if isinstance(res, dict) else {}
    symbols = data.get("symbols") if isinstance(data, dict) else []
    filters = {f.get("filterType"): f for f in (symbols[0].get("filters") if symbols else [])}
    tick = dec((filters.get("PRICE_FILTER") or {}).get("tickSize") or "0.00000001")
    step = dec((filters.get("LOT_SIZE") or {}).get("stepSize") or "0.00000001")
    return tick, step


def floor_step(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return value
    return (value // step) * step


def ceil_step(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return value
    return ((value + step - Decimal("0.000000000000000001")) // step) * step


def open_positions(client: BinanceClient) -> list[dict[str, Any]]:
    res = client.position_risk()
    rows = res.get("data") if isinstance(res, dict) else []
    if not isinstance(rows, list):
        return []
    return [row for row in rows if dec(row.get("positionAmt")) != 0]


def open_algos(client: BinanceClient) -> list[dict[str, Any]]:
    res = client.open_algo_orders()
    rows = res.get("data") if isinstance(res, dict) else []
    return rows if isinstance(rows, list) else []


def cancel_all_algos_for_symbols(client: BinanceClient, symbols: set[str]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for symbol in sorted(s for s in symbols if s):
        res = client.signed_delete("/fapi/v1/algoOpenOrders", {"symbol": symbol})
        results.append({"symbol": symbol, "cancel_all_algo_response": res})
        time.sleep(0.15)
    return results


def close_positions(client: BinanceClient, positions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for pos in positions:
        symbol = str(pos.get("symbol") or "").upper()
        amt = dec(pos.get("positionAmt"))
        if not symbol or amt == 0:
            continue
        side = "SELL" if amt > 0 else "BUY"
        tick, step = exchange_filters(client, symbol)
        qty = fmt(floor_step(abs(amt), step))
        mark = dec(pos.get("markPrice") or pos.get("entryPrice"))
        params = {
            "symbol": symbol,
            "side": side,
            "type": "MARKET",
            "quantity": qty,
            "reduceOnly": "true",
            "positionSide": "BOTH",
            "newClientOrderId": f"v4manualclose{int(time.time()) % 1000000}{symbol[:8]}"[:36],
        }
        res = client.submit_order(params)
        fallback_params = None
        fallback_res = None
        err = res.get("error") if isinstance(res, dict) else None
        if not res.get("ok") and isinstance(err, dict) and err.get("code") == -2022:
            fallback_params = dict(params)
            fallback_params.pop("reduceOnly", None)
            fallback_params["newClientOrderId"] = f"v4manualflat{int(time.time()) % 1000000}{symbol[:8]}"[:36]
            fallback_res = client.submit_order(fallback_params)
        limit_attempts = []
        time.sleep(0.6)
        still_open = any(str(r.get("symbol") or "").upper() == symbol and dec(r.get("positionAmt")) != 0 for r in open_positions(client))
        if still_open and mark > 0:
            raw_price = mark * (Decimal("0.95") if side == "SELL" else Decimal("1.05"))
            price = floor_step(raw_price, tick) if side == "SELL" else ceil_step(raw_price, tick)
            for reduce_only in (True, False):
                limit_params = {
                    "symbol": symbol,
                    "side": side,
                    "type": "LIMIT",
                    "timeInForce": "IOC",
                    "quantity": qty,
                    "price": fmt(price),
                    "positionSide": "BOTH",
                    "newClientOrderId": f"v4manualioc{int(time.time()) % 1000000}{symbol[:8]}"[:36],
                }
                if reduce_only:
                    limit_params["reduceOnly"] = "true"
                limit_res = client.submit_order(limit_params)
                limit_attempts.append({"params": limit_params, "response": limit_res})
                time.sleep(0.8)
                still_open = any(str(r.get("symbol") or "").upper() == symbol and dec(r.get("positionAmt")) != 0 for r in open_positions(client))
                if not still_open:
                    break
        results.append({
            "symbol": symbol,
            "positionAmt": str(amt),
            "params": params,
            "close_response": res,
            "fallback_params": fallback_params,
            "fallback_close_response": fallback_res,
            "limit_attempts": limit_attempts,
        })
        time.sleep(0.25)
    return results


def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    client = BinanceClient(settings)

    before_positions = open_positions(client)
    before_algos = open_algos(client)
    symbols = {str(row.get("symbol") or "").upper() for row in before_positions}
    symbols.update(str(row.get("symbol") or "").upper() for row in before_algos)

    cancel_before = cancel_all_algos_for_symbols(client, symbols)
    close_rows = close_positions(client, before_positions)
    time.sleep(1.5)

    mid_positions = open_positions(client)
    mid_algos = open_algos(client)
    symbols_after = {str(row.get("symbol") or "").upper() for row in mid_positions}
    symbols_after.update(str(row.get("symbol") or "").upper() for row in mid_algos)
    cancel_after = cancel_all_algos_for_symbols(client, symbols_after)
    time.sleep(1.0)

    after_positions = open_positions(client)
    after_algos = open_algos(client)

    out = {
        "updated_at": utc_now(),
        "action": "close_all_demo_positions_once",
        "before_position_count": len(before_positions),
        "before_algo_count": len(before_algos),
        "cancel_before": cancel_before,
        "close_rows": close_rows,
        "mid_position_count": len(mid_positions),
        "mid_algo_count": len(mid_algos),
        "cancel_after": cancel_after,
        "after_position_count": len(after_positions),
        "after_algo_count": len(after_algos),
        "after_positions": after_positions,
        "after_algos": after_algos,
        "ok": len(after_positions) == 0 and len(after_algos) == 0,
    }
    write_json(runtime / "manual_clean_start_exchange_reset_result.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())


from __future__ import annotations

import json
import hashlib
import sys
import time
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from binance_client_layer.gateway.client import BinanceGatewayClient  # noqa: E402
from execution_telemetry import chain_id_from, emit_chain_event  # noqa: E402

OUT = ROOT / "binance_client_layer" / "runtime" / "gateway_emergency_stop_open_positions_result.json"
INTENTS = ROOT / "runtime" / "order_intents.jsonl"

client = BinanceGatewayClient(ROOT)
emit_chain_event(
    "emergency_started",
    source_file="binance_client_layer/scripts/gateway_emergency_stop_open_positions.py",
    runtime_dir=ROOT / "runtime",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def dec(x, default="0") -> Decimal:
    try:
        if x is None or x == "":
            return Decimal(default)
        return Decimal(str(x))
    except Exception:
        return Decimal(default)


def price_up(x: Decimal, tick: Decimal) -> Decimal:
    return (x / tick).to_integral_value(rounding=ROUND_UP) * tick


def price_down(x: Decimal, tick: Decimal) -> Decimal:
    return (x / tick).to_integral_value(rounding=ROUND_DOWN) * tick


def qty_down(x: Decimal, step: Decimal) -> Decimal:
    return (x / step).to_integral_value(rounding=ROUND_DOWN) * step


def fmt(x: Decimal) -> str:
    s = format(x.normalize(), "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def safe_client_order_id(prefix: str, symbol: str) -> str:
    digest = hashlib.sha1(symbol.encode("utf-8", errors="ignore")).hexdigest()[:10]
    stamp = datetime.now(timezone.utc).strftime("%H%M%S")
    return f"{prefix}_{digest}_{stamp}"[:36]


def latest_intent_for(symbol: str) -> dict:
    latest = {}
    if not INTENTS.exists():
        return latest
    try:
        lines = INTENTS.read_text(encoding="utf-8").splitlines()
    except Exception:
        return latest
    for line in lines[-3000:]:
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if str(obj.get("symbol") or "").upper() == symbol.upper():
            latest = obj
    return latest


def plan_from_intent(intent: dict) -> dict:
    if not isinstance(intent, dict):
        return {}
    plan = intent.get("source_plan")
    if isinstance(plan, dict):
        return plan
    src = intent.get("source_candidate")
    if isinstance(src, dict) and isinstance(src.get("source_plan"), dict):
        return src["source_plan"]
    return {}


def exchange_filters(symbol: str) -> tuple[Decimal, Decimal, Decimal]:
    symbol = symbol.upper()
    last_error = None
    row = None
    for attempt in range(1, 4):
        ex = client.public("exchange_info", {"symbol": symbol}, timeout=20)
        data = ex.get("data") if isinstance(ex, dict) else None
        symbols = data.get("symbols") if isinstance(data, dict) else []
        row = next((s for s in symbols if str(s.get("symbol") or "").upper() == symbol), None)
        if row is not None:
            break
        last_error = f"exchangeInfo missing for {symbol} symbols={len(symbols) if isinstance(symbols, list) else 'n/a'}"
        time.sleep(0.2 * attempt)
    if row is None:
        raise RuntimeError(last_error or f"exchangeInfo missing for {symbol}")
    filters = {f.get("filterType"): f for f in row.get("filters", [])}
    tick = dec(filters["PRICE_FILTER"]["tickSize"])
    step = dec(filters["LOT_SIZE"]["stepSize"])
    min_qty = dec(filters["LOT_SIZE"]["minQty"])
    return tick, step, min_qty


def existing_stop_for(symbol: str, close_side: str) -> list[dict]:
    for attempt in range(1, 4):
        rows = []
        for fn in (client.open_orders, client.open_algo_orders):
            try:
                res = fn(symbol)
            except Exception:
                continue
            data = res.get("data") if isinstance(res, dict) else []
            if not isinstance(data, list):
                continue
            for o in data:
                typ = str(o.get("type") or o.get("orderType") or o.get("origType") or "").upper()
                side = str(o.get("side") or "").upper()
                reduce_only = str(o.get("reduceOnly") or "").lower() == "true" or bool(o.get("closePosition"))
                if side == close_side and reduce_only and "STOP" in typ:
                    rows.append(o)
        if rows:
            return rows
        time.sleep(0.2 * attempt)
    return []


def open_positions_with_retry() -> list[dict]:
    last = None
    for _ in range(10):
        res = client.position_risk()
        last = res
        data = res.get("data") if isinstance(res, dict) else []
        if isinstance(data, list):
            rows = [r for r in data if dec(r.get("positionAmt")) != 0]
            if rows:
                return rows
            # valid empty read
            return []
        time.sleep(0.5)
    return []


positions = open_positions_with_retry()
emit_chain_event(
    "emergency_position_scan",
    source_file="binance_client_layer/scripts/gateway_emergency_stop_open_positions.py",
    runtime_dir=ROOT / "runtime",
    open_position_count=len(positions),
)
results = []

for pos in positions:
    symbol = str(pos.get("symbol") or "").upper()
    amt = dec(pos.get("positionAmt"))
    if not symbol or amt == 0:
        continue

    close_side = "SELL" if amt > 0 else "BUY"
    side_name = "long" if amt > 0 else "short"

    existing = existing_stop_for(symbol, close_side)
    if existing:
        emit_chain_event(
            "emergency_existing_stop_seen",
            chain_id=chain_id_from(latest_intent_for(symbol)),
            symbol=symbol,
            source_file="binance_client_layer/scripts/gateway_emergency_stop_open_positions.py",
            runtime_dir=ROOT / "runtime",
            existing_stop_count=len(existing),
        )
        results.append({
            "symbol": symbol,
            "ok": True,
            "status": "already_protected",
            "existing_stop_count": len(existing),
            "existing": existing[:3],
        })
        continue

    qty_abs = abs(amt)
    entry = dec(pos.get("entryPrice"))
    mark = dec(pos.get("markPrice"), str(entry))

    intent = latest_intent_for(symbol)
    plan = plan_from_intent(intent)

    stop_raw = plan.get("stop") or plan.get("original_stop")
    if stop_raw is None:
        if amt > 0:
            stop = entry * Decimal("0.990")
            stop_source = "fallback_long_entry_minus_1pct"
        else:
            stop = entry * Decimal("1.010")
            stop_source = "fallback_short_entry_plus_1pct"
    else:
        stop = dec(stop_raw)
        stop_source = "source_plan_stop"

    if amt > 0 and stop >= mark:
        stop = mark * Decimal("0.990")
        stop_source = "fallback_long_mark_minus_1pct_because_plan_stop_not_below_mark"
    if amt < 0 and stop <= mark:
        stop = mark * Decimal("1.010")
        stop_source = "fallback_short_mark_plus_1pct_because_plan_stop_not_above_mark"

    try:
        tick, step, min_qty = exchange_filters(symbol)
    except Exception as exc:
        emit_chain_event(
            "emergency_exchange_filters_unavailable",
            chain_id=chain_id_from(intent),
            symbol=symbol,
            source_file="binance_client_layer/scripts/gateway_emergency_stop_open_positions.py",
            runtime_dir=ROOT / "runtime",
            error=str(exc),
        )
        results.append({
            "symbol": symbol,
            "ok": False,
            "status": "exchange_filters_unavailable",
            "position_side": side_name,
            "positionAmt": str(amt),
            "entry": str(entry),
            "mark": str(mark),
            "stop_source": stop_source,
            "error": str(exc),
        })
        continue

    stop_price = price_down(stop, tick) if amt > 0 else price_up(stop, tick)
    qty = qty_down(qty_abs, step)

    if qty < min_qty:
        results.append({
            "symbol": symbol,
            "ok": False,
            "status": "qty_below_min_qty",
            "qty": str(qty),
            "min_qty": str(min_qty),
        })
        continue

    # Binance Futures newClientOrderId is ASCII-only and max 36 chars.
    cid = safe_client_order_id("v4es", symbol)

    params = {
        "symbol": symbol,
        "side": close_side,
        "type": "STOP_MARKET",
        "algoType": "CONDITIONAL",
        "triggerPrice": fmt(stop_price),
        "quantity": fmt(qty),
        "reduceOnly": "true",
        "workingType": "MARK_PRICE",
        "clientAlgoId": cid,
        "positionSide": "BOTH",
    }

    submit = client.signed_write("new_algo_order", params, timeout=20)
    emit_chain_event(
        "emergency_stop_submit_response",
        chain_id=chain_id_from(intent),
        symbol=symbol,
        source_file="binance_client_layer/scripts/gateway_emergency_stop_open_positions.py",
        runtime_dir=ROOT / "runtime",
        ok=bool(isinstance(submit, dict) and submit.get("ok")),
        http_status=submit.get("http_status") if isinstance(submit, dict) else None,
        order_id=(submit.get("data") or {}).get("orderId") if isinstance(submit, dict) and isinstance(submit.get("data"), dict) else None,
        client_order_id=cid,
    )

    results.append({
        "symbol": symbol,
        "ok": bool(isinstance(submit, dict) and submit.get("ok")),
        "status": "submitted" if isinstance(submit, dict) and submit.get("ok") else "submit_failed",
        "position_side": side_name,
        "positionAmt": str(amt),
        "entry": str(entry),
        "mark": str(mark),
        "qty": str(qty),
        "stop_source": stop_source,
        "stop_price": str(stop_price),
        "params": params,
        "submit": submit,
    })

out = {
    "updated_at": utc_now(),
    "open_position_count": len(positions),
    "submitted": any(r.get("status") == "submitted" for r in results),
    "already_protected": any(r.get("status") == "already_protected" for r in results),
    "results": results,
}

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
print(json.dumps(out, indent=2, ensure_ascii=False))
emit_chain_event(
    "emergency_finished",
    source_file="binance_client_layer/scripts/gateway_emergency_stop_open_positions.py",
    runtime_dir=ROOT / "runtime",
    open_position_count=len(positions),
    submitted=out.get("submitted"),
    already_protected=out.get("already_protected"),
    result_count=len(results),
)

if not positions:
    raise SystemExit(0)
if any(r.get("ok") for r in results):
    raise SystemExit(0)
raise SystemExit(2)

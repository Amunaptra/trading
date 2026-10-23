#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from binance_client import BinanceClient  # noqa: E402
from quality_telemetry import epoch_ms, read_jsonl_tail, record_quality_event  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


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


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)




def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
def dec(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None or value == "":
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def parse_ms(value: Any) -> int | None:
    try:
        if value is None:
            return None
        text = str(value)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        return int(datetime.fromisoformat(text).timestamp() * 1000)
    except Exception:
        return None


def intent_symbols(settings: dict[str, Any]) -> dict[str, int]:
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    active_symbols: set[str] = set()

    positions_state = read_json(runtime / "positions_state.json", {})
    if isinstance(positions_state, dict):
        for row in positions_state.get("positions") or []:
            if not isinstance(row, dict):
                continue
            symbol = str(row.get("symbol") or ((row.get("position") or {}).get("symbol")) or "").upper()
            if symbol:
                active_symbols.add(symbol)

    lifecycle = read_json(runtime / "lifecycle_reconcile.json", {})
    if isinstance(lifecycle, dict):
        for order in lifecycle.get("open_orders") or []:
            if not isinstance(order, dict):
                continue
            symbol = str(order.get("symbol") or "").upper()
            if symbol:
                active_symbols.add(symbol)

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    lookback_ms = int(settings.get("recent_fills_lookback_ms", 48 * 60 * 60 * 1000))
    intent_lookback_ms = int(settings.get("recent_fills_intent_symbol_lookback_ms", 6 * 60 * 60 * 1000))
    intent_symbol_limit = int(settings.get("recent_fills_intent_symbol_limit", 30))

    out: dict[str, int] = {}

    # Always include active/open symbols with wider lookback.
    for symbol in sorted(active_symbols):
        out[symbol] = now_ms - lookback_ms

    # Include bounded recent intent symbols so just-closed symbols are still queried.
    rows = read_jsonl(Path(settings.get("order_intents_path") or runtime / "order_intents.jsonl"), 5000)
    recent_rows: list[tuple[int, str]] = []
    for row in rows:
        symbol = str(row.get("symbol") or "").upper()
        created = parse_ms(row.get("created_at") or row.get("generated_at"))
        if not symbol or not created:
            continue
        if now_ms - created <= intent_lookback_ms:
            recent_rows.append((created, symbol))

    # Newest first, unique symbols.
    recent_rows.sort(reverse=True)
    added = 0
    for created, symbol in recent_rows:
        if symbol not in out:
            out[symbol] = created
            added += 1
        else:
            out[symbol] = min(out[symbol], created)
        if added >= intent_symbol_limit:
            break

    return out

def intent_created_index(settings: dict[str, Any], runtime: Path) -> dict[str, list[int]]:
    rows = read_jsonl(Path(settings.get("order_intents_path") or runtime / "order_intents.jsonl"), 5000)
    out: dict[str, list[int]] = {}
    for row in rows:
        symbol = str(row.get("symbol") or "").upper()
        created = parse_ms(row.get("created_at"))
        if symbol and created:
            out.setdefault(symbol, []).append(created)
    for values in out.values():
        values.sort()
    return out


def nearest_intent_before(index: dict[str, list[int]], symbol: str, trade_time_ms: int, max_gap_ms: int) -> int | None:
    values = index.get(str(symbol or "").upper()) or []
    best = None
    for created in values:
        if created <= trade_time_ms:
            best = created
        else:
            break
    if best is None:
        return None
    if trade_time_ms - best > max_gap_ms:
        return None
    return best


def quality_seen_fill_keys(runtime: Path) -> set[tuple[str, str, str]]:
    seen: set[tuple[str, str, str]] = set()
    for event in read_jsonl_tail(runtime / "execution_quality_events.jsonl", 5000):
        if event.get("event") != "entry_fill":
            continue
        symbol = str(event.get("symbol") or "").upper()
        order_id = str(event.get("order_id") or "")
        trade_id = str(event.get("trade_id") or "")
        if symbol and (order_id or trade_id):
            seen.add((symbol, order_id, trade_id))
    return seen




def quality_seen_partial_exit_keys(runtime: Path) -> set[tuple[str, str, str]]:
    seen: set[tuple[str, str, str]] = set()
    for event in read_jsonl_tail(runtime / "execution_quality_events.jsonl", 5000):
        if event.get("event") != "partial_exit":
            continue
        symbol = str(event.get("symbol") or "").upper()
        order_id = str(event.get("order_id") or "")
        trade_id = str(event.get("trade_id") or "")
        if symbol and (order_id or trade_id):
            seen.add((symbol, order_id, trade_id))
    return seen


def should_record_partial_exit_event(settings: dict[str, Any], trade_time_ms: int, seen: set[tuple[str, str, str]], row: dict[str, Any]) -> bool:
    symbol = str(row.get("symbol") or "").upper()
    order_id = str(row.get("orderId") or "")
    trade_id = str(row.get("id") or "")
    if (symbol, order_id, trade_id) in seen:
        return False
    lookback_ms = int(settings.get("quality_partial_exit_event_lookback_ms", 6 * 60 * 60 * 1000))
    return epoch_ms() - trade_time_ms <= lookback_ms
def should_record_fill_event(settings: dict[str, Any], trade_time_ms: int, seen: set[tuple[str, str, str]], row: dict[str, Any]) -> bool:
    symbol = str(row.get("symbol") or "").upper()
    order_id = str(row.get("orderId") or "")
    trade_id = str(row.get("id") or "")
    if (symbol, order_id, trade_id) in seen:
        return False
    lookback_ms = int(settings.get("quality_fill_event_lookback_ms", 2 * 60 * 60 * 1000))
    return epoch_ms() - trade_time_ms <= lookback_ms


def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "v4_sync_recent_fills_once",
        "symbols": [],
        "trades": [],
        "realized_pnl_usdt": "0",
        "commission_usdt": "0",
        "net_pnl_usdt": "0",
    }
    client = BinanceClient(settings)
    if not client.has_credentials():
        result["status"] = "blocked"
        result["reasons"] = ["missing_binance_api_credentials"]
        atomic_write(runtime / "recent_fills.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    symbols = intent_symbols(settings)
    result["symbols"] = sorted(symbols)
    realized = Decimal("0")
    commission = Decimal("0")
    trades = []
    seen_fill_keys = quality_seen_fill_keys(runtime)
    seen_partial_exit_keys = quality_seen_partial_exit_keys(runtime)
    intent_index = intent_created_index(settings, runtime)
    max_intent_fill_gap_ms = int(settings.get("quality_max_intent_fill_gap_ms", 60 * 60 * 1000))
    for symbol, start_ms in symbols.items():
        res = client.user_trades(symbol, 100)
        if not res.get("ok"):
            trades.append({"symbol": symbol, "status": "read_failed", "response": res})
            continue
        for row in res.get("data") or []:
            trade_time = int(row.get("time") or 0)
            if trade_time < start_ms:
                continue
            pnl = dec(row.get("realizedPnl"))
            fee = dec(row.get("commission"))
            realized += pnl
            commission += fee
            trade_iso = datetime.fromtimestamp(trade_time / 1000, timezone.utc).isoformat()
            trades.append({
                "time": trade_iso,
                "symbol": row.get("symbol"),
                "orderId": row.get("orderId"),
                "side": row.get("side"),
                "price": row.get("price"),
                "qty": row.get("qty"),
                "realizedPnl": str(pnl),
                "commission": str(fee),
                "maker": row.get("maker"),
            })
            if should_record_fill_event(settings, trade_time, seen_fill_keys, row):
                nearest_intent_ms = nearest_intent_before(intent_index, row.get("symbol"), trade_time, max_intent_fill_gap_ms)
                payload = {
                    "symbol": row.get("symbol"),
                    "order_id": row.get("orderId"),
                    "trade_id": row.get("id"),
                    "trade_time": trade_iso,
                    "fill_price": row.get("price"),
                    "fill_qty": row.get("qty"),
                    "realized_pnl_usdt": str(pnl),
                    "commission_usdt": str(fee),
                    "maker": row.get("maker"),
                    "side": row.get("side"),
                }
                if nearest_intent_ms is not None:
                    payload["nearest_intent_to_fill_latency_ms"] = int(trade_time - nearest_intent_ms)
                    payload["nearest_intent_at"] = datetime.fromtimestamp(nearest_intent_ms / 1000, timezone.utc).isoformat()
                else:
                    payload["nearest_intent_to_fill_latency_ms"] = None
                    payload["nearest_intent_match"] = "missing_or_too_old"
                record_quality_event(settings, ROOT, "entry_fill", payload)
                seen_fill_keys.add((str(row.get("symbol") or "").upper(), str(row.get("orderId") or ""), str(row.get("id") or "")))


            # Partial exit / TP fill telemetry is independent from entry_fill dedupe.
            partial_key = (str(row.get("symbol") or "").upper(), str(row.get("orderId") or ""), str(row.get("id") or ""))
            if pnl != 0 and should_record_partial_exit_event(settings, trade_time, seen_partial_exit_keys, row):
                partial_payload = {
                    "symbol": row.get("symbol"),
                    "order_id": row.get("orderId"),
                    "trade_id": row.get("id"),
                    "trade_time": trade_iso,
                    "exit_side": row.get("side"),
                    "exit_price": row.get("price"),
                    "exit_qty": row.get("qty"),
                    "realized_pnl_usdt": str(pnl),
                    "commission_usdt": str(fee),
                    "net_realized_pnl_usdt": str(pnl - fee),
                    "maker": row.get("maker"),
                    "event_source": "sync_recent_fills_once",
                    "classification": "partial_or_full_exit_fill_realized_pnl_nonzero",
                }
                nearest_intent_ms = nearest_intent_before(intent_index, row.get("symbol"), trade_time, max_intent_fill_gap_ms)
                if nearest_intent_ms is not None:
                    partial_payload["nearest_intent_to_exit_latency_ms"] = int(trade_time - nearest_intent_ms)
                    partial_payload["nearest_intent_at"] = datetime.fromtimestamp(nearest_intent_ms / 1000, timezone.utc).isoformat()
                else:
                    partial_payload["nearest_intent_to_exit_latency_ms"] = None
                    partial_payload["nearest_intent_match"] = "missing_or_too_old"

                record_quality_event(settings, ROOT, "partial_exit", partial_payload)
                append_jsonl(runtime / "partial_exits.jsonl", {**partial_payload, "created_at": utc_now()})
                seen_partial_exit_keys.add(partial_key)
    result["trades"] = sorted(trades, key=lambda x: str(x.get("time") or ""), reverse=True)[:300]
    result["realized_pnl_usdt"] = str(realized)
    result["commission_usdt"] = str(commission)
    result["net_pnl_usdt"] = str(realized - commission)
    result["status"] = "ok"
    atomic_write(runtime / "recent_fills.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

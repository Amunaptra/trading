#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
LLM_RUNTIME = ROOT / "research_lab" / "rooms" / "llm_signal_trader_lab" / "runtime"
V4_RUNTIME = ROOT / "execution_layer_v4" / "runtime"
OUT = ROOT / "research_lab" / "reports" / "llm_execution_funnel_report.json"


def parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000 if value > 1_000_000_000_000 else value, tz=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if isinstance(obj, dict):
                rows.append(obj)
    except Exception:
        pass
    return rows


def row_time(row: dict[str, Any], keys: tuple[str, ...]) -> datetime | None:
    for key in keys:
        dt = parse_time(row.get(key))
        if dt:
            return dt
    return None


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def is_llm_identity(row: dict[str, Any]) -> bool:
    text = json.dumps(row, ensure_ascii=False).lower()
    return "llm_v4:" in text or '"source_label": "llm"' in text or '"source": "llm"' in text


def signal_key(row: dict[str, Any]) -> str:
    return "|".join(
        str(row.get(key) or "")
        for key in ("symbol", "timeframe", "side", "entry_style")
    )


def entry_order(row: dict[str, Any]) -> dict[str, Any]:
    orders = row.get("orders") if isinstance(row.get("orders"), dict) else {}
    entry = orders.get("entry") if isinstance(orders.get("entry"), dict) else {}
    return entry


def client_order_id(row: dict[str, Any]) -> str:
    entry = entry_order(row)
    return str(
        entry.get("newClientOrderId")
        or row.get("client_order_id")
        or row.get("clientOrderId")
        or row.get("origClientOrderId")
        or ""
    )


def exchange_event_client_id(row: dict[str, Any]) -> str:
    params = row.get("params") if isinstance(row.get("params"), dict) else {}
    response = row.get("response_data") if isinstance(row.get("response_data"), dict) else {}
    return str(
        params.get("newClientOrderId")
        or params.get("origClientOrderId")
        or params.get("clientOrderId")
        or response.get("clientOrderId")
        or response.get("origClientOrderId")
        or ""
    )


def open_orders_by_client(runtime: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name in ("lifecycle_reconcile.json", "fast_exchange_snapshot.json"):
        payload = read_json(runtime / name, {})
        for row in (payload.get("open_orders") or payload.get("orders") or []):
            if not isinstance(row, dict):
                continue
            cid = str(row.get("clientOrderId") or "")
            if cid:
                out[cid] = row
    return out


def open_positions_by_symbol(runtime: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name in ("positions_state.json", "lifecycle_reconcile.json", "fast_exchange_snapshot.json"):
        payload = read_json(runtime / name, {})
        for row in payload.get("positions") or []:
            if not isinstance(row, dict):
                continue
            symbol = str(row.get("symbol") or "").upper()
            position = row.get("position") if isinstance(row.get("position"), dict) else row
            amount = safe_float(position.get("positionAmt"))
            is_open = bool(row.get("position_open")) or abs(amount) > 0
            if symbol and is_open:
                out[symbol] = row
    return out


def classify_intent(
    intent: dict[str, Any],
    exchange_by_client: dict[str, dict[str, Any]],
    open_order_by_client: dict[str, dict[str, Any]],
    open_position_by_symbol: dict[str, dict[str, Any]],
    closed_by_plan_prefix: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    symbol = str(intent.get("symbol") or "").upper()
    cid = client_order_id(intent)
    plan_hash = str(intent.get("plan_hash") or "")
    exchange = exchange_by_client.get(cid) if cid else None
    response = exchange.get("response_data") if isinstance(exchange, dict) and isinstance(exchange.get("response_data"), dict) else {}
    open_order = open_order_by_client.get(cid) if cid else None
    closed = closed_by_plan_prefix.get(plan_hash[:12]) if plan_hash else None
    position = open_position_by_symbol.get(symbol)

    if closed:
        status = "closed"
        detail = str(closed.get("outcome") or closed.get("status") or "")
    elif position:
        status = "position_open"
        pos = position.get("position") if isinstance(position.get("position"), dict) else position
        detail = f"entry={pos.get('entryPrice') or pos.get('entry_price') or ''}"
    elif open_order:
        status = "open_order"
        detail = str(open_order.get("status") or "NEW")
    elif response:
        order_status = str(response.get("status") or "").upper()
        executed = safe_float(response.get("executedQty"))
        status = f"exchange_{order_status or 'ACK'}"
        detail = f"executedQty={executed:g}"
    else:
        status = "intent_only"
        detail = ""

    return {
        "created_at": intent.get("created_at"),
        "symbol": symbol,
        "timeframe": intent.get("timeframe"),
        "side": intent.get("side"),
        "engine": intent.get("engine"),
        "entry_type": intent.get("entry_type"),
        "entry_style": (intent.get("source_plan") or {}).get("entry_style") if isinstance(intent.get("source_plan"), dict) else None,
        "client_order_id": cid,
        "plan_hash": plan_hash,
        "status": status,
        "detail": detail,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=float, default=24.0)
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=max(args.hours, 0.1))

    signal_events = [
        r for r in read_jsonl(LLM_RUNTIME / "llm_signal_events.jsonl")
        if (row_time(r, ("generated_at", "ts", "created_at")) or datetime.min.replace(tzinfo=timezone.utc)) >= cutoff
    ]
    skip_events = [
        r for r in read_jsonl(LLM_RUNTIME / "llm_skip_events.jsonl")
        if (row_time(r, ("ts", "generated_at", "created_at")) or datetime.min.replace(tzinfo=timezone.utc)) >= cutoff
    ]
    order_intents = [
        r for r in read_jsonl(V4_RUNTIME / "order_intents.jsonl")
        if (row_time(r, ("created_at", "ts", "updated_at")) or datetime.min.replace(tzinfo=timezone.utc)) >= cutoff and is_llm_identity(r)
    ]
    closed = [
        r for r in read_jsonl(V4_RUNTIME / "closed_trades.jsonl")
        if (row_time(r, ("closed_at", "updated_at")) or datetime.min.replace(tzinfo=timezone.utc)) >= cutoff and is_llm_identity(r)
    ]
    exchange_events = [
        r for r in read_jsonl(V4_RUNTIME / "exchange_write_events.jsonl")
        if (row_time(r, ("created_at", "updated_at", "ts", "created_at_ms")) or datetime.min.replace(tzinfo=timezone.utc)) >= cutoff
    ]
    submit_failures = [
        r for r in read_jsonl(V4_RUNTIME / "order_submit_failures.jsonl")
        if (row_time(r, ("created_at", "updated_at", "ts")) or datetime.min.replace(tzinfo=timezone.utc)) >= cutoff and is_llm_identity(r)
    ]

    signals: list[dict[str, Any]] = []
    for event in signal_events:
        for signal in event.get("signals") or []:
            if isinstance(signal, dict):
                signals.append(signal)

    signal_counter = Counter(signal_key(s) for s in signals)
    intent_counter = Counter(signal_key(r) for r in order_intents)
    closed_counter = Counter(signal_key(r) for r in closed)
    closed_net = sum(safe_float(r.get("net_pnl_usdt"), safe_float(r.get("net_pnl"))) for r in closed)
    closed_commission = sum(safe_float(r.get("commission_usdt"), safe_float(r.get("fee"))) for r in closed)
    exchange_by_client = {
        exchange_event_client_id(r): r
        for r in exchange_events
        if exchange_event_client_id(r)
    }
    open_order_by_client = open_orders_by_client(V4_RUNTIME)
    open_position_by_symbol = open_positions_by_symbol(V4_RUNTIME)
    closed_by_plan_prefix = {
        str(r.get("plan_hash") or "")[:12]: r
        for r in closed
        if str(r.get("plan_hash") or "")
    }
    intent_lifecycle = [
        classify_intent(r, exchange_by_client, open_order_by_client, open_position_by_symbol, closed_by_plan_prefix)
        for r in sorted(order_intents, key=lambda x: row_time(x, ("created_at", "updated_at")) or datetime.min.replace(tzinfo=timezone.utc))
    ]
    intent_status_counts = Counter(row["status"] for row in intent_lifecycle)

    skip_reasons = Counter()
    validator_reasons = Counter()
    for event in skip_events:
        for reason in event.get("llm_no_trade_reasons") or []:
            text = str(reason)
            skip_reasons[text] += 1
            if text.startswith("validator_rejected:"):
                validator_reasons[text] += 1

    latest_evidence = read_json(LLM_RUNTIME / "llm_evidence_latest.json", {})
    selection = latest_evidence.get("candidate_selection") if isinstance(latest_evidence, dict) else {}
    report = {
        "schema_version": "llm_execution_funnel_report_v1",
        "generated_at": now.isoformat(),
        "cutoff": cutoff.isoformat(),
        "hours": args.hours,
        "sources": {
            "signal_events": str(LLM_RUNTIME / "llm_signal_events.jsonl"),
            "skip_events": str(LLM_RUNTIME / "llm_skip_events.jsonl"),
            "order_intents": str(V4_RUNTIME / "order_intents.jsonl"),
            "closed_trades": str(V4_RUNTIME / "closed_trades.jsonl"),
        },
        "funnel": {
            "snapshots": len(signal_events),
            "snapshots_with_signals": sum(1 for r in signal_events if r.get("signals")),
            "signals": len(signals),
            "order_intents": len(order_intents),
            "submit_failures": len(submit_failures),
            "open_orders": intent_status_counts.get("open_order", 0),
            "open_positions": intent_status_counts.get("position_open", 0),
            "exchange_canceled": sum(count for status, count in intent_status_counts.items() if status == "exchange_CANCELED"),
            "closed": len(closed),
            "closed_net_pnl_usdt": round(closed_net, 8),
            "closed_commission_usdt": round(closed_commission, 8),
            "fill_to_close_rate_pct": round((len(closed) / len(order_intents) * 100.0), 2) if order_intents else 0.0,
            "signal_to_intent_rate_pct": round((len(order_intents) / len(signals) * 100.0), 2) if signals else 0.0,
        },
        "intent_status_counts": intent_status_counts.most_common(),
        "recent_intent_lifecycle": list(reversed(intent_lifecycle[-50:])),
        "submit_failure_reasons": Counter(str(r.get("reason") or r.get("failure_class") or "unknown") for r in submit_failures).most_common(30),
        "latest_candidate_selection": {
            "selected_by_timeframe": selection.get("selected_by_timeframe") if isinstance(selection, dict) else None,
            "expectancy_selection": (selection.get("expectancy_selection") if isinstance(selection, dict) else None),
            "symbol_repeat_pressure": (selection.get("symbol_repeat_pressure") if isinstance(selection, dict) else None),
        },
        "by_timeframe": {
            tf: {
                "signals": sum(1 for s in signals if str(s.get("timeframe")) == tf),
                "order_intents": sum(1 for r in order_intents if str(r.get("timeframe")) == tf),
                "closed": sum(1 for r in closed if str(r.get("timeframe")) == tf),
                "closed_net_pnl_usdt": round(sum(safe_float(r.get("net_pnl_usdt"), safe_float(r.get("net_pnl"))) for r in closed if str(r.get("timeframe")) == tf), 8),
            }
            for tf in sorted({str(x.get("timeframe")) for x in signals + order_intents + closed if x.get("timeframe")})
        },
        "by_symbol_intents": Counter(r.get("symbol") for r in order_intents).most_common(20),
        "by_symbol_closed": Counter(r.get("symbol") for r in closed).most_common(20),
        "top_signal_without_close_keys": [
            {"key": key, "signals": count, "order_intents": intent_counter.get(key, 0), "closed": closed_counter.get(key, 0)}
            for key, count in signal_counter.most_common(30)
            if closed_counter.get(key, 0) == 0
        ][:20],
        "skip_reasons": skip_reasons.most_common(30),
        "validator_reasons": validator_reasons.most_common(30),
        "recent_closed": [
            {
                "symbol": r.get("symbol"),
                "timeframe": r.get("timeframe"),
                "side": r.get("side"),
                "engine": r.get("engine"),
                "entry_style": r.get("entry_style"),
                "outcome": r.get("outcome"),
                "net_pnl_usdt": safe_float(r.get("net_pnl_usdt"), safe_float(r.get("net_pnl"))),
                "closed_at": r.get("closed_at"),
                "expectancy_tier": r.get("expectancy_tier") or ((r.get("expectancy_tier_contract") or {}).get("tier") if isinstance(r.get("expectancy_tier_contract"), dict) else None),
            }
            for r in sorted(closed, key=lambda x: row_time(x, ("closed_at", "updated_at")) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)[:20]
        ],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "out": str(out), "funnel": report["funnel"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

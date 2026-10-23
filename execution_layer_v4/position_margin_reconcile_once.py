#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from binance_client import BinanceClient  # noqa: E402
from submit_entry_once import dec, read_json, read_jsonl, utc_now, atomic_write  # noqa: E402

VERSION = "execution_v4_position_margin_reconcile_v1"


def fmt(value: Decimal) -> str:
    value = value.quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)
    text = format(value.normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def append_event(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    event = dict(row)
    event.setdefault("schema_version", "execution_v4_position_margin_event_v1")
    event.setdefault("source_layer", "execution_layer_v4")
    event.setdefault("producer", "execution_layer_v4/position_margin_reconcile_once.py")
    event.setdefault("generated_at", utc_now())
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False, separators=(",", ":"), default=str) + "\n")


def latest_intents_by_symbol(runtime: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in read_jsonl(runtime / "order_intents.jsonl", 1000):
        symbol = str(row.get("symbol") or "").upper()
        if symbol:
            out[symbol] = row
    return out


def successful_adjustment_keys(runtime: Path) -> set[str]:
    keys: set[str] = set()
    for row in read_jsonl(runtime / "position_margin_events.jsonl", 5000):
        if row.get("status") == "APPLIED" and row.get("dedupe_key"):
            keys.add(str(row.get("dedupe_key")))
    return keys


def symbol_settings_ready(runtime: Path, symbol: str, margin_type: str, leverage: int) -> bool:
    state = read_json(runtime / "symbol_settings_state.json", {})
    symbols = state.get("symbols") if isinstance(state.get("symbols"), dict) else {}
    key = f"{symbol.upper()}|{margin_type.upper()}|{int(leverage)}"
    row = symbols.get(key) if isinstance(symbols.get(key), dict) else {}
    return row.get("status") == "READY"


def position_amount(row: dict[str, Any]) -> Decimal:
    pos = row.get("position") if isinstance(row.get("position"), dict) else {}
    return abs(dec(pos.get("positionAmt") or row.get("qty")))


def position_entry(row: dict[str, Any], intent: dict[str, Any]) -> Decimal:
    pos = row.get("position") if isinstance(row.get("position"), dict) else {}
    entry = dec(pos.get("entryPrice"), "0")
    if entry > 0:
        return entry
    plan = row.get("plan_snapshot") if isinstance(row.get("plan_snapshot"), dict) else {}
    return dec(intent.get("entry_price") or plan.get("entry") or intent.get("orders", {}).get("entry", {}).get("price"), "0")


def build_plan(row: dict[str, Any], intent: dict[str, Any], cfg: dict[str, Any], runtime: Path) -> dict[str, Any]:
    symbol = str(row.get("symbol") or intent.get("symbol") or "").upper()
    side = str(row.get("side") or intent.get("side") or "").lower()
    plan = row.get("plan_snapshot") if isinstance(row.get("plan_snapshot"), dict) else {}
    plan_hash = str(intent.get("plan_hash") or plan.get("plan_hash") or plan.get("execution_identity") or "")
    target_margin = dec(intent.get("effective_margin_usdt") or intent.get("margin_usdt") or intent.get("base_margin_usdt"), "0")
    target_leverage = int(intent.get("leverage") or intent.get("effective_leverage") or 0)
    margin_type = str(intent.get("margin_type") or "ISOLATED").upper()
    qty = position_amount(row)
    entry = position_entry(row, intent)
    notional = dec(intent.get("effective_notional_usdt") or intent.get("notional_usdt"), "0")
    if notional <= 0 and qty > 0 and entry > 0:
        notional = qty * entry
    assumed_actual_leverage = dec(cfg.get("assumed_actual_leverage_when_unverified"), "20")
    estimated_initial_margin = notional / assumed_actual_leverage if assumed_actual_leverage > 0 else Decimal("0")
    raw_topup = target_margin - estimated_initial_margin
    min_topup = dec(cfg.get("min_topup_usdt"), "0.5")
    max_topup = dec(cfg.get("max_topup_usdt_per_position"), "10")
    topup = max(Decimal("0"), raw_topup)
    if max_topup > 0:
        topup = min(topup, max_topup)
    dedupe_key = f"{symbol}|{side}|{plan_hash}|{target_margin}|{target_leverage}"
    ready = symbol_settings_ready(runtime, symbol, margin_type, target_leverage) if target_leverage > 0 else False
    return {
        "symbol": symbol,
        "side": side,
        "plan_hash": plan_hash,
        "dedupe_key": dedupe_key,
        "target_margin_usdt": str(target_margin),
        "target_leverage": target_leverage,
        "target_margin_type": margin_type,
        "qty": str(qty),
        "entry": str(entry),
        "notional_usdt": str(notional),
        "assumed_actual_leverage_when_unverified": str(assumed_actual_leverage),
        "estimated_initial_margin_usdt": str(estimated_initial_margin),
        "raw_topup_usdt": str(raw_topup),
        "topup_usdt": str(topup),
        "min_topup_usdt": str(min_topup),
        "max_topup_usdt_per_position": str(max_topup),
        "symbol_settings_ready": ready,
        "eligible": bool(symbol and margin_type == "ISOLATED" and target_margin > 0 and notional > 0 and topup >= min_topup and not ready),
    }


def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    cfg = settings.get("position_margin_reconcile") if isinstance(settings.get("position_margin_reconcile"), dict) else {}
    enabled = bool(cfg.get("enabled", True))
    apply_enabled = bool(cfg.get("apply_enabled", True))
    result: dict[str, Any] = {
        "schema_version": "execution_v4_position_margin_reconcile_result_v1",
        "source_layer": "execution_layer_v4",
        "producer": "execution_layer_v4/position_margin_reconcile_once.py",
        "generated_at": utc_now(),
        "updated_at": utc_now(),
        "version": VERSION,
        "enabled": enabled,
        "apply_enabled": apply_enabled,
        "status": "ok",
        "positions": [],
        "summary": {"checked": 0, "eligible": 0, "applied": 0, "skipped": 0, "failed": 0},
    }
    if not enabled:
        result["status"] = "disabled"
        atomic_write(runtime / "position_margin_reconcile_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0

    state = read_json(runtime / "positions_state.json", {})
    rows = state.get("positions") if isinstance(state.get("positions"), list) else []
    intents = latest_intents_by_symbol(runtime)
    done = successful_adjustment_keys(runtime)
    client = BinanceClient(settings)
    if apply_enabled and not client.has_credentials():
        result["status"] = "blocked"
        result["reason"] = "missing_binance_api_credentials"
        atomic_write(runtime / "position_margin_reconcile_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 2

    for row in rows:
        if not isinstance(row, dict) or not row.get("position_open"):
            continue
        symbol = str(row.get("symbol") or "").upper()
        intent = intents.get(symbol, {})
        plan = build_plan(row, intent, cfg, runtime)
        result["summary"]["checked"] += 1
        status = "SKIPPED"
        reason = None
        response = None
        if plan["dedupe_key"] in done:
            reason = "already_applied_for_position_key"
        elif plan.get("symbol_settings_ready"):
            reason = "exact_leverage_ready_no_margin_topup_needed"
        elif not plan.get("eligible"):
            reason = "not_eligible"
        else:
            result["summary"]["eligible"] += 1
            if apply_enabled:
                response = client.adjust_position_margin(plan["symbol"], fmt(dec(plan["topup_usdt"])), add=True)
                if response.get("ok"):
                    status = "APPLIED"
                    result["summary"]["applied"] += 1
                    done.add(plan["dedupe_key"])
                else:
                    status = "FAILED"
                    result["summary"]["failed"] += 1
                    reason = "position_margin_endpoint_failed"
            else:
                status = "PLANNED"
                reason = "apply_disabled"
        if status == "SKIPPED":
            result["summary"]["skipped"] += 1
        event = {"updated_at": utc_now(), "status": status, "reason": reason, "plan": plan, "response": response}
        result["positions"].append(event)
        append_event(runtime / "position_margin_events.jsonl", event)

    atomic_write(runtime / "position_margin_reconcile_result.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

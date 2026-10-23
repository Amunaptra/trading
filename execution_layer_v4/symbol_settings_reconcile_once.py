#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from binance_client import BinanceClient  # noqa: E402
from submit_entry_once import (  # noqa: E402
    atomic_write,
    build_intent,
    dec,
    load_candidates,
    read_json,
    read_jsonl,
    utc_now,
)

VERSION = "execution_v4_symbol_settings_reconcile_v1"
READY_TTL_SECONDS = 900
DEFAULT_MAX_RUNTIME_SECONDS = 28


def row_key(symbol: str, margin_type: str, leverage: int) -> str:
    return f"{symbol.upper()}|{margin_type.upper()}|{int(leverage)}"


def append_event(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    event = dict(row)
    event.setdefault("schema_version", "execution_v4_symbol_settings_event_v1")
    event.setdefault("source_layer", "execution_layer_v4")
    event.setdefault("producer", "execution_layer_v4/symbol_settings_reconcile_once.py")
    event.setdefault("generated_at", utc_now())
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False, separators=(",", ":"), default=str) + "\n")


def load_existing_state(path: Path) -> dict[str, Any]:
    payload = read_json(path, {})
    if not isinstance(payload, dict):
        return {"symbols": {}}
    symbols = payload.get("symbols") if isinstance(payload.get("symbols"), dict) else {}
    payload["symbols"] = symbols
    return payload


def parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def fresh_ready(row: dict[str, Any], ttl_seconds: int) -> bool:
    if row.get("status") != "READY":
        return False
    last = parse_ts(row.get("last_success_at"))
    if not last:
        return False
    return (datetime.now(timezone.utc) - last).total_seconds() <= ttl_seconds


def target_rows(settings: dict[str, Any], runtime: Path) -> list[dict[str, Any]]:
    targets: dict[str, dict[str, Any]] = {}

    for candidate in load_candidates(settings):
        try:
            intent = build_intent(settings, candidate)
        except Exception as exc:
            continue
        symbol = str(intent.get("symbol") or "").upper()
        margin_type = str(intent.get("margin_type") or "").upper()
        leverage = int(intent.get("leverage") or intent.get("effective_leverage") or 0)
        if symbol and margin_type and leverage > 0:
            targets[row_key(symbol, margin_type, leverage)] = {
                "symbol": symbol,
                "target_margin_type": margin_type,
                "target_leverage": leverage,
                "source": "execution_candidates",
                "engine": intent.get("engine"),
                "timeframe": intent.get("timeframe"),
                "side": intent.get("side"),
                "base_leverage": intent.get("base_leverage"),
                "risk_multiplier": intent.get("risk_multiplier"),
                "effective_notional_usdt": intent.get("effective_notional_usdt"),
            }

    # Keep recently used targets warm. This helps repeat symbols and avoids redoing Binance settings in the entry path.
    for intent in read_jsonl(runtime / "order_intents.jsonl", 250):
        symbol = str(intent.get("symbol") or "").upper()
        margin_type = str(intent.get("margin_type") or "").upper()
        leverage = int(intent.get("leverage") or intent.get("effective_leverage") or 0)
        if symbol and margin_type and leverage > 0:
            key = row_key(symbol, margin_type, leverage)
            targets.setdefault(key, {
                "symbol": symbol,
                "target_margin_type": margin_type,
                "target_leverage": leverage,
                "source": "recent_order_intents",
                "engine": intent.get("engine"),
                "timeframe": intent.get("timeframe"),
                "side": intent.get("side"),
                "base_leverage": intent.get("base_leverage"),
                "risk_multiplier": intent.get("risk_multiplier"),
                "effective_notional_usdt": intent.get("effective_notional_usdt"),
            })

    return sorted(targets.values(), key=lambda r: (r.get("source") != "execution_candidates", r.get("symbol") or ""))


def response_error_code(res: dict[str, Any]) -> Any:
    err = res.get("error") if isinstance(res, dict) else None
    return err.get("code") if isinstance(err, dict) else None


def set_leverage_with_fallback(client: BinanceClient, symbol: str, target_leverage: int) -> tuple[dict[str, Any], int]:
    if int(target_leverage) not in {10, 20}:
        return {
            "ok": False,
            "error": "target_leverage_outside_architecture_policy_10_20",
            "requested_leverage": target_leverage,
            "effective_leverage": target_leverage,
            "fallback_attempts": [],
            "fallback_used": False,
        }, target_leverage
    attempts: list[dict[str, Any]] = []
    candidates = [target_leverage]
    seen: set[int] = set()
    for leverage in candidates:
        leverage = int(leverage)
        if leverage <= 0 or leverage in seen:
            continue
        seen.add(leverage)
        res = client.set_leverage(symbol, leverage)
        attempts.append({"leverage": leverage, "response": res})
        if res.get("ok"):
            out = dict(res)
            out["requested_leverage"] = target_leverage
            out["effective_leverage"] = leverage
            out["fallback_attempts"] = attempts
            out["fallback_used"] = leverage != target_leverage
            return out, leverage
        if response_error_code(res) != -4028:
            break
    last = attempts[-1]["response"] if attempts else {"ok": False, "error": "no_leverage_attempt"}
    out = dict(last)
    out["requested_leverage"] = target_leverage
    out["effective_leverage"] = target_leverage
    out["fallback_attempts"] = attempts
    out["fallback_used"] = False
    return out, target_leverage


def iso_after(seconds: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=int(seconds))).isoformat()


def retry_backoff_seconds(retry_count: int, margin_res: dict[str, Any], leverage_res: dict[str, Any]) -> int:
    margin_code = response_error_code(margin_res)
    leverage_code = response_error_code(leverage_res)

    if margin_code == -1121:
        return 24 * 60 * 60

    if leverage_code == -1007:
        if retry_count <= 3:
            return 60
        if retry_count <= 10:
            return 300
        return 900

    if retry_count <= 3:
        return 60
    if retry_count <= 10:
        return 300
    return 900


def retry_due(existing: dict[str, Any]) -> tuple[bool, str | None]:
    next_retry_at = existing.get("next_retry_at")
    if not next_retry_at:
        return True, None
    dt = parse_ts(next_retry_at)
    if not dt:
        return True, "invalid_next_retry_at"
    if datetime.now(timezone.utc) >= dt:
        return True, None
    return False, next_retry_at


def seed_legacy_backoff(symbols_state: dict[str, Any]) -> int:
    seeded = 0
    for key, row in list(symbols_state.items()):
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "")
        if status not in {"UNKNOWN", "FAILED"}:
            continue
        if row.get("next_retry_at"):
            continue
        retry_count = int(row.get("retry_count") or 0)
        if retry_count <= 0:
            continue
        last_error = row.get("last_error") if isinstance(row.get("last_error"), dict) else {}
        margin_res = last_error.get("margin_response") if isinstance(last_error.get("margin_response"), dict) else {}
        leverage_res = last_error.get("leverage_response") if isinstance(last_error.get("leverage_response"), dict) else {}
        backoff_seconds = retry_backoff_seconds(retry_count, margin_res, leverage_res)
        row["backoff_seconds"] = backoff_seconds
        row["next_retry_at"] = iso_after(backoff_seconds)
        row["legacy_backoff_seeded_at"] = utc_now()
        row["updated_at"] = utc_now()
        symbols_state[key] = row
        seeded += 1
    return seeded


def main() -> int:
    started_monotonic = time.monotonic()
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    state_path = runtime / "symbol_settings_state.json"
    event_path = runtime / "symbol_settings_events.jsonl"
    cfg = settings.get("symbol_settings_reconcile") if isinstance(settings.get("symbol_settings_reconcile"), dict) else {}
    max_targets = int(cfg.get("max_targets_per_run", 20))
    ttl_seconds = int(cfg.get("ready_ttl_seconds", READY_TTL_SECONDS))
    max_runtime_seconds = float(cfg.get("max_runtime_seconds", DEFAULT_MAX_RUNTIME_SECONDS))

    result: dict[str, Any] = {
        "schema_version": "execution_v4_symbol_settings_reconcile_result_v1",
        "source_layer": "execution_layer_v4",
        "producer": "execution_layer_v4/symbol_settings_reconcile_once.py",
        "generated_at": utc_now(),
        "updated_at": utc_now(),
        "version": VERSION,
        "mode": settings.get("mode"),
        "environment": settings.get("environment"),
        "enabled": bool(cfg.get("enabled", True)),
        "targets": [],
        "summary": {},
    }

    if not result["enabled"]:
        result["status"] = "disabled"
        atomic_write(runtime / "symbol_settings_reconcile_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0

    client = BinanceClient(settings)
    if not client.has_credentials():
        result["status"] = "blocked"
        result["reason"] = "missing_binance_api_credentials"
        atomic_write(runtime / "symbol_settings_reconcile_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 2

    state = load_existing_state(state_path)
    symbols_state: dict[str, Any] = state.get("symbols", {})
    legacy_backoff_seeded = seed_legacy_backoff(symbols_state)
    rows = target_rows(settings, runtime)[:max_targets]
    counts = {
        "ready_reused": 0,
        "ready_updated": 0,
        "unknown": 0,
        "failed": 0,
        "targets": len(rows),
        "legacy_backoff_seeded": legacy_backoff_seeded,
        "runtime_budget_skipped": 0,
    }

    for target in rows:
        elapsed = time.monotonic() - started_monotonic
        if max_runtime_seconds > 0 and elapsed >= max_runtime_seconds:
            counts["runtime_budget_skipped"] += 1
            result["targets"].append({
                "schema_version": "execution_v4_symbol_settings_state_v1",
                "updated_at": utc_now(),
                "symbol": str(target.get("symbol") or "").upper(),
                "target_margin_type": str(target.get("target_margin_type") or "").upper(),
                "target_leverage": target.get("target_leverage"),
                "source": target.get("source"),
                "engine": target.get("engine"),
                "timeframe": target.get("timeframe"),
                "side": target.get("side"),
                "status": "SKIPPED",
                "skip_reason": "runtime_budget_exhausted",
                "elapsed_seconds": round(elapsed, 3),
                "max_runtime_seconds": max_runtime_seconds,
            })
            continue
        symbol = str(target["symbol"]).upper()
        margin_type = str(target["target_margin_type"]).upper()
        leverage = int(target["target_leverage"])
        key = row_key(symbol, margin_type, leverage)
        existing = symbols_state.get(key) if isinstance(symbols_state.get(key), dict) else {}
        if fresh_ready(existing, ttl_seconds):
            row = dict(existing)
            row.update({"status": "READY", "reused": True, "source": target.get("source")})
            counts["ready_reused"] += 1
            result["targets"].append(row)
            continue

        due, next_retry_at = retry_due(existing)
        if not due:
            row = dict(existing)
            row.update({
                "reused": True,
                "source": target.get("source"),
                "skip_reason": "retry_backoff_active",
                "next_retry_at": next_retry_at,
                "updated_at": utc_now(),
            })
            counts["backoff_skipped"] = counts.get("backoff_skipped", 0) + 1
            result["targets"].append(row)
            continue

        margin_res = client.set_margin_type(symbol, margin_type)
        margin_ok = bool(margin_res.get("ok"))
        leverage_res, effective_leverage = (
            set_leverage_with_fallback(client, symbol, leverage)
            if margin_ok
            else ({"ok": False, "skipped": True, "reason": "margin_not_ready"}, leverage)
        )
        leverage_ok = bool(leverage_res.get("ok"))

        status = "READY" if margin_ok and leverage_ok else "UNKNOWN"
        if response_error_code(margin_res) == -1121:
            status = "FAILED"
        elif not margin_ok or not leverage_ok:
            status = "UNKNOWN"

        retry_count = int(existing.get("retry_count") or 0)
        next_retry_count = 0 if status == "READY" else retry_count + 1
        backoff_seconds = None if status == "READY" else retry_backoff_seconds(next_retry_count, margin_res, leverage_res)
        row = {
            "schema_version": "execution_v4_symbol_settings_state_v1",
            "updated_at": utc_now(),
            "symbol": symbol,
            "target_margin_type": margin_type,
            "target_leverage": effective_leverage,
            "requested_target_leverage": leverage,
            "leverage_downshift": effective_leverage != leverage,
            "status": status,
            "source": target.get("source"),
            "engine": target.get("engine"),
            "timeframe": target.get("timeframe"),
            "side": target.get("side"),
            "base_leverage": target.get("base_leverage"),
            "risk_multiplier": target.get("risk_multiplier"),
            "effective_notional_usdt": target.get("effective_notional_usdt"),
            "verified_margin_type": margin_type if margin_ok else None,
            "verified_leverage": leverage if leverage_ok else None,
            "last_success_at": utc_now() if status == "READY" else existing.get("last_success_at"),
            "last_error": None if status == "READY" else {"margin_response": margin_res, "leverage_response": leverage_res},
            "retry_count": next_retry_count,
            "next_retry_at": None if status == "READY" else iso_after(backoff_seconds),
            "backoff_seconds": backoff_seconds,
            "margin_response": margin_res,
            "leverage_response": leverage_res,
        }
        symbols_state[key] = row
        result["targets"].append(row)
        append_event(event_path, row)
        counts["ready_updated" if status == "READY" else status.lower()] = counts.get("ready_updated" if status == "READY" else status.lower(), 0) + 1

    state.update({
        "schema_version": "execution_v4_symbol_settings_state_file_v1",
        "source_layer": "execution_layer_v4",
        "producer": "execution_layer_v4/symbol_settings_reconcile_once.py",
        "generated_at": state.get("generated_at") or utc_now(),
        "updated_at": utc_now(),
        "ready_ttl_seconds": ttl_seconds,
        "symbols": symbols_state,
    })
    result["status"] = "ok"
    result["runtime_seconds"] = round(time.monotonic() - started_monotonic, 3)
    result["partial"] = counts.get("runtime_budget_skipped", 0) > 0
    result["summary"] = counts
    atomic_write(state_path, state)
    atomic_write(runtime / "symbol_settings_reconcile_result.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
from __future__ import annotations

import argparse
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor
import copy
import glob
import hashlib
import json
import re
import sqlite3
import sys
import signal
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from binance_client import BinanceClient  # noqa: E402
from protection_client_ids import protection_client_id  # noqa: E402

MAIN_CORE_ENGINES = {
    "intraday_long_15m",
    "intraday_short_15m",
    "swing_long_4h",
    "swing_short_4h",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def lifecycle_allows_exchange_writes(runtime: Path) -> tuple[bool, list[str], dict[str, Any]]:
    lifecycle = read_json(runtime / "lifecycle_reconcile.json", {})
    reasons: list[str] = []
    if not isinstance(lifecycle, dict):
        return False, ["missing_lifecycle_reconcile"], {}
    if lifecycle.get("state_write_skipped"):
        reasons.append(str(lifecycle.get("state_write_skip_reason") or "lifecycle_state_write_skipped"))
    status = lifecycle.get("exchange_status") if isinstance(lifecycle.get("exchange_status"), dict) else {}
    position_status = status.get("position_risk") if isinstance(status.get("position_risk"), dict) else {}
    account_fallback = status.get("account_positions_fallback") if isinstance(status.get("account_positions_fallback"), dict) else {}
    open_orders = status.get("open_orders") if isinstance(status.get("open_orders"), dict) else {}
    open_algo = status.get("open_algo_orders") if isinstance(status.get("open_algo_orders"), dict) else {}
    position_read_ok = bool(position_status.get("ok") or (position_status.get("fallback_ok") and account_fallback.get("ok")))
    if not position_read_ok:
        reasons.append("position_read_incomplete")
    if not open_orders.get("ok"):
        reasons.append("open_orders_read_incomplete")
    if not open_algo.get("ok"):
        reasons.append("open_algo_orders_read_incomplete")
    return not reasons, reasons, lifecycle


def append_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")



def market_close_guard_path() -> Path:
    return ROOT / "runtime" / "market_close_guard.json"


def rejected_algo_recovery_state_path() -> Path:
    return ROOT / "runtime" / "rejected_algo_recovery_state.json"


def market_close_recently_submitted(guard: dict[str, Any], symbol: str, side: str, cooldown_seconds: int) -> dict[str, Any] | None:
    row = guard.get(symbol) if isinstance(guard, dict) else None
    if not isinstance(row, dict):
        return None
    if row.get("side") != side:
        return None
    if not bool(row.get("submit_ok")):
        return None
    try:
        submitted_epoch = float(row.get("submitted_epoch") or 0)
    except Exception:
        submitted_epoch = 0
    age = time.time() - submitted_epoch
    if submitted_epoch > 0 and age < cooldown_seconds:
        out = dict(row)
        out["age_seconds"] = round(age, 3)
        out["cooldown_seconds"] = cooldown_seconds
        return out
    return None


def remember_market_close(guard: dict[str, Any], symbol: str, side: str, reason: str, request: dict[str, Any], submit: dict[str, Any]) -> None:
    guard[symbol] = {
        "symbol": symbol,
        "side": side,
        "reason": reason,
        "submitted_at": utc_now(),
        "submitted_epoch": time.time(),
        "client_order_id": request.get("newClientOrderId"),
        "quantity": request.get("quantity"),
        "submit_ok": bool(submit.get("ok")) if isinstance(submit, dict) else False,
        "order_id": (submit.get("data") or {}).get("orderId") if isinstance(submit.get("data"), dict) else None,
    }
    atomic_write(market_close_guard_path(), guard)

def dec(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None or value == "":
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def side_from_amt(position_amt: Decimal) -> str:
    if position_amt > 0:
        return "long"
    if position_amt < 0:
        return "short"
    return ""


def pnl_abs(side: str, entry: Decimal, price: Decimal) -> Decimal:
    if side == "long":
        return price - entry
    if side == "short":
        return entry - price
    return Decimal("0")


def risk_abs(side: str, entry: Decimal, initial_stop: Decimal) -> Decimal:
    if side == "long":
        return entry - initial_stop
    if side == "short":
        return initial_stop - entry
    return Decimal("0")


def stop_improves(side: str, candidate: Decimal, current_stop: Decimal, price: Decimal, min_improve: Decimal) -> bool:
    if side == "long":
        return candidate > current_stop + min_improve and candidate < price
    if side == "short":
        return candidate < current_stop - min_improve and candidate > price
    return False


def target_stop_already_breached(side: str, candidate: Decimal, price: Decimal) -> bool:
    if side == "long":
        return price <= candidate
    if side == "short":
        return price >= candidate
    return False


def round_price(value: Decimal, tick: Decimal, direction: str) -> Decimal:
    if tick <= 0:
        return value
    rounding = ROUND_UP if direction == "up" else ROUND_DOWN
    return (value / tick).to_integral_value(rounding=rounding) * tick


def fmt(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def text_items(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item is not None]
    if isinstance(value, tuple):
        return [str(item) for item in value if item is not None]
    if value is None:
        return []
    return [str(value)]


def is_llm_plan(plan: dict[str, Any], row: dict[str, Any] | None = None) -> bool:
    row = row or {}
    fields = [
        plan.get("source"),
        plan.get("source_layer"),
        plan.get("producer"),
        plan.get("strategy_source"),
        plan.get("v4_mirror_source"),
        plan.get("v4_quality_authority"),
        plan.get("execution_identity"),
        plan.get("v4_execution_identity"),
        row.get("execution_identity"),
        row.get("source_label"),
    ]
    blob = " ".join(str(item or "").lower() for item in fields)
    return "llm" in blob or "research_lab" in blob or "llm_signal_trader" in blob


def parse_machine_invalidation_level(items: list[str], side: str) -> tuple[Decimal, str] | None:
    for item in items:
        text = item.lower()
        if side == "long":
            match = re.search(r"\bclose_below_([0-9]+(?:\.[0-9]+)?)\b", text)
            if match:
                return dec(match.group(1)), item
        elif side == "short":
            match = re.search(r"\bclose_above_([0-9]+(?:\.[0-9]+)?)\b", text)
            if match:
                return dec(match.group(1)), item
    return None


def llm_invalidation_guard_candidate(
    settings: dict[str, Any],
    plan: dict[str, Any],
    row: dict[str, Any],
    side: str,
    mark: Decimal,
) -> dict[str, Any]:
    cfg = ((settings.get("profit_lock_mirror") or {}).get("llm_invalidation_guard") or {})
    # Config anahtari kaybolursa invalidation guard sessizce dirilmesin.
    if not bool(cfg.get("enabled", False)):
        return {"active": False, "reason": "disabled"}
    if not is_llm_plan(plan, row):
        return {"active": False, "reason": "not_llm_plan"}

    lifecycle = row.get("lifecycle") if isinstance(row.get("lifecycle"), dict) else {}
    if bool(lifecycle.get("tp1_hit")):
        return {"active": False, "reason": "tp1_already_hit"}

    timeframe = str(plan.get("timeframe") or plan.get("tf") or row.get("timeframe") or "").lower()
    current_r = dec(lifecycle.get("current_r"), "0")
    invalidation_items = text_items(plan.get("invalidation") or row.get("invalidation"))
    reason_items = text_items(plan.get("reason") or row.get("reason"))
    telemetry = plan.get("llm_telemetry") if isinstance(plan.get("llm_telemetry"), dict) else {}
    invalidation_items += text_items(telemetry.get("invalidation"))
    reason_items += text_items(telemetry.get("reason"))

    machine_level = parse_machine_invalidation_level(invalidation_items, side)
    if machine_level:
        level, source = machine_level
        breached = (mark <= level) if side == "long" else (mark >= level)
        return {
            "active": bool(breached),
            "reason": "machine_readable_invalidation_breached" if breached else "machine_readable_invalidation_not_breached",
            "source": source,
            "level": str(level),
            "mark": str(mark),
            "current_r": float(current_r),
            "timeframe": timeframe,
        }

    tokens = " ".join(invalidation_items + reason_items).lower()
    structural_tokens = [
        "watch_trigger_failed_retest",
        "break_watch_trigger_structure",
        "watch_reversal_break_failed",
        "lost_live_impulse_or_reversal_confirmation",
    ]
    matched = [token for token in structural_tokens if token in tokens]
    if matched:
        thresholds = cfg.get("structural_fail_close_r_by_timeframe") if isinstance(cfg.get("structural_fail_close_r_by_timeframe"), dict) else {}
        threshold = dec(thresholds.get(timeframe) or thresholds.get("default"), "-0.85")
        active = current_r <= threshold
        return {
            "active": bool(active),
            "reason": "structural_invalidation_loss_guard" if active else "structural_invalidation_observe_until_loss_threshold",
            "matched_tokens": matched,
            "threshold_r": float(threshold),
            "current_r": float(current_r),
            "timeframe": timeframe,
        }

    return {"active": False, "reason": "no_machine_or_structural_invalidation", "current_r": float(current_r), "timeframe": timeframe}


def response_rows(response: dict[str, Any]) -> list[dict[str, Any]]:
    data = response.get("data") if isinstance(response, dict) else None
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        rows = data.get("orders") or data.get("rows")
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
        return [data]
    if isinstance(response, list):
        return [row for row in response if isinstance(row, dict)]
    return []


def event_ms(row: dict[str, Any]) -> int:
    for key in ("triggerTime", "updateTime", "createTime"):
        try:
            value = int(row.get(key) or 0)
        except Exception:
            value = 0
        if value > 0:
            return value
    return 0


def rejected_algo_key(symbol: str, row: dict[str, Any]) -> str:
    cid = str(row.get("clientAlgoId") or row.get("clientOrderId") or "")
    aid = str(row.get("algoId") or row.get("orderId") or "")
    return "|".join([symbol, cid, aid, str(event_ms(row))])


def managed_algo_kind(symbol: str, row: dict[str, Any], plan_hash: str, close_side: str) -> str:
    cid = str(row.get("clientAlgoId") or row.get("clientOrderId") or "")
    order_type = str(row.get("orderType") or row.get("type") or row.get("origType") or "").upper()
    side = str(row.get("side") or "").upper()
    reduce_only = bool(row.get("reduceOnly")) or str(row.get("reduceOnly") or "").lower() == "true"
    plan_suffix = plan_hash[:12]
    if side and side != close_side:
        return ""
    if not reduce_only:
        return ""
    if (cid == protection_client_id("v4tp1", symbol, plan_suffix)
            or cid.startswith(f"v4tp1_{symbol}_") and (not plan_suffix or cid.endswith(plan_suffix))):
        return "tp1"
    if (cid == protection_client_id("v4tp2", symbol, plan_suffix)
            or cid.startswith(f"v4tp2_{symbol}_") and (not plan_suffix or cid.endswith(plan_suffix))):
        return "tp2"
    if (cid == protection_client_id("v4stop", symbol, plan_suffix)
            or cid.startswith(f"v4stop_{symbol}_") and (not plan_suffix or cid.endswith(plan_suffix))):
        return "stop"
    if cid.startswith("v4pl_") and "STOP" in order_type:
        return "profit_lock"
    if cid.startswith("v4ls_") and "STOP" in order_type:
        return "loss_stop_lock"
    return ""


def recover_rejected_managed_algos(
    client: BinanceClient,
    symbol: str,
    side: str,
    mark: Decimal,
    quantity: Decimal,
    tick: Decimal,
    plan_hash: str,
    live_position: dict[str, Any],
    recovery_state: dict[str, Any],
    max_age_seconds: int,
) -> list[dict[str, Any]]:
    if not symbol or side not in {"long", "short"} or quantity <= 0:
        return []
    close_side = "SELL" if side == "long" else "BUY"
    live_row = live_position.get("row") if isinstance(live_position.get("row"), dict) else {}
    live_update_ms = event_ms(live_row)
    now_ms = int(time.time() * 1000)
    response = client.all_algo_orders(symbol, 100)
    rows = response_rows(response)
    updates: list[dict[str, Any]] = []
    handled = recovery_state.get("handled") if isinstance(recovery_state.get("handled"), dict) else {}
    recovery_state["handled"] = handled

    for item in rows:
        status = str(item.get("algoStatus") or item.get("status") or "").upper()
        if status != "REJECTED":
            continue
        reject_reason = str(item.get("rejectReason") or item.get("reject_reason") or item.get("error") or "")
        reject_text = reject_reason.lower()
        if not any(fragment in reject_text for fragment in ("percent_price", "counterparty", "best price")):
            continue
        kind = managed_algo_kind(symbol, item, plan_hash, close_side)
        if not kind:
            continue
        key = rejected_algo_key(symbol, item)
        if key in handled:
            continue
        item_ms = event_ms(item)
        if item_ms and max_age_seconds > 0 and now_ms - item_ms > max_age_seconds * 1000:
            updates.append({
                "event_type": "profit_lock.rejected_algo_recovery_skipped",
                "created_at": utc_now(),
                "symbol": symbol,
                "side": side,
                "kind": kind,
                "reason": "rejected_algo_event_too_old",
                "rejected_algo": item,
                "max_age_seconds": max_age_seconds,
                "ok": True,
                "applied": False,
            })
            handled[key] = {"handled_at": utc_now(), "action": "skipped_old"}
            continue
        if item_ms and live_update_ms and item_ms + 300000 < live_update_ms:
            updates.append({
                "event_type": "profit_lock.rejected_algo_recovery_skipped",
                "created_at": utc_now(),
                "symbol": symbol,
                "side": side,
                "kind": kind,
                "reason": "rejected_algo_before_current_position_update",
                "rejected_algo": item,
                "live_position_updateTime": live_update_ms,
                "ok": True,
                "applied": False,
            })
            handled[key] = {"handled_at": utc_now(), "action": "skipped_stale_position"}
            continue

        algo_qty = abs(dec(item.get("quantity") or item.get("origQty") or item.get("actualQty"), "0"))
        if kind in {"tp1", "tp2"} and algo_qty > 0:
            close_qty = min(quantity, algo_qty)
        else:
            close_qty = quantity
        if close_qty <= 0:
            continue

        close_request = {
            "symbol": symbol,
            "side": close_side,
            "type": "MARKET",
            "quantity": fmt(close_qty),
            "reduceOnly": "true",
            "newClientOrderId": protection_client_id("v4rej", symbol, hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]),
        }
        close_submit = client.submit_order(close_request)
        live_after = live_position_context(client, symbol, side)
        fallback = None
        if not close_submit.get("ok") and live_after.get("ok"):
            fallback = aggressive_reduce_only_limit_close(
                client=client,
                symbol=symbol,
                side=side,
                mark=mark,
                quantity=close_qty,
                tick=tick,
                client_id=protection_client_id("v4rejlim", symbol, hashlib.sha256(key.encode('utf-8')).hexdigest()[:10]),
                reason="rejected_managed_algo_market_failed_limit_close",
            )
            live_after = live_position_context(client, symbol, side)
        closed_or_reduced = bool(close_submit.get("ok") or (isinstance(fallback, dict) and fallback.get("ok")))
        handled[key] = {
            "handled_at": utc_now(),
            "action": "reduce_only_close_submitted",
            "kind": kind,
            "close_qty": fmt(close_qty),
            "ok": closed_or_reduced,
        }
        updates.append({
            "event_type": "profit_lock.rejected_algo_recovery_close",
            "created_at": utc_now(),
            "symbol": symbol,
            "side": side,
            "kind": kind,
            "reason": "managed_algo_trigger_rejected_by_exchange",
            "reject_reason": reject_reason,
            "rejected_algo": item,
            "live_position_before_submit": live_position,
            "request": close_request,
            "submit": close_submit,
            "fallback_limit_close": fallback,
            "live_position_after_submit": live_after,
            "ok": closed_or_reduced,
            "applied": closed_or_reduced,
        })
    return updates


_MARKET_CACHE_MEMO: dict[str, Any] | None = None
_QUOTE_CACHE_MEMO: dict[str, Any] | None = None


def trading_root() -> Path:
    return ROOT.parent


def market_cache_snapshot() -> dict[str, Any]:
    global _MARKET_CACHE_MEMO
    if _MARKET_CACHE_MEMO is None:
        _MARKET_CACHE_MEMO = read_json(trading_root() / "ws_collector" / "runtime" / "market_cache_snapshot.json", {})
    return _MARKET_CACHE_MEMO if isinstance(_MARKET_CACHE_MEMO, dict) else {}


def quote_cache_snapshot() -> dict[str, Any]:
    global _QUOTE_CACHE_MEMO
    if _QUOTE_CACHE_MEMO is None:
        _QUOTE_CACHE_MEMO = read_json(trading_root() / "ws_collector" / "runtime" / "quote_cache_snapshot.json", {})
    return _QUOTE_CACHE_MEMO if isinstance(_QUOTE_CACHE_MEMO, dict) else {}


def close_price_for_side(side: str, quote: dict[str, Any]) -> Decimal:
    if not isinstance(quote, dict):
        return Decimal("0")
    if side == "long":
        return dec(quote.get("best_bid"), "0")
    if side == "short":
        return dec(quote.get("best_ask"), "0")
    bid = dec(quote.get("best_bid"), "0")
    ask = dec(quote.get("best_ask"), "0")
    return (bid + ask) / Decimal("2") if bid > 0 and ask > 0 else Decimal("0")


def tp2_capture_evidence(
    settings: dict[str, Any],
    symbol: str,
    timeframe: str,
    side: str,
    tp2: Decimal,
    tp1: Decimal,
    mark: Decimal,
) -> dict[str, Any]:
    cfg = ((settings.get("profit_lock_mirror") or {}).get("tp2_capture") or {})
    if not bool(cfg.get("collector_evidence_enabled", True)):
        return {"active": False, "reason": "collector_evidence_disabled"}
    if not symbol or side not in {"long", "short"} or tp2 <= 0:
        return {"active": False, "reason": "invalid_tp2_context"}

    timeframe = (timeframe or "").lower()
    max_bars = int(cfg.get("collector_recent_bars", 3) or 3)
    max_age_by_tf = cfg.get("collector_max_bar_age_seconds_by_timeframe")
    max_age_by_tf = max_age_by_tf if isinstance(max_age_by_tf, dict) else {}
    default_age = int(cfg.get("collector_max_bar_age_seconds", 900) or 900)
    max_age = int(max_age_by_tf.get(timeframe, default_age) or default_age)
    max_retrace_pct = dec(cfg.get("max_retrace_pct_after_touch"), "0.006")

    quote_payload = quote_cache_snapshot()
    quote = (quote_payload.get("quotes") or {}).get(symbol) if isinstance(quote_payload.get("quotes"), dict) else None
    closeable_price = close_price_for_side(side, quote or {})
    if closeable_price <= 0:
        closeable_price = mark

    market_payload = market_cache_snapshot()
    symbols = market_payload.get("symbols") if isinstance(market_payload.get("symbols"), dict) else {}
    bars = ((symbols.get(symbol) or {}).get(timeframe) or []) if isinstance(symbols.get(symbol), dict) else []
    now_ms = int(time.time() * 1000)
    recent = []
    for bar in bars[-max_bars:]:
        if not isinstance(bar, dict):
            continue
        open_time = int(dec(bar.get("open_time"), "0"))
        age_seconds = max(0, (now_ms - open_time) / 1000) if open_time > 0 else None
        if age_seconds is not None and age_seconds > max_age:
            continue
        high = dec(bar.get("high"), "0")
        low = dec(bar.get("low"), "0")
        close = dec(bar.get("close"), "0")
        touched = high >= tp2 if side == "long" else low <= tp2
        recent.append({
            "open_time": open_time,
            "age_seconds": round(age_seconds, 3) if age_seconds is not None else None,
            "high": str(high),
            "low": str(low),
            "close": str(close),
            "touched_tp2": bool(touched),
        })

    touched = any(row.get("touched_tp2") for row in recent)
    if not touched:
        return {
            "active": False,
            "reason": "tp2_not_seen_by_mark_or_recent_collector",
            "closeable_price": str(closeable_price),
            "mark": str(mark),
            "tp2": str(tp2),
            "recent_bars": recent,
        }

    if side == "long":
        retrace_floor = tp2 * (Decimal("1") - max_retrace_pct)
        threshold = max(tp1 if tp1 > 0 else Decimal("0"), retrace_floor)
        closeable_ok = closeable_price >= threshold
    else:
        retrace_ceiling = tp2 * (Decimal("1") + max_retrace_pct)
        threshold = min(tp1 if tp1 > 0 else Decimal("999999999"), retrace_ceiling)
        closeable_ok = closeable_price <= threshold

    return {
        "active": bool(closeable_ok),
        "reason": "tp2_seen_by_recent_collector_and_quote_closeable" if closeable_ok else "tp2_seen_but_quote_retraced_too_far",
        "source": "collector_recent_bar_plus_quote",
        "closeable_price": str(closeable_price),
        "mark": str(mark),
        "tp1": str(tp1),
        "tp2": str(tp2),
        "closeable_threshold": str(threshold),
        "max_retrace_pct_after_touch": str(max_retrace_pct),
        "recent_bars": recent,
    }


def order_trigger(row: dict[str, Any]) -> Decimal:
    return dec(row.get("triggerPrice") or row.get("stopPrice") or row.get("price"), "0")


def is_stop_like_order(row: dict[str, Any]) -> bool:
    otype = str(row.get("type") or row.get("origType") or row.get("algoType") or "").upper()
    return "STOP" in otype


def stop_matches_target(side: str, observed: Decimal, target: Decimal, tick: Decimal) -> bool:
    if observed <= 0 or target <= 0:
        return False
    tolerance = max(tick * Decimal("2"), target * Decimal("0.00002"))
    return abs(observed - target) <= tolerance


def verify_stop_update(
    client: BinanceClient,
    symbol: str,
    side: str,
    new_stop: Decimal,
    tick: Decimal,
    client_id: str,
    attempts: int = 3,
    delay_seconds: float = 0.35,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    for attempt in range(1, attempts + 1):
        if attempt > 1:
            time.sleep(delay_seconds)
        response = client.open_algo_orders(symbol)
        rows = response_rows(response)
        matched_by_client = None
        matched_by_price = None
        for item in rows:
            cid = str(item.get("clientAlgoId") or item.get("clientOrderId") or "")
            trigger = order_trigger(item)
            if cid and cid == client_id:
                matched_by_client = item
                break
            if is_stop_like_order(item) and stop_matches_target(side, trigger, new_stop, tick):
                matched_by_price = item
        checks.append({"attempt": attempt, "response_ok": bool(response.get("ok")), "open_algo_count": len(rows)})
        if matched_by_client:
            return {"ok": True, "matched_by": "clientAlgoId", "order": matched_by_client, "checks": checks}
        if matched_by_price:
            return {"ok": True, "matched_by": "triggerPrice", "order": matched_by_price, "checks": checks}
    return {"ok": False, "reason": "new_stop_not_seen_in_open_algo_orders", "checks": checks}


def is_retryable_binance_busy(response: dict[str, Any] | None) -> bool:
    if not isinstance(response, dict):
        return False
    error = response.get("error") if isinstance(response.get("error"), dict) else {}
    code = error.get("code")
    msg = str(error.get("msg") or error.get("message") or response.get("error") or "").lower()
    http_status = response.get("http_status")
    if code in {-1007, -1008}:
        return True
    if http_status in {408, 429, 500, 502, 503, 504}:
        return True
    retryable_fragments = (
        "server busy",
        "too many requests",
        "timeout",
        "temporarily unavailable",
        "service unavailable",
        "please try again",
    )
    return any(fragment in msg for fragment in retryable_fragments)


def live_position_context(client: BinanceClient, symbol: str, expected_side: str,
                          *, response: dict[str, Any] | None = None) -> dict[str, Any]:
    # Preparation may supply one authenticated account snapshot. Actual writes
    # deliberately omit it and retain their fresh per-symbol verification.
    res = response if response is not None else client.position_risk(symbol)
    out: dict[str, Any] = {"response": {"ok": res.get("ok"), "http_status": res.get("http_status")}}
    if not res.get("ok"):
        out["ok"] = False
        out["reason"] = "live_position_read_failed"
        out["error"] = res.get("error")
        return out

    rows = res.get("data")
    if (not isinstance(rows, list) or len(rows) > 1
            or any(not isinstance(item, dict) or item.get('symbol') != symbol
                   or item.get('positionSide', 'BOTH') != 'BOTH' for item in rows)):
        out.update(ok=False, reason='invalid_position_risk_response')
        return out
    row = rows[0] if rows else {}
    try:
        # Empty authenticated v3 results mean no position. Missing/invalid
        # amount on an actual row does NOT mean zero exposure.
        amount = Decimal(str(row['positionAmt'])) if rows else Decimal('0')
        if not amount.is_finite():
            raise ValueError('nonfinite_position_amount')
    except (KeyError, ValueError, ArithmeticError):
        out.update(ok=False, reason='invalid_position_risk_response')
        return out
    if amount == 0:
        out.update({"ok": False, "reason": "position_closed_before_stop_update", "positionAmt": str(amount), "row": row})
        return out

    live_side = "long" if amount > 0 else "short"
    if expected_side and live_side != expected_side:
        out.update({
            "ok": False,
            "reason": "live_position_side_mismatch",
            "positionAmt": str(amount),
            "live_side": live_side,
            "expected_side": expected_side,
            "row": row,
        })
        return out

    out.update({
        "ok": True,
        "reason": "live_position_open",
        "positionAmt": str(amount),
        "quantity": str(abs(amount)),
        "markPrice": str(dec(row.get("markPrice"), "0")),
        "entryPrice": str(dec(row.get("entryPrice"), "0")),
        "row": row,
    })
    return out


def position_confirmed_flat(context: dict[str, Any]) -> bool:
    """An unsuccessful verification is UNKNOWN, not proof of zero exposure."""
    if (context.get('ok') is not False
            or (context.get('response') or {}).get('ok') is not True
            or context.get('reason') != 'position_closed_before_stop_update'):
        return False
    try:
        amount = Decimal(str(context['positionAmt']))
        return amount.is_finite() and amount == 0
    except (KeyError, ValueError, ArithmeticError):
        return False


def aggressive_reduce_only_limit_close(
    client: BinanceClient,
    symbol: str,
    side: str,
    mark: Decimal,
    quantity: Decimal,
    tick: Decimal,
    client_id: str,
    reason: str,
) -> dict[str, Any]:
    if not symbol or side not in {"long", "short"} or mark <= 0 or quantity <= 0:
        return {"ok": False, "reason": "invalid_emergency_limit_context", "symbol": symbol}
    close_side = "SELL" if side == "long" else "BUY"
    raw_price = mark * (Decimal("0.98") if close_side == "SELL" else Decimal("1.02"))
    price = round_price(raw_price, tick, "down" if close_side == "SELL" else "up")
    request = {
        "symbol": symbol,
        "side": close_side,
        "type": "LIMIT",
        "timeInForce": "GTC",
        "quantity": fmt(quantity),
        "price": fmt(price),
        "reduceOnly": "true",
        "newClientOrderId": client_id,
    }
    submit = client.submit_order(request)
    return {
        "ok": bool(submit.get("ok")),
        "reason": reason,
        "mark": fmt(mark),
        "request": request,
        "submit": submit,
    }


def safe_profit_lock_client_id(symbol: str, row: dict[str, Any], recommendation: dict[str, Any], new_stop: Decimal) -> str:
    raw = "|".join(
        [
            symbol,
            str(row.get("entryPrice") or ""),
            str(row.get("positionAmt") or ""),
            str(row.get("current_stop") or ""),
            str(new_stop),
            str(recommendation.get("reason") or ""),
            str(time.time_ns()),
        ]
    ).encode("utf-8", errors="ignore")
    reason = str(recommendation.get("reason") or "").lower()
    prefix = "v4ls" if "loss_stop_lock" in reason else "v4pl"
    return f"{prefix}_{hashlib.sha256(raw).hexdigest()[:24]}"


def load_symbol_rules(settings: dict[str, Any]) -> dict[str, dict[str, Decimal]]:
    payload = read_json(Path(settings.get("exchange_info_cache_path") or ""), {})
    out: dict[str, dict[str, Decimal]] = {}
    for row in payload.get("symbols") or []:
        if not isinstance(row, dict) or not row.get("symbol"):
            continue
        filters = {f.get("filterType"): f for f in row.get("filters") or [] if isinstance(f, dict)}
        price_filter = filters.get("PRICE_FILTER") or {}
        out[str(row["symbol"]).upper()] = {"tick_size": dec(price_filter.get("tickSize"), "0")}
    return out


def hard_profit_lock_candidate(plan: dict[str, Any], side: str, entry: Decimal, price: Decimal, current_stop: Decimal) -> dict[str, Any]:
    initial_stop = dec(plan.get("initial_stop") or plan.get("stop"), "0")
    risk = risk_abs(side, entry, initial_stop)
    open_profit = pnl_abs(side, entry, price)
    if entry <= 0 or risk <= 0 or open_profit <= 0:
        return {"active": False, "reason": "not_in_profit_or_invalid_risk"}

    unrealized_r = open_profit / risk
    engine = str(plan.get("engine") or "")
    timeframe = str(plan.get("timeframe") or "")
    is_4h = "4h" in engine.lower() or timeframe.lower() == "4h"

    tiers = (
        [(Decimal("4.00"), Decimal("2.00"), "high"), (Decimal("2.50"), Decimal("1.50"), "mid"), (Decimal("1.50"), Decimal("1.00"), "start")]
        if is_4h
        else [(Decimal("3.00"), Decimal("1.50"), "high"), (Decimal("2.00"), Decimal("1.00"), "mid"), (Decimal("1.20"), Decimal("0.75"), "start")]
    )

    lock_r = None
    tier_name = None
    for threshold, tier_lock_r, name in tiers:
        if unrealized_r >= threshold:
            lock_r = tier_lock_r
            tier_name = name
            break
    if lock_r is None:
        return {"active": False, "reason": "below_timeframe_threshold", "unrealized_r": float(unrealized_r), "is_4h": is_4h}

    if lock_r >= unrealized_r:
        lock_r = max(Decimal("0.01"), unrealized_r * Decimal("0.50"))

    candidate = entry + (risk * lock_r) if side == "long" else entry - (risk * lock_r)
    min_improve = entry * Decimal("0.0003")
    return {
        "active": stop_improves(side, candidate, current_stop, price, min_improve),
        "reason": "candidate_improves_stop",
        "candidate_stop": str(candidate),
        "unrealized_r": float(unrealized_r),
        "lock_r": float(lock_r),
        "tier": tier_name,
        "is_4h": is_4h,
        "min_improve": str(min_improve),
    }


def hard_profit_lock_thresholds(plan: dict[str, Any], side: str, entry: Decimal, quantity: Decimal) -> dict[str, Any]:
    initial_stop = dec(plan.get("initial_stop") or plan.get("stop"), "0")
    risk = risk_abs(side, entry, initial_stop)
    engine = str(plan.get("engine") or "")
    timeframe = str(plan.get("timeframe") or "")
    is_4h = "4h" in engine.lower() or timeframe.lower() == "4h"
    start_r = Decimal("1.50") if is_4h else Decimal("1.20")
    start_profit_abs = risk * start_r
    start_price = entry + start_profit_abs if side == "long" else entry - start_profit_abs
    return {
        "is_4h": is_4h,
        "start_r": float(start_r),
        "risk_per_unit": str(risk),
        "quantity_abs": str(abs(quantity)),
        "risk_usdt": str(risk * abs(quantity)),
        "start_profit_per_unit": str(start_profit_abs),
        "start_profit_usdt": str(start_profit_abs * abs(quantity)),
        "start_price": str(start_price),
    }


def usdt_profit_lock_candidate(
    settings: dict[str, Any],
    plan: dict[str, Any],
    side: str,
    entry: Decimal,
    price: Decimal,
    current_stop: Decimal,
    quantity: Decimal,
    tick_size: Decimal,
) -> dict[str, Any]:
    cfg = ((settings.get("profit_lock_mirror") or {}).get("usdt_profit_lock") or {})
    if not cfg.get("enabled"):
        return {"active": False, "reason": "disabled"}
    qty = abs(quantity)
    if side not in {"long", "short"} or entry <= 0 or price <= 0 or qty <= 0:
        return {"active": False, "reason": "invalid_context"}

    open_profit_usdt = pnl_abs(side, entry, price) * qty
    if open_profit_usdt <= 0:
        return {"active": False, "reason": "not_in_profit", "open_profit_usdt": str(open_profit_usdt)}

    timeframe = str(plan.get("timeframe") or "").lower()
    engine = str(plan.get("engine") or "").lower()
    tier_profiles = cfg.get("timeframe_tiers") if isinstance(cfg.get("timeframe_tiers"), dict) else {}
    profile_key = "4h" if timeframe == "4h" or "4h" in engine else "1h" if timeframe == "1h" or "1h" in engine else "15m" if timeframe == "15m" or "15m" in engine else "5m" if timeframe == "5m" or "5m" in engine else "default"
    fee_buffer_by_tf = cfg.get("fee_buffer_usdt_by_timeframe") if isinstance(cfg.get("fee_buffer_usdt_by_timeframe"), dict) else {}
    # An absent timeframe uses the declared map default before the legacy scalar.
    # Preserve an explicitly configured zero instead of treating it as missing.
    fee_buffer_value = fee_buffer_by_tf.get(
        profile_key, fee_buffer_by_tf.get("default", cfg.get("fee_buffer_usdt"))
    )
    fee_buffer_usdt = dec(fee_buffer_value, "0")
    open_profit_net_usdt = open_profit_usdt - fee_buffer_usdt
    initial_stop = dec(plan.get("initial_stop") or plan.get("stop"), "0")
    risk = risk_abs(side, entry, initial_stop)
    open_profit_r = (pnl_abs(side, entry, price) / risk) if risk > 0 else Decimal("0")
    min_r_by_tf = cfg.get("min_unrealized_r_by_timeframe") if isinstance(cfg.get("min_unrealized_r_by_timeframe"), dict) else {}
    min_unrealized_r = dec(min_r_by_tf.get(profile_key) or cfg.get("min_unrealized_r"), "0")
    require_min_unrealized_r = bool(cfg.get("require_min_unrealized_r"))
    if require_min_unrealized_r and min_unrealized_r > 0 and open_profit_r < min_unrealized_r:
        return {
            "active": False,
            "reason": "below_min_unrealized_r",
            "open_profit_usdt": str(open_profit_usdt),
            "open_profit_r": str(open_profit_r),
            "min_unrealized_r": str(min_unrealized_r),
            "require_min_unrealized_r": require_min_unrealized_r,
            "profile": profile_key,
        }

    tiers = tier_profiles.get(profile_key) or cfg.get("tiers") or [
        {"trigger_profit_usdt": "3.00", "lock_profit_usdt": "2.00", "name": "protect_2_usdt"},
        {"trigger_profit_usdt": "2.00", "lock_profit_usdt": "1.25", "name": "protect_1_25_usdt"},
        {"trigger_profit_usdt": "1.20", "lock_profit_usdt": "0.75", "name": "protect_after_costs"},
    ]
    chosen = None
    for tier in sorted(tiers, key=lambda x: dec(x.get("trigger_profit_usdt"), "0"), reverse=True):
        trigger = dec(tier.get("trigger_profit_usdt"), "0")
        if open_profit_net_usdt >= trigger:
            chosen = tier
            break
    if not chosen:
        first_trigger = min((dec(t.get("trigger_profit_usdt"), "0") for t in tiers), default=Decimal("0"))
        return {
            "active": False,
            "reason": "below_usdt_threshold",
            "open_profit_usdt": str(open_profit_usdt),
            "open_profit_net_usdt": str(open_profit_net_usdt),
            "fee_buffer_usdt": str(fee_buffer_usdt),
            "first_trigger_profit_usdt": str(first_trigger),
            "profile": profile_key,
        }

    lock_profit_net_usdt = dec(chosen.get("lock_profit_usdt"), "0")
    lock_profit_usdt = min(lock_profit_net_usdt + fee_buffer_usdt, open_profit_usdt * Decimal("0.90"))
    if lock_profit_usdt <= 0:
        return {"active": False, "reason": "invalid_lock_profit", "open_profit_usdt": str(open_profit_usdt)}

    lock_per_unit = lock_profit_usdt / qty
    candidate = entry + lock_per_unit if side == "long" else entry - lock_per_unit
    min_improve = max(entry * dec(cfg.get("min_improve_pct"), "0.0001"), tick_size)
    return {
        "active": stop_improves(side, candidate, current_stop, price, min_improve),
        "reason": "candidate_improves_stop",
        "candidate_stop": str(candidate),
        "open_profit_usdt": str(open_profit_usdt),
        "open_profit_net_usdt": str(open_profit_net_usdt),
        "fee_buffer_usdt": str(fee_buffer_usdt),
        "open_profit_r": str(open_profit_r),
        "min_unrealized_r": str(min_unrealized_r),
        "require_min_unrealized_r": require_min_unrealized_r,
        "lock_profit_usdt": str(lock_profit_usdt),
        "lock_profit_net_usdt": str(lock_profit_net_usdt),
        "lock_per_unit": str(lock_per_unit),
        "tier": str(chosen.get("name") or "usdt_profit_lock"),
        "profile": profile_key,
        "min_improve": str(min_improve),
    }


def loss_stop_lock_candidate(
    settings: dict[str, Any],
    plan: dict[str, Any],
    side: str,
    entry: Decimal,
    price: Decimal,
    current_stop: Decimal,
    quantity: Decimal,
    tick_size: Decimal,
) -> dict[str, Any]:
    cfg = ((settings.get("profit_lock_mirror") or {}).get("loss_stop_lock") or {})
    if not cfg.get("enabled"):
        return {"active": False, "reason": "disabled"}
    qty = abs(quantity)
    if side not in {"long", "short"} or entry <= 0 or price <= 0 or current_stop <= 0 or qty <= 0:
        return {"active": False, "reason": "invalid_context"}

    open_pnl_usdt = pnl_abs(side, entry, price) * qty
    timeframe = str(plan.get("timeframe") or "").lower()
    engine = str(plan.get("engine") or "").lower()
    profile_key = "4h" if timeframe == "4h" or "4h" in engine else "1h" if timeframe == "1h" or "1h" in engine else "15m" if timeframe == "15m" or "15m" in engine else "5m" if timeframe == "5m" or "5m" in engine else "default"
    enabled_timeframes = cfg.get("enabled_timeframes")
    if isinstance(enabled_timeframes, list) and enabled_timeframes and profile_key not in {str(x).lower() for x in enabled_timeframes}:
        return {"active": False, "reason": "timeframe_disabled", "profile": profile_key}

    initial_stop = dec(plan.get("initial_stop") or plan.get("stop"), "0")
    initial_risk_usdt = risk_abs(side, entry, initial_stop) * qty
    min_initial_risk_usdt = dec(cfg.get("min_initial_risk_usdt"), "0")
    initial_risk_below_minimum = bool(min_initial_risk_usdt > 0 and initial_risk_usdt < min_initial_risk_usdt)

    configured_trigger_loss_usdt = dec(cfg.get("trigger_loss_usdt"), "0.80")
    configured_lock_loss_usdt = dec(cfg.get("lock_loss_usdt"), "1.00")
    trigger_loss_usdt = configured_trigger_loss_usdt
    lock_loss_usdt = configured_lock_loss_usdt
    dynamic_enabled = bool(cfg.get("dynamic_by_initial_risk", True))
    if dynamic_enabled and initial_risk_usdt > 0:
        trigger_ratio = dec(cfg.get("trigger_initial_risk_ratio"), "0.75")
        lock_ratio = dec(cfg.get("lock_initial_risk_ratio"), "0.95")
        min_trigger = dec(cfg.get("min_trigger_loss_usdt"), "0.05")
        min_lock = dec(cfg.get("min_lock_loss_usdt"), "0.08")
        trigger_loss_usdt = min(configured_trigger_loss_usdt, max(min_trigger, initial_risk_usdt * trigger_ratio))
        lock_loss_usdt = min(configured_lock_loss_usdt, max(min_lock, initial_risk_usdt * lock_ratio))
        lock_loss_usdt = max(trigger_loss_usdt, lock_loss_usdt)
    if trigger_loss_usdt <= 0 or lock_loss_usdt <= 0:
        return {"active": False, "reason": "invalid_loss_thresholds"}

    if open_pnl_usdt > -trigger_loss_usdt:
        return {
            "active": False,
            "reason": "initial_risk_below_minimum" if initial_risk_below_minimum else "below_loss_trigger",
            "open_pnl_usdt": str(open_pnl_usdt),
            "trigger_loss_usdt": str(trigger_loss_usdt),
            "lock_loss_usdt": str(lock_loss_usdt),
            "configured_trigger_loss_usdt": str(configured_trigger_loss_usdt),
            "configured_lock_loss_usdt": str(configured_lock_loss_usdt),
            "initial_risk_usdt": str(initial_risk_usdt),
            "min_initial_risk_usdt": str(min_initial_risk_usdt),
            "initial_risk_below_minimum": initial_risk_below_minimum,
            "dynamic_by_initial_risk": dynamic_enabled,
            "profile": profile_key,
        }

    lock_per_unit = lock_loss_usdt / qty
    candidate = entry - lock_per_unit if side == "long" else entry + lock_per_unit
    min_improve = max(entry * dec(cfg.get("min_improve_pct"), "0.0001"), tick_size)
    breached = target_stop_already_breached(side, candidate, price)
    improves = stop_improves(side, candidate, current_stop, price, min_improve)
    return {
        "active": bool(improves or breached),
        "reason": "loss_lock_target_breached_emergency_close" if breached else "candidate_improves_stop",
        "candidate_stop": str(candidate),
        "open_pnl_usdt": str(open_pnl_usdt),
        "trigger_loss_usdt": str(trigger_loss_usdt),
        "lock_loss_usdt": str(lock_loss_usdt),
        "configured_trigger_loss_usdt": str(configured_trigger_loss_usdt),
        "configured_lock_loss_usdt": str(configured_lock_loss_usdt),
        "initial_risk_usdt": str(initial_risk_usdt),
        "min_initial_risk_usdt": str(min_initial_risk_usdt),
        "initial_risk_below_minimum": initial_risk_below_minimum,
        "dynamic_by_initial_risk": dynamic_enabled,
        "lock_per_unit": str(lock_per_unit),
        "profile": profile_key,
        "min_improve": str(min_improve),
        "target_stop_breached": breached,
        "emergency_close": breached,
    }


def staged_profit_lock_candidate(
    settings: dict[str, Any],
    plan: dict[str, Any],
    side: str,
    entry: Decimal,
    price: Decimal,
    current_stop: Decimal,
    tick_size: Decimal,
) -> dict[str, Any]:
    cfg = ((settings.get("profit_lock_mirror") or {}).get("staged_r_profit_lock") or {})
    if not cfg.get("enabled"):
        return {"active": False, "reason": "disabled"}
    initial_stop = dec(plan.get("initial_stop") or plan.get("stop"), "0")
    risk = risk_abs(side, entry, initial_stop)
    open_profit = pnl_abs(side, entry, price)
    if side not in {"long", "short"} or entry <= 0 or price <= 0 or risk <= 0 or open_profit <= 0:
        return {"active": False, "reason": "invalid_or_not_in_profit"}

    timeframe = str(plan.get("timeframe") or "").lower()
    engine = str(plan.get("engine") or "").lower()
    profile_key = "4h" if timeframe == "4h" or "4h" in engine else "1h" if timeframe == "1h" or "1h" in engine else "15m" if timeframe == "15m" or "15m" in engine else "5m" if timeframe == "5m" or "5m" in engine else "default"
    profiles = cfg.get("timeframe_tiers") if isinstance(cfg.get("timeframe_tiers"), dict) else {}
    tiers = profiles.get(profile_key) or cfg.get("tiers") or []
    if not tiers:
        return {"active": False, "reason": "missing_tiers", "profile": profile_key}

    open_profit_r = open_profit / risk
    chosen = None
    for tier in sorted(tiers, key=lambda x: dec(x.get("trigger_r"), "0"), reverse=True):
        trigger_r = dec(tier.get("trigger_r"), "0")
        if open_profit_r >= trigger_r:
            chosen = tier
            break
    if not chosen:
        first_trigger = min((dec(t.get("trigger_r"), "0") for t in tiers), default=Decimal("0"))
        return {
            "active": False,
            "reason": "below_staged_r_threshold",
            "open_profit_r": str(open_profit_r),
            "first_trigger_r": str(first_trigger),
            "profile": profile_key,
        }

    lock_r = dec(chosen.get("lock_r"), "0")
    if lock_r <= 0:
        return {"active": False, "reason": "invalid_lock_r", "open_profit_r": str(open_profit_r), "profile": profile_key}
    if lock_r >= open_profit_r:
        lock_r = max(Decimal("0.01"), open_profit_r * Decimal("0.50"))

    candidate = entry + (risk * lock_r) if side == "long" else entry - (risk * lock_r)
    min_improve = max(entry * dec(cfg.get("min_improve_pct"), "0.0001"), tick_size)
    return {
        "active": stop_improves(side, candidate, current_stop, price, min_improve),
        "reason": "candidate_improves_stop",
        "candidate_stop": str(candidate),
        "open_profit_r": str(open_profit_r),
        "lock_r": str(lock_r),
        "tier": str(chosen.get("name") or "staged_r_profit_lock"),
        "profile": profile_key,
        "min_improve": str(min_improve),
    }


def _iso_ms(value: Any) -> int:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return int(parsed.timestamp() * 1000)
    except Exception:
        return 0


def fully_observed_position_bars(
    closed_bars: list[dict[str, Any]],
    first_seen_ms: int,
) -> list[dict[str, Any]]:
    if first_seen_ms <= 0:
        return []
    return [
        bar
        for bar in closed_bars
        if int(bar.get("open_time") or 0) >= first_seen_ms
    ]


def strategy_trail_exit_owner(
    settings: dict[str, Any],
    plan: dict[str, Any],
) -> bool:
    mirror_cfg = settings.get("profit_lock_mirror") if isinstance(settings.get("profit_lock_mirror"), dict) else {}
    cfg = mirror_cfg.get("strategy_trail") if isinstance(mirror_cfg.get("strategy_trail"), dict) else {}
    strategy_version = str(plan.get("strategy_version") or plan.get("strategy_source") or "")
    return bool(
        str(plan.get("exit_policy_id") or "") == "profit_lock_trail_v1"
        and cfg.get("enabled") is True
        and cfg.get("validated") is True
        and strategy_version in {str(value) for value in (cfg.get("strategy_versions") or [])}
        and settings.get("apply_stop_update_enabled") is True
        and mirror_cfg.get("apply_stop_update") is True
    )


def strategy_trail_economic_floor(
    side: str,
    entry: Decimal,
    quantity: Decimal,
    tick_size: Decimal,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    if not bool(cfg.get("enabled", False)):
        return {"active": False, "reason": "disabled"}
    fee_rate = dec(cfg.get("taker_fee_rate_per_side"), "0.0005")
    exit_adverse_rate = dec(cfg.get("exit_adverse_rate"), "0.0008")
    funding_buffer = dec(cfg.get("funding_buffer_usdt"), "0.10")
    min_net_lock = dec(cfg.get("min_net_lock_usdt"), "0.25")
    if (
        side not in {"long", "short"}
        or entry <= 0
        or quantity <= 0
        or fee_rate < 0
        or fee_rate >= 1
        or exit_adverse_rate < 0
        or exit_adverse_rate >= 1
    ):
        return {"active": False, "reason": "invalid_context"}

    reserve = funding_buffer + min_net_lock
    if side == "long":
        required_exit_fill = (
            entry * quantity * (Decimal("1") + fee_rate) + reserve
        ) / (quantity * (Decimal("1") - fee_rate))
        raw_stop = required_exit_fill / (Decimal("1") - exit_adverse_rate)
        stop = round_price(raw_stop, tick_size, "up")
        adverse_exit_fill = stop * (Decimal("1") - exit_adverse_rate)
        gross = (adverse_exit_fill - entry) * quantity
    else:
        required_exit_fill = (
            entry * quantity * (Decimal("1") - fee_rate) - reserve
        ) / (quantity * (Decimal("1") + fee_rate))
        if required_exit_fill <= 0:
            return {"active": False, "reason": "invalid_required_exit_fill"}
        raw_stop = required_exit_fill / (Decimal("1") + exit_adverse_rate)
        stop = round_price(raw_stop, tick_size, "down")
        adverse_exit_fill = stop * (Decimal("1") + exit_adverse_rate)
        gross = (entry - adverse_exit_fill) * quantity

    entry_fee = entry * quantity * fee_rate
    exit_fee = adverse_exit_fill * quantity * fee_rate
    estimated_net = gross - entry_fee - exit_fee - funding_buffer
    return {
        "active": True,
        "reason": "economic_floor_ready",
        "candidate_stop": str(stop),
        "estimated_net_at_stop_usdt": str(estimated_net),
        "min_net_lock_usdt": str(min_net_lock),
        "funding_buffer_usdt": str(funding_buffer),
        "taker_fee_rate_per_side": str(fee_rate),
        "exit_adverse_rate": str(exit_adverse_rate),
    }


def strategy_trail_shadow_candidate(
    settings: dict[str, Any],
    plan: dict[str, Any],
    row: dict[str, Any],
    side: str,
    entry: Decimal,
    price: Decimal,
    current_stop: Decimal,
    tick_size: Decimal,
) -> dict[str, Any]:
    cfg = ((settings.get("profit_lock_mirror") or {}).get("strategy_trail") or {})
    exit_owner = strategy_trail_exit_owner(settings, plan)
    if not exit_owner and not bool(cfg.get("shadow_recommendations", False)):
        return {"active": False, "reason": "shadow_recommendations_disabled"}
    strategy_version = str(plan.get("strategy_version") or plan.get("strategy_source") or "")
    configured_versions = {str(value) for value in (cfg.get("strategy_versions") or [])}
    if strategy_version not in configured_versions:
        return {"active": False, "reason": "not_strategy_portfolio_plan"}

    initial_stop = dec(plan.get("initial_stop") or plan.get("stop"), "0")
    risk = risk_abs(side, entry, initial_stop)
    if side not in {"long", "short"} or min(entry, price, current_stop, risk) <= 0:
        return {"active": False, "reason": "invalid_context"}

    policy = plan.get("exit_policy") if isinstance(plan.get("exit_policy"), dict) else {}
    shadow_policy = cfg.get("shadow_policy") if isinstance(cfg.get("shadow_policy"), dict) else {}
    policy = policy if str(plan.get("exit_policy_id")) == "profit_lock_trail_v1" and policy else shadow_policy
    if not policy:
        return {"active": False, "reason": "missing_shadow_policy"}

    atr_cfg = policy.get("atr") if isinstance(policy.get("atr"), dict) else {}
    atr_period = int(atr_cfg.get("period") or 14)
    atr_mult = dec(atr_cfg.get("mult"), "1.65")
    timeframe = str(atr_cfg.get("timeframe") or "1h")
    identity = str(plan.get("execution_identity") or row.get("execution_identity") or "")
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    peak_doc = read_json(runtime / "profit_lock_peaks.json", {})
    peak_rows = peak_doc.get("peaks") if isinstance(peak_doc.get("peaks"), dict) else {}
    peak_state = peak_rows.get(identity) if isinstance(peak_rows.get(identity), dict) else {}
    first_seen_ms = _iso_ms(peak_state.get("first_seen_at"))

    market = market_cache_snapshot()
    symbols = market.get("symbols") if isinstance(market.get("symbols"), dict) else {}
    symbol = str(plan.get("symbol") or row.get("symbol") or "").upper()
    bars = ((symbols.get(symbol) or {}).get(timeframe) or []) if isinstance(symbols.get(symbol), dict) else []
    closed = [
        bar for bar in bars
        if isinstance(bar, dict)
        and bar.get("closed") is True
        and int(bar.get("close_time") or 0) <= int(time.time() * 1000)
    ]
    atr_bars = closed[-(atr_period + 1):]
    true_ranges: list[Decimal] = []
    for index, bar in enumerate(atr_bars):
        high = dec(bar.get("high"), "0")
        low = dec(bar.get("low"), "0")
        if high <= 0 or low <= 0:
            continue
        previous_close = dec(atr_bars[index - 1].get("close"), "0") if index > 0 else Decimal("0")
        true_range = high - low
        if previous_close > 0:
            true_range = max(true_range, abs(high - previous_close), abs(low - previous_close))
        true_ranges.append(true_range)
    atr = (
        sum(true_ranges[-atr_period:], Decimal("0")) / Decimal(atr_period)
        if len(true_ranges) >= atr_period
        else Decimal("0")
    )

    # The entry-hour bar contains price action from before the fill. Mark-cycle
    # peaks cover the partial first hour; only later complete bars may augment it.
    position_bars = fully_observed_position_bars(closed, first_seen_ms)
    observed_peak = dec(peak_state.get("effective_peak_price") or peak_state.get("mark_peak_price"), "0")
    bar_peak = Decimal("0")
    if position_bars:
        values = [dec(bar.get("high" if side == "long" else "low"), "0") for bar in position_bars]
        values = [value for value in values if value > 0]
        if values:
            bar_peak = max(values) if side == "long" else min(values)
    peaks = [value for value in (price, observed_peak, bar_peak) if value > 0]
    effective_peak = max(peaks) if side == "long" else min(peaks)
    peak_r = pnl_abs(side, entry, effective_peak) / risk

    activation_r = dec(policy.get("activation_r"), "1")
    if peak_r < activation_r:
        return {
            "active": False,
            "reason": "below_activation_r",
            "strategy_version": strategy_version,
            "peak_r": float(peak_r),
            "activation_r": float(activation_r),
            "atr": str(atr),
            "effective_peak_price": str(effective_peak),
            "position_bar_count": len(position_bars),
        }
    if atr <= 0:
        return {
            "active": False,
            "reason": "insufficient_closed_bars_for_atr",
            "strategy_version": strategy_version,
            "peak_r": float(peak_r),
            "atr_period": atr_period,
            "atr_bar_count": len(true_ranges),
        }

    floor_r = Decimal("0")
    for tier in policy.get("floor_tiers") or []:
        if peak_r >= dec(tier.get("min_mfe_r"), "0"):
            floor_r = max(floor_r, dec(tier.get("protected_r"), "0"))
    position = row.get("position") if isinstance(row.get("position"), dict) else row
    quantity = abs(dec(position.get("positionAmt") or position.get("position_amt"), "0"))
    economic_cfg = cfg.get("economic_floor") if isinstance(cfg.get("economic_floor"), dict) else {}
    economic_floor = strategy_trail_economic_floor(
        side,
        entry,
        quantity,
        tick_size,
        economic_cfg,
    )
    economic_stop = dec(economic_floor.get("candidate_stop"), "0")
    economic_reachable = bool(
        economic_floor.get("active")
        and (
            (side == "long" and entry < economic_stop < price)
            or (side == "short" and price < economic_stop < entry)
        )
    )
    economic_floor_r = (
        pnl_abs(side, entry, economic_stop) / risk
        if economic_reachable
        else Decimal("0")
    )
    atr_price = effective_peak - atr_mult * atr if side == "long" else effective_peak + atr_mult * atr
    atr_r = pnl_abs(side, entry, atr_price) / risk
    give_cfg = policy.get("mfe_giveback") if isinstance(policy.get("mfe_giveback"), dict) else {}
    giveback_r = Decimal("0")
    if peak_r >= dec(give_cfg.get("starts_at_r"), "4"):
        giveback_r = peak_r * dec(give_cfg.get("lock_ratio"), "0.70")
    current_stop_r = pnl_abs(side, entry, current_stop) / risk
    candidate_r = max(current_stop_r, floor_r, atr_r, giveback_r, economic_floor_r)
    raw_candidate = entry + risk * candidate_r if side == "long" else entry - risk * candidate_r
    candidate = round_price(raw_candidate, tick_size, "down" if side == "long" else "up")
    min_step = risk * dec(policy.get("min_stop_step_r"), "0.10")
    improves = stop_improves(side, candidate, current_stop, price, max(min_step, tick_size))
    return {
        "active": improves,
        "reason": (
            "strategy_trail_candidate_improves_stop"
            if exit_owner and improves
            else "strategy_trail_candidate_no_improvement"
            if exit_owner
            else "shadow_candidate_improves_stop"
            if improves
            else "shadow_candidate_no_improvement"
        ),
        "strategy_version": strategy_version,
        "candidate_stop": str(candidate),
        "candidate_r": float(candidate_r),
        "peak_r": float(peak_r),
        "floor_r": float(floor_r),
        "atr_r": float(atr_r),
        "giveback_r": float(giveback_r),
        "economic_floor": economic_floor,
        "economic_floor_reachable": economic_reachable,
        "economic_floor_r": float(economic_floor_r),
        "atr": str(atr),
        "atr_method": f"rolling_tr_mean_{atr_period}_closed_{timeframe}",
        "effective_peak_price": str(effective_peak),
        "bar_peak_price": str(bar_peak) if bar_peak > 0 else None,
        "position_bar_count": len(position_bars),
        "exchange_write": exit_owner,
        "exit_owner": exit_owner,
    }


def smart_profit_lock_candidate(plan: dict[str, Any], side: str, entry: Decimal, price: Decimal, current_stop: Decimal, tp1_hit: bool) -> dict[str, Any]:
    engine = str(plan.get("engine") or "").lower()
    if engine in MAIN_CORE_ENGINES:
        return {"active": False, "reason": "main_core_uses_hard_profit_lock"}
    if not tp1_hit:
        return {"active": False, "reason": "tp1_not_hit"}
    if entry <= 0:
        return {"active": False, "reason": "invalid_entry"}
    open_profit_pct = (pnl_abs(side, entry, price) / entry) * Decimal("100")
    if open_profit_pct <= 0:
        return {"active": False, "reason": "not_in_profit"}

    lock_pct = max(Decimal("0.25"), open_profit_pct * Decimal("0.35"))
    lock_pct = min(lock_pct, Decimal("3.00"))
    candidate = entry * (Decimal("1") + lock_pct / Decimal("100")) if side == "long" else entry * (Decimal("1") - lock_pct / Decimal("100"))
    min_improve = entry * Decimal("0.0005")
    return {
        "active": stop_improves(side, candidate, current_stop, price, min_improve),
        "reason": "candidate_improves_stop",
        "candidate_stop": str(candidate),
        "open_profit_pct": float(open_profit_pct),
        "lock_pct": float(lock_pct),
        "min_improve": str(min_improve),
    }


def extract_rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if not isinstance(payload, dict):
        return []
    if isinstance(payload.get("positions"), list):
        return [x for x in payload["positions"] if isinstance(x, dict)]
    if payload.get("position_open") is True or payload.get("state"):
        return [payload]
    for key in ("positions", "items", "rows"):
        if isinstance(payload.get(key), list):
            return [x for x in payload[key] if isinstance(x, dict)]
    return []


def configured_state_paths(settings: dict[str, Any]) -> list[Path]:
    cfg = settings.get("profit_lock_mirror") or {}
    patterns = cfg.get("position_state_paths") or [str(ROOT / "runtime" / "positions_state.json"), str(ROOT / "runtime" / "positions" / "*" / "state.json")]
    paths: list[Path] = []
    for pattern in patterns:
        matches = glob.glob(str(pattern))
        if matches:
            paths.extend(Path(x) for x in matches)
        else:
            paths.append(Path(pattern))
    seen = set()
    out = []
    for path in paths:
        key = str(path)
        if key not in seen:
            seen.add(key)
            out.append(path)
    return out


def mirror_row(row: dict[str, Any], tick_size: Decimal = Decimal("0"), settings: dict[str, Any] | None = None) -> dict[str, Any]:
    settings = settings or {}
    position = row.get("position") if isinstance(row.get("position"), dict) else row
    plan = row.get("plan_snapshot") or row.get("source_plan") or row.get("plan") or {}
    protection = row.get("protection") if isinstance(row.get("protection"), dict) else {}
    if not isinstance(plan, dict) or not plan:
        return {"status": "skipped", "reason": "missing_plan_snapshot", "source_state": row.get("state")}

    symbol = str(plan.get("symbol") or position.get("symbol") or "").upper()
    position_amt = dec(position.get("positionAmt") or position.get("position_amt"), "0")
    side = str(plan.get("side") or side_from_amt(position_amt)).lower()
    entry = dec(position.get("entryPrice") or position.get("entry_price") or plan.get("entry"), "0")
    mark = dec(position.get("markPrice") or position.get("mark_price") or row.get("mark_price"), "0")
    stop_orders = protection.get("stop_orders") if isinstance(protection.get("stop_orders"), list) else []
    current_stop_order = stop_orders[0] if stop_orders and isinstance(stop_orders[0], dict) else {}
    planned_stop = dec(plan.get("stop") or plan.get("initial_stop"), "0")
    current_stop = dec(protection.get("current_stop") or current_stop_order.get("triggerPrice") or row.get("current_stop") or planned_stop, "0")
    if not symbol or side not in {"long", "short"} or entry <= 0 or mark <= 0 or current_stop <= 0:
        return {"status": "skipped", "reason": "missing_position_prices", "symbol": symbol, "side": side}
    if planned_stop > 0:
        effective_stop_breach = max(current_stop, planned_stop) if side == "long" else min(current_stop, planned_stop)
    else:
        effective_stop_breach = current_stop
    quote_payload = quote_cache_snapshot()
    quote = (quote_payload.get("quotes") or {}).get(symbol) if isinstance(quote_payload.get("quotes"), dict) else None
    closeable_price = close_price_for_side(side, quote or {})
    if closeable_price <= 0:
        closeable_price = mark
    loss_guard_price = min(mark, closeable_price) if side == "long" else max(mark, closeable_price)

    tp1 = dec(plan.get("tp1"), "0")
    tp2 = dec(plan.get("tp2"), "0")
    initial_qty = dec(row.get("initial_quantity") or position.get("initial_quantity"), "0")
    partial_tp1_pct = dec(plan.get("partial_tp1_pct"), "0")
    reduced_after_tp1 = False
    if initial_qty > 0 and partial_tp1_pct > 0:
        expected_after_tp1 = initial_qty * (Decimal("1") - partial_tp1_pct)
        reduced_after_tp1 = abs(position_amt) <= expected_after_tp1 * Decimal("1.01")
    tp1_hit_by_price = (mark >= tp1) if side == "long" else (mark <= tp1)
    tp1_hit = bool(tp1_hit_by_price or reduced_after_tp1)
    tp2_hit_by_mark = tp2 > 0 and ((mark >= tp2) if side == "long" else (mark <= tp2))
    tp2_evidence = tp2_capture_evidence(
        settings,
        symbol,
        str(plan.get("timeframe") or row.get("timeframe") or ""),
        side,
        tp2,
        tp1,
        mark,
    )
    tp2_hit = bool(tp2_hit_by_mark or tp2_evidence.get("active"))

    risk = risk_abs(side, entry, dec(plan.get("initial_stop") or plan.get("stop"), "0"))
    open_profit = pnl_abs(side, entry, mark)
    loss_guard_open_profit = pnl_abs(side, entry, loss_guard_price)
    current_r = open_profit / risk if risk > 0 else Decimal("0")
    exclusive_r = ((settings.get("profit_lock_mirror") or {}).get("exclusive_staged_r") or {})
    exclusive_r_owner = (
        exclusive_r.get("enabled") is True
        and plan.get("engine") == exclusive_r.get("engine") == "cpc_successor_entry_v2"
        and plan.get("timeframe") == exclusive_r.get("timeframe") == "5m"
    )
    staged_settings = settings
    if exclusive_r_owner:
        cfg = settings.get("profit_lock_mirror") or {}
        staged_cfg = cfg.get("staged_r_profit_lock") or {}
        staged_settings = dict(settings, profit_lock_mirror=dict(cfg,
            staged_r_profit_lock=dict(staged_cfg, timeframe_tiers=dict(
                staged_cfg.get("timeframe_tiers") or {}, **{"5m": exclusive_r.get("tiers") or []}))))
    hard = hard_profit_lock_candidate(plan, side, entry, mark, current_stop)
    staged = staged_profit_lock_candidate(staged_settings, plan, side, entry, mark, current_stop, tick_size)
    usdt_lock = usdt_profit_lock_candidate(settings, plan, side, entry, mark, current_stop, position_amt, tick_size)
    loss_lock = loss_stop_lock_candidate(settings, plan, side, entry, loss_guard_price, current_stop, position_amt, tick_size)
    strategy_trail_shadow = strategy_trail_shadow_candidate(
        settings,
        plan,
        row,
        side,
        entry,
        mark,
        current_stop,
        tick_size,
    )
    smart = smart_profit_lock_candidate(plan, side, entry, mark, current_stop, tp1_hit)
    break_even = {"active": False, "reason": "tp1_not_hit"}
    if tp1_hit and plan.get("break_even_after_tp1"):
        be_stop = dec(plan.get("break_even_stop") or plan.get("entry"), "0")
        rounded = round_price(be_stop, tick_size, "down" if side == "long" else "up")
        break_even = {
            "active": stop_improves(side, rounded, current_stop, mark, max(entry * Decimal("0.0001"), tick_size)),
            "reason": "candidate_improves_stop",
            "candidate_stop": str(rounded),
            "raw_candidate_stop": str(be_stop),
            "source": "break_even_after_tp1",
        }

    primary_usdt = bool(((settings.get("profit_lock_mirror") or {}).get("usdt_profit_lock") or {}).get("primary", True))
    candidates = [("break_even_after_tp1", break_even), ("loss_stop_lock", loss_lock), ("staged_profit_lock", staged), ("hard_profit_lock", hard), ("usdt_profit_lock", usdt_lock), ("smart_profit_lock", smart)]
    trail_exit_owner = strategy_trail_exit_owner(settings, plan)
    if exclusive_r_owner:
        # One profit-lock owner. In particular, a staged stop that already
        # equals current_stop must NOT reactivate the tighter hard/USD fallback
        # on the next loop. Existing exchange stops are never widened here.
        active = [("staged_profit_lock", staged)] if staged.get("active") and staged.get("candidate_stop") else []
    elif trail_exit_owner:
        active = []
        if (
            strategy_trail_shadow.get("active")
            and strategy_trail_shadow.get("candidate_stop")
            and strategy_trail_shadow.get("exchange_write") is True
        ):
            active.append(("strategy_trail", strategy_trail_shadow))
    elif primary_usdt:
        preferred = [
            (name, item)
            for name, item in (
                ("break_even_after_tp1", break_even),
                ("loss_stop_lock", loss_lock),
                ("staged_profit_lock", staged),
                ("usdt_profit_lock", usdt_lock),
                ("smart_profit_lock", smart),
            )
            if item.get("active") and item.get("candidate_stop")
        ]
        hard_fallback = [
            ("hard_profit_lock", hard)
            if hard.get("active") and hard.get("candidate_stop")
            else None
        ]
        active = preferred or [row for row in hard_fallback if row]
    else:
        active = [(name, item) for name, item in candidates if item.get("active") and item.get("candidate_stop")]
    recommended = None
    if active:
        key = lambda item: dec(item[1]["candidate_stop"])
        recommended = max(active, key=key) if side == "long" else min(active, key=key)

    llm_invalidation_guard = llm_invalidation_guard_candidate(
        settings,
        plan,
        {"lifecycle": {"current_r": float(current_r), "tp1_hit": tp1_hit}, "execution_identity": row.get("execution_identity")},
        side,
        mark,
    )

    return {
        "status": "mirrored",
        "symbol": symbol,
        "plan_hash": str(row.get("plan_hash") or plan.get("plan_hash") or ""),
        "side": side,
        "positionAmt": str(position_amt),
        "entryPrice": str(entry),
        "markPrice": str(mark),
        "closeablePrice": str(closeable_price),
        "loss_guard_price": str(loss_guard_price),
        "current_stop": str(current_stop),
        "planned_stop": str(planned_stop) if planned_stop > 0 else None,
        "effective_stop_breach": str(effective_stop_breach),
        "stop_trigger_gap": str(effective_stop_breach - current_stop) if side == "long" else str(current_stop - effective_stop_breach),
        "current_stop_order": {
            "algoId": current_stop_order.get("algoId"),
            "clientAlgoId": current_stop_order.get("clientAlgoId"),
            "triggerPrice": current_stop_order.get("triggerPrice"),
        },
        "lifecycle": {
            "tp1_hit": tp1_hit,
            "tp1_hit_by_price": tp1_hit_by_price,
            "tp1_hit_by_position_reduction": reduced_after_tp1,
                "tp2_hit": tp2_hit,
                "tp2_hit_by_mark": tp2_hit_by_mark,
                "tp2_capture_evidence": tp2_evidence,
                "current_r": float(current_r),
            "risk_abs": str(risk),
            "open_profit_abs": str(open_profit),
            "loss_guard_open_profit_abs": str(loss_guard_open_profit),
            "unrealized_pnl_usdt_calc": str(open_profit * abs(position_amt)),
            "loss_guard_pnl_usdt_calc": str(loss_guard_open_profit * abs(position_amt)),
        },
        "profit_lock": {
            "exclusive_staged_r_owner": exclusive_r_owner,
            "policy_id": exclusive_r.get("policy_id") if exclusive_r_owner else None,
            "hard_profit_lock": hard,
            "staged_profit_lock": staged,
            "usdt_profit_lock": usdt_lock,
            "loss_stop_lock": loss_lock,
            "break_even_after_tp1": break_even,
            "hard_profit_lock_thresholds": hard_profit_lock_thresholds(plan, side, entry, position_amt),
            "smart_profit_lock": smart,
            "strategy_trail_shadow": strategy_trail_shadow,
            "strategy_trail_exit_owner": trail_exit_owner,
            "recommended_stop_update": {"reason": recommended[0], "new_stop": recommended[1]["candidate_stop"]} if recommended else None,
            "apply_stop_update": bool(settings.get("apply_stop_update_enabled") and (settings.get("profit_lock_mirror") or {}).get("apply_stop_update")),
        },
        "plan_meta": {
            "engine": plan.get("engine"),
            "candidate_id": plan.get("candidate_id"),
            "entry_order_id": plan.get("entry_order_id"),
            "timeframe": plan.get("timeframe") or plan.get("tf"),
            "source_layer": plan.get("source_layer"),
            "producer": plan.get("producer"),
            "strategy_source": plan.get("strategy_source"),
            "v4_mirror_source": plan.get("v4_mirror_source"),
            "execution_identity": plan.get("execution_identity") or row.get("execution_identity"),
            "exit_policy_id": plan.get("exit_policy_id") or "fixed_tp_v1",
            "reason": plan.get("reason"),
            "invalidation": plan.get("invalidation"),
            "llm_telemetry": plan.get("llm_telemetry"),
        },
        "llm_invalidation_guard": llm_invalidation_guard,
    }


def persist_successor_profit_lock_stop(settings, row, verification, client_id):
    """Exact verified stop identity is durable before the prior stop is removed."""
    meta=row.get('plan_meta') or {}
    if meta.get('engine')!='cpc_successor_entry_v2':return
    owned=verification.get('order') or {}
    if verification.get('matched_by')!='clientAlgoId' or owned.get('clientAlgoId')!=client_id:
        raise ValueError('successor_profit_lock_exact_client_required')
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    runtime=Path(settings.get('runtime_dir') or ROOT/'runtime')
    SuccessorReservations(runtime/'successor_reservations_v2.sqlite3').save_owned_stop(
        candidate_id=meta['candidate_id'],entry_order_id=meta['entry_order_id'],order=owned)


def successor_stop_ledger_path(settings):
    return Path(settings.get('runtime_dir') or ROOT/'runtime')/'successor_reservations_v2.sqlite3'


def recover_successor_stop_move(settings, row, client):
    """Resolve previously committed identity, independent of a new recommendation."""
    from execution_layer_v4.src.successor_stop_moves_v2 import read_pending, recover
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    meta = row.get('plan_meta') or {}
    pending = read_pending(successor_stop_ledger_path(settings), meta)
    if pending is None: return None
    verification = recover(client, SuccessorReservations(successor_stop_ledger_path(settings)),
        candidate_id=meta['candidate_id'], entry_order_id=meta['entry_order_id'], pending=pending)
    return {'event_type': 'profit_lock.stop_move_recovery', 'symbol': row['symbol'],
        'clientAlgoId': pending['request']['clientAlgoId'], 'verification': verification,
        'ok': verification['ok'], 'applied': verification['ok'], 'exchange_posts': 0,
        'cancel_old_skipped_reason': 'recovery_keeps_existing_stop'}


def apply_recommended_stop_updates(settings: dict[str, Any], mirrored: list[dict[str, Any]], tick_by_symbol: dict[str, dict[str, Decimal]]) -> list[dict[str, Any]]:
    cfg = settings.get("profit_lock_mirror") or {}
    apply_enabled = bool(settings.get("apply_stop_update_enabled") and cfg.get("apply_stop_update"))
    if not apply_enabled:
        return []
    client = BinanceClient(settings)
    if not client.has_credentials():
        return [{"ok": False, "reason": "missing_binance_api_credentials"}]

    updates: list[dict[str, Any]] = []
    working_type = settings.get("working_type", "MARK_PRICE")
    market_close_guard = read_json(market_close_guard_path(), {})
    market_close_cooldown = int(cfg.get("market_close_cooldown_seconds") or 180)
    rejected_recovery_state = read_json(rejected_algo_recovery_state_path(), {})
    rejected_recovery_max_age_seconds = int(cfg.get("rejected_algo_recovery_max_age_seconds") or 43200)
    cancel_old_stop_after_verified_update = bool(cfg.get("cancel_old_stop_after_verified_update"))
    tp2_capture_cfg = cfg.get("tp2_capture") if isinstance(cfg.get("tp2_capture"), dict) else {}
    tp2_capture_enabled = bool(tp2_capture_cfg.get("enabled"))
    updated_symbols: set[str] = set()
    for row in mirrored:
        profit_lock = row.get("profit_lock") if isinstance(row.get("profit_lock"), dict) else {}
        symbol = str(row.get("symbol") or "").upper()
        if symbol in updated_symbols:
            continue
        updated_symbols.add(symbol)
        from successor_management_hold_v1 import management_hold
        hold=management_hold(settings,row,ROOT/'runtime')
        if hold is not None:
            updates.append(dict(event_type='profit_lock.management_held',symbol=symbol,
                ok=False,applied=False,management_hold=hold,reason=hold['reason']))
            continue
        side = str(row.get("side") or "").lower()
        mark = dec(row.get("markPrice"), "0")
        quantity = abs(dec(row.get("positionAmt"), "0"))
        current_stop = dec(row.get("current_stop"), "0")
        lifecycle = row.get("lifecycle") if isinstance(row.get("lifecycle"), dict) else {}
        if tp2_capture_enabled and bool(lifecycle.get("tp2_hit")):
            tick = (tick_by_symbol.get(symbol) or {}).get("tick_size", Decimal("0"))
            live_before = live_position_context(client, symbol, side)
            if not live_before.get("ok"):
                updates.append({
                    "event_type": "profit_lock.tp2_capture_skipped",
                    "created_at": utc_now(),
                    "symbol": symbol,
                    "reason": live_before.get("reason") or "live_position_not_open",
                    "side": side,
                    "mark": str(mark),
                    "tp2_hit": True,
                    "live_position": live_before,
                    "ok": bool(live_before.get("reason") == "position_closed_before_stop_update"),
                    "applied": False,
                })
                continue

            quantity = abs(dec(live_before.get("quantity"), str(quantity)))
            live_mark = dec(live_before.get("markPrice"), "0")
            if live_mark > 0:
                mark = live_mark
            close_request = {
                "symbol": symbol,
                "side": "SELL" if side == "long" else "BUY",
                "type": "MARKET",
                "quantity": fmt(quantity),
                "reduceOnly": "true",
                "newClientOrderId": safe_profit_lock_client_id(
                    symbol,
                    row,
                    {"reason": "tp2_capture_market_close"},
                    mark,
                ),
            }
            recent_close = market_close_recently_submitted(market_close_guard, symbol, side, market_close_cooldown)
            if recent_close:
                updates.append({
                    "event_type": "profit_lock.tp2_capture_suppressed_recent_duplicate",
                    "created_at": utc_now(),
                    "symbol": symbol,
                    "reason": "recent_market_close_already_submitted",
                    "side": side,
                    "mark": str(mark),
                    "tp2_hit": True,
                    "request": close_request,
                    "recent_market_close": recent_close,
                    "live_position_before_submit": live_before,
                    "ok": True,
                    "applied": False,
                })
                continue

            close_submit = client.submit_order(close_request)
            remember_market_close(market_close_guard, symbol, side, "tp2_capture_market_close", close_request, close_submit)
            live_after_close = live_position_context(client, symbol, side)
            fallback = None
            if not close_submit.get("ok") and live_after_close.get("ok"):
                fallback = aggressive_reduce_only_limit_close(
                    client=client,
                    symbol=symbol,
                    side=side,
                    mark=mark,
                    quantity=quantity,
                    tick=tick,
                    client_id=safe_profit_lock_client_id(
                        symbol,
                        row,
                        {"reason": "tp2_capture_limit_close"},
                        mark,
                    ),
                    reason="tp2_capture_market_failed_limit_close",
                )
                live_after_close = live_position_context(client, symbol, side)
            closed = position_confirmed_flat(live_after_close)
            updates.append({
                "event_type": "profit_lock.tp2_capture_close",
                "created_at": utc_now(),
                "symbol": symbol,
                "reason": "tp2_hit_position_still_open",
                "side": side,
                "mark": str(mark),
                "tp2_hit": True,
                "tp2_hit_by_mark": lifecycle.get("tp2_hit_by_mark"),
                "tp2_capture_evidence": lifecycle.get("tp2_capture_evidence"),
                "live_position_before_submit": live_before,
                "request": close_request,
                "submit": close_submit,
                "fallback_limit_close": fallback,
                "live_position_after_submit": live_after_close,
                "position_closed": closed,
                "ok": bool(closed or close_submit.get("ok") or (isinstance(fallback, dict) and fallback.get("ok"))),
                "applied": bool(closed),
            })
            continue

        tick = (tick_by_symbol.get(symbol) or {}).get("tick_size", Decimal("0"))
        if not symbol or side not in {"long", "short"} or quantity <= 0:
            updates.append({"symbol": symbol, "ok": False, "reason": "invalid_stop_update_context"})
            continue

        tick = (tick_by_symbol.get(symbol) or {}).get("tick_size", Decimal("0"))
        live_for_rejected_algo = live_position_context(client, symbol, side)
        if live_for_rejected_algo.get("ok"):
            live_qty = abs(dec(live_for_rejected_algo.get("quantity"), str(quantity)))
            live_mark = dec(live_for_rejected_algo.get("markPrice"), "0")
            rejected_recovery_updates = recover_rejected_managed_algos(
                client=client,
                symbol=symbol,
                side=side,
                mark=live_mark if live_mark > 0 else mark,
                quantity=live_qty if live_qty > 0 else quantity,
                tick=tick,
                plan_hash=str(row.get("plan_hash") or ""),
                live_position=live_for_rejected_algo,
                recovery_state=rejected_recovery_state,
                max_age_seconds=rejected_recovery_max_age_seconds,
            )
            if rejected_recovery_updates:
                updates.extend(rejected_recovery_updates)
                atomic_write(rejected_algo_recovery_state_path(), rejected_recovery_state)
                if any(item.get("applied") for item in rejected_recovery_updates):
                    continue

        live_before = live_position_context(client, symbol, side)
        if not live_before.get("ok"):
            updates.append({
                "event_type": "profit_lock.stop_update_skipped",
                "created_at": utc_now(),
                "symbol": symbol,
                "reason": live_before.get("reason"),
                "old_stop": str(current_stop),
                "target_stop": None,
                "recommendation": None,
                "live_position": live_before,
                "ok": False,
                "applied": False,
            })
            continue

        quantity = abs(dec(live_before.get("quantity"), str(quantity)))
        live_mark = dec(live_before.get("markPrice"), "0")
        if live_mark > 0:
            mark = live_mark

        pending_handled = False
        if (row.get('plan_meta') or {}).get('engine') == 'cpc_successor_entry_v2':
            try:
                recovered = recover_successor_stop_move(settings, row, client)
                if recovered is not None:
                    pending_handled = True
                    updates.append(recovered)
            except (ValueError, KeyError, TypeError, ArithmeticError, OSError, sqlite3.Error) as exc:
                pending_handled = True
                updates.append({'event_type': 'profit_lock.stop_move_recovery', 'symbol': symbol,
                    'ok': False, 'applied': False, 'reason': type(exc).__name__,
                    'recovery_status': 'PENDING_UNRESOLVED_KEEP_EXISTING_STOP', 'exchange_posts': 0})

        plan_meta = row.get("plan_meta") if isinstance(row.get("plan_meta"), dict) else {}
        llm_guard = row.get("llm_invalidation_guard") if isinstance(row.get("llm_invalidation_guard"), dict) else {}
        if llm_guard.get("active"):
            close_context = {
                "reason": "llm_invalidation_guard_market_close",
                "guard_reason": llm_guard.get("reason"),
                "current_r": llm_guard.get("current_r"),
                "level": llm_guard.get("level"),
            }
            close_request = {
                "symbol": symbol,
                "side": "SELL" if side == "long" else "BUY",
                "type": "MARKET",
                "quantity": fmt(quantity),
                "reduceOnly": "true",
                "newClientOrderId": safe_profit_lock_client_id(symbol, row, close_context, mark),
            }
            recent_close = market_close_recently_submitted(market_close_guard, symbol, side, market_close_cooldown)
            if recent_close:
                updates.append({
                    "event_type": "profit_lock.llm_invalidation_guard_suppressed_recent_duplicate",
                    "created_at": utc_now(),
                    "symbol": symbol,
                    "reason": "recent_market_close_already_submitted",
                    "side": side,
                    "mark": str(mark),
                    "llm_invalidation_guard": llm_guard,
                    "request": close_request,
                    "recent_market_close": recent_close,
                    "live_position_before_submit": live_before,
                    "ok": True,
                    "applied": False,
                })
                continue
            close_submit = client.submit_order(close_request)
            remember_market_close(market_close_guard, symbol, side, "llm_invalidation_guard_market_close", close_request, close_submit)
            live_after_close = live_position_context(client, symbol, side)
            fallback = None
            if not close_submit.get("ok") and live_after_close.get("ok"):
                fallback = aggressive_reduce_only_limit_close(
                    client=client,
                    symbol=symbol,
                    side=side,
                    mark=mark,
                    quantity=quantity,
                    tick=tick,
                    client_id=safe_profit_lock_client_id(symbol, row, {"reason": "llm_invalidation_guard_limit_close"}, mark),
                    reason="market_close_failed_llm_invalidation_guard_limit_close",
                )
                live_after_close = live_position_context(client, symbol, side)
            closed = position_confirmed_flat(live_after_close)
            updates.append({
                "event_type": "profit_lock.llm_invalidation_guard_close",
                "created_at": utc_now(),
                "symbol": symbol,
                "reason": llm_guard.get("reason") or "llm_invalidation_guard",
                "side": side,
                "mark": str(mark),
                "current_stop": str(current_stop),
                "llm_invalidation_guard": llm_guard,
                "plan_meta": {
                    "timeframe": plan_meta.get("timeframe"),
                    "source_layer": plan_meta.get("source_layer"),
                    "execution_identity": plan_meta.get("execution_identity"),
                    "reason": plan_meta.get("reason"),
                    "invalidation": plan_meta.get("invalidation"),
                },
                "live_position_before_submit": live_before,
                "request": close_request,
                "submit": close_submit,
                "fallback_limit_close": fallback,
                "live_position_after_submit": live_after_close,
                "position_closed": closed,
                "ok": bool(closed or close_submit.get("ok") or (isinstance(fallback, dict) and fallback.get("ok"))),
                "applied": bool(closed),
            })
            continue

        effective_stop = dec(row.get("effective_stop_breach") or row.get("planned_stop") or current_stop, str(current_stop))
        # Conditional stops are submitted with MARK_PRICE working type. Do not
        # use the closeable bid/ask guard here; that can front-run a healthy
        # mark-price stop and force an unnecessary reduce-only market close.
        stop_check_price = mark
        if current_stop > 0 and target_stop_already_breached(side, effective_stop, stop_check_price):
            stop_context = {"reason": "failed_active_stop_trigger_market_close", "effective_stop_breach": str(effective_stop)}
            close_request = {
                "symbol": symbol,
                "side": "SELL" if side == "long" else "BUY",
                "type": "MARKET",
                "quantity": fmt(quantity),
                "reduceOnly": "true",
                "newClientOrderId": safe_profit_lock_client_id(symbol, row, stop_context, current_stop),
            }
            recent_close = market_close_recently_submitted(market_close_guard, symbol, side, market_close_cooldown)
            if recent_close:
                updates.append({
                    "event_type": "profit_lock.market_close_suppressed_recent_duplicate",
                    "created_at": utc_now(),
                    "symbol": symbol,
                    "reason": "recent_market_close_already_submitted",
                    "old_stop": str(current_stop),
                    "mark": str(mark),
                    "side": side,
                    "request": close_request,
                    "recent_market_close": recent_close,
                    "live_position_before_submit": live_before,
                    "ok": True,
                    "applied": False,
                })
                continue
            close_submit = client.submit_order(close_request)
            remember_market_close(market_close_guard, symbol, side, "failed_active_stop_trigger_market_close", close_request, close_submit)
            live_after_close = live_position_context(client, symbol, side)
            fallback = None
            if not close_submit.get("ok") and live_after_close.get("ok"):
                fallback = aggressive_reduce_only_limit_close(
                    client=client,
                    symbol=symbol,
                    side=side,
                    mark=mark,
                    quantity=quantity,
                    tick=tick,
                    client_id=safe_profit_lock_client_id(symbol, row, {"reason": "failed_active_stop_trigger_limit_close"}, current_stop),
                    reason="market_close_failed_active_stop_trigger_limit_close",
                )
                live_after_close = live_position_context(client, symbol, side)
            closed = position_confirmed_flat(live_after_close)
            updates.append({
                "event_type": "profit_lock.failed_active_stop_trigger_close",
                "created_at": utc_now(),
                "symbol": symbol,
                "reason": "active_stop_trigger_breached_but_position_still_open",
                "old_stop": str(current_stop),
                "effective_stop_breach": str(effective_stop),
                "stop_check_price": str(stop_check_price),
                "stop_check_source": "mark_price",
                "mark": str(mark),
                "side": side,
                "live_position_before_submit": live_before,
                "request": close_request,
                "submit": close_submit,
                "fallback_limit_close": fallback,
                "live_position_after_submit": live_after_close,
                "position_closed": closed,
                "ok": bool(closed or close_submit.get("ok") or (isinstance(fallback, dict) and fallback.get("ok"))),
                "applied": bool(closed),
            })
            continue

        recommendation = profit_lock.get("recommended_stop_update") if isinstance(profit_lock.get("recommended_stop_update"), dict) else None
        if not recommendation:
            continue
        raw_stop = dec(recommendation.get("new_stop"), "0")
        new_stop = round_price(raw_stop, tick, "up" if side == "long" else "down")
        if new_stop <= 0:
            updates.append({"symbol": symbol, "ok": False, "reason": "invalid_stop_update_context"})
            continue

        if recommendation.get("emergency_close") or target_stop_already_breached(side, new_stop, mark):
            close_request = {
                "symbol": symbol,
                "side": "SELL" if side == "long" else "BUY",
                "type": "MARKET",
                "quantity": fmt(quantity),
                "reduceOnly": "true",
                "newClientOrderId": safe_profit_lock_client_id(symbol, row, {**recommendation, "reason": "loss_stop_lock_emergency_close"}, new_stop),
            }
            recent_close = market_close_recently_submitted(market_close_guard, symbol, side, market_close_cooldown)
            if recent_close:
                updates.append({
                    "event_type": "profit_lock.market_close_suppressed_recent_duplicate",
                    "created_at": utc_now(),
                    "symbol": symbol,
                    "reason": "recent_market_close_already_submitted",
                    "old_stop": str(current_stop),
                    "target_stop": fmt(new_stop),
                    "mark": str(mark),
                    "side": side,
                    "request": close_request,
                    "recent_market_close": recent_close,
                    "live_position_before_submit": live_before,
                    "ok": True,
                    "applied": False,
                })
                continue
            close_submit = client.submit_order(close_request)
            remember_market_close(market_close_guard, symbol, side, "loss_stop_lock_emergency_close", close_request, close_submit)
            fallback = None
            if not close_submit.get("ok"):
                fallback = aggressive_reduce_only_limit_close(
                    client=client,
                    symbol=symbol,
                    side=side,
                    mark=mark,
                    quantity=quantity,
                    tick=tick,
                    client_id=safe_profit_lock_client_id(symbol, row, {**recommendation, "reason": "loss_stop_lock_emergency_limit_close"}, new_stop),
                    reason="market_close_failed_emergency_limit_close",
                )
            updates.append({
                "event_type": "profit_lock.emergency_close",
                "created_at": utc_now(),
                "symbol": symbol,
                "reason": "loss_stop_lock_emergency_close",
                "old_stop": str(current_stop),
                "target_stop": fmt(new_stop),
                "mark": str(mark),
                "live_position_before_submit": live_before,
                "request": close_request,
                "submit": close_submit,
                "fallback_limit_close": fallback,
                "ok": bool(close_submit.get("ok") or (isinstance(fallback, dict) and fallback.get("ok"))),
            })
            continue
        if not stop_improves(side, new_stop, current_stop, mark, max(tick, Decimal("0"))):
            updates.append({"symbol": symbol, "ok": False, "reason": "rounded_stop_no_longer_improves", "new_stop": str(new_stop), "current_stop": str(current_stop)})
            continue

        if pending_handled:
            # Existing safety-close branches above remain available. Do not
            # create another stop from the stale row after recovery this cycle.
            continue

        client_id = safe_profit_lock_client_id(symbol, row, recommendation, new_stop)
        request = {
            "symbol": symbol,
            "side": "SELL" if side == "long" else "BUY",
            "type": "STOP_MARKET",
            "triggerPrice": fmt(new_stop),
            "workingType": working_type,
            "clientAlgoId": client_id,
            "positionSide": "BOTH",
            "quantity": fmt(quantity),
            "reduceOnly": "true",
        }
        successor_move = (row.get('plan_meta') or {}).get('engine') == 'cpc_successor_entry_v2'
        if successor_move:
            from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
            from execution_layer_v4.src.successor_stop_moves_v2 import submit_once
            meta = row['plan_meta']
            try:
                if not successor_stop_ledger_path(settings).is_file():
                    raise ValueError('existing_successor_owner_database_required')
                client_id, submit, verification = submit_once(client,
                    SuccessorReservations(successor_stop_ledger_path(settings)),
                    candidate_id=meta['candidate_id'], entry_order_id=meta['entry_order_id'],
                    request=request, position=live_before['row'])
            except (ValueError, KeyError, TypeError, ArithmeticError, OSError, sqlite3.Error) as exc:
                updates.append({'event_type': 'profit_lock.stop_update', 'symbol': symbol,
                    'ok': False, 'applied': False, 'reason': type(exc).__name__,
                    'recovery_status': 'PENDING_UNRESOLVED_KEEP_EXISTING_STOP'})
                continue
        else:
            submit = client.submit_algo_order(request)
            verification = verify_stop_update(client, symbol, side, new_stop, tick, client_id)
        live_after = live_position_context(client, symbol, side)
        retry_submit = None
        retry_verification = None
        if (
            not successor_move
            and not verification.get("ok")
            and not submit.get("ok")
            and is_retryable_binance_busy(submit)
            and live_after.get("ok")
        ):
            retry_attempts: list[dict[str, Any]] = []
            for retry_idx, delay in enumerate((0.75, 1.5), start=1):
                time.sleep(delay)
                retry_submit = client.submit_algo_order(request)
                retry_verification = verify_stop_update(client, symbol, side, new_stop, tick, client_id)
                live_after = live_position_context(client, symbol, side)
                retry_attempts.append({
                    "attempt": retry_idx,
                    "delay_seconds": delay,
                    "submit": retry_submit,
                    "verification": retry_verification,
                    "live_position_after_retry": live_after,
                })
                if retry_verification.get("ok") or not is_retryable_binance_busy(retry_submit) or not live_after.get("ok"):
                    break
            retry_submit = {"attempts": retry_attempts}
        old_order = row.get("current_stop_order") if isinstance(row.get("current_stop_order"), dict) else {}
        cancel = None
        verified = bool(verification.get("ok") or (isinstance(retry_verification, dict) and retry_verification.get("ok")))
        cancel_old_skipped_reason = None
        ownership_error = None
        meta=row.get('plan_meta') or {}
        if verified and meta.get('engine')=='cpc_successor_entry_v2' and not successor_move:
            try:
                exact=verification if verification.get('ok') else retry_verification
                persist_successor_profit_lock_stop(settings,row,exact,client_id)
            except (ValueError,KeyError,TypeError,ArithmeticError,OSError,sqlite3.Error) as exc:
                ownership_error=str(exc)[:160]
                cancel_old_skipped_reason='new_stop_ownership_not_persisted_keep_existing_stop'
        if verified and ownership_error is None and old_order.get("algoId") and cancel_old_stop_after_verified_update:
            cancel = client.cancel_algo_order(symbol, algo_id=int(old_order["algoId"]))
        elif verified and ownership_error is None and old_order.get("algoId"):
            cancel_old_skipped_reason = "kept_existing_stop_until_profit_lock_stop_trigger_reliability_is_proven"
        cancel_ok = cancel is None or bool(cancel.get("ok"))
        updates.append({
            "event_type": "profit_lock.stop_update",
            "created_at": utc_now(),
            "symbol": symbol,
            "reason": recommendation.get("reason"),
            "old_stop": str(current_stop),
            "new_stop": fmt(new_stop),
            "clientAlgoId": client_id,
            "submit": submit,
            "verification": verification,
            "live_position_before_submit": live_before,
            "live_position_after_submit": live_after,
            "retry_submit": retry_submit,
            "retry_verification": retry_verification,
            "cancel_old": cancel,
            "cancel_old_skipped_reason": cancel_old_skipped_reason,
            "ownership_error": ownership_error,
            "verified": verified,
            "applied": bool(verified and cancel_ok and ownership_error is None),
            "ok": bool(verified and cancel_ok and ownership_error is None),
        })
    return updates


def update_peak_tracking(mirrored: list[dict[str, Any]], runtime: Path) -> dict[str, Any]:
    """Persist observed MFE/MAE telemetry without changing exit behavior."""
    path = runtime / "profit_lock_peaks.json"
    doc = read_json(path, {})
    peaks = doc.get("peaks") if isinstance(doc.get("peaks"), dict) else {}
    now = utc_now()
    seen = 0
    for row in mirrored:
        if row.get("status") != "mirrored":
            continue
        ident = str((row.get("plan_meta") or {}).get("execution_identity") or "")
        if not ident:
            ident = f"{row.get('symbol')}|{row.get('side')}"
        life = row.get("lifecycle") or {}
        try:
            cur_r = float(life.get("current_r") or 0.0)
        except (TypeError, ValueError):
            continue
        try:
            cur_pnl = float(life.get("unrealized_pnl_usdt_calc") or 0.0)
        except (TypeError, ValueError):
            cur_pnl = 0.0
        item = peaks.get(ident)
        if not isinstance(item, dict):
            item = {
                "symbol": row.get("symbol"),
                "side": row.get("side"),
                "first_seen_at": now,
                "peak_r": cur_r,
                "peak_pnl_usdt": cur_pnl,
                "peak_at": now,
                "mae_r": min(cur_r, 0.0),
                "mae_pnl_usdt": min(cur_pnl, 0.0),
                "mae_at": now,
                "mae_tracking_started_at": now,
                "observation_count": 0,
            }
        if item.get("mae_r") is None or float(item.get("mae_r")) > 0:
            item["mae_r"] = min(cur_r, 0.0)
            item["mae_pnl_usdt"] = min(cur_pnl, 0.0)
            item["mae_at"] = now
            item["mae_tracking_started_at"] = now
        if cur_r > float(item.get("peak_r") or float("-inf")):
            item["peak_r"] = cur_r
            item["peak_pnl_usdt"] = cur_pnl
            item["peak_at"] = now
        if cur_r < float(item.get("mae_r")):
            item["mae_r"] = cur_r
            item["mae_pnl_usdt"] = cur_pnl
            item["mae_at"] = now
        trail_shadow = ((row.get("profit_lock") or {}).get("strategy_trail_shadow") or {})
        effective_peak = trail_shadow.get("effective_peak_price")
        if effective_peak is not None:
            item["effective_peak_price"] = effective_peak
            item["effective_peak_r"] = trail_shadow.get("peak_r")
            item["bar_peak_price"] = trail_shadow.get("bar_peak_price")
            item["peak_source"] = (
                "closed_collector_bar_plus_mark"
                if trail_shadow.get("bar_peak_price")
                else "mark_observation"
            )
            item["peak_event_time"] = now
        item["observation_count"] = int(item.get("observation_count") or 0) + 1
        item["last_seen_at"] = now
        peaks[ident] = item
        seen += 1

    def _fresh(value: dict[str, Any]) -> bool:
        try:
            last = datetime.fromisoformat(str(value.get("last_seen_at")).replace("Z", "+00:00"))
            return (datetime.now(timezone.utc) - last).total_seconds() < 7 * 86400
        except Exception:
            return True

    peaks = {key: value for key, value in peaks.items() if _fresh(value)}
    atomic_write(path, {"updated_at": now, "version": "profit_lock_excursions_v3", "peaks": peaks})
    return {"ok": True, "tracked": seen, "total": len(peaks)}


def management_position_response(snapshot, symbol):
    """Select exactly one one-way position; never borrow another symbol/side."""
    if not snapshot.get('ok'):
        return snapshot
    data = snapshot.get('data')
    if (not isinstance(data, list) or len(data) > 2048
            or any(not isinstance(item, dict) or not isinstance(item.get('symbol'), str)
                   for item in data)):
        return {'ok': False, 'http_status': snapshot.get('http_status'),
                'error': {'code': 'INVALID_POSITION_SNAPSHOT'}}
    matches = [item for item in data if item['symbol'] == symbol]
    if len(matches) > 1 or any(item.get('positionSide', 'BOTH') != 'BOTH' for item in matches):
        return {'ok': False, 'http_status': snapshot.get('http_status'),
                'error': {'code': 'AMBIGUOUS_POSITION_SNAPSHOT'}}
    return {'ok': True, 'http_status': snapshot.get('http_status'), 'data': matches}


def prepare_management_rows(settings, rows, tick_by_symbol, *, refresh_owned_protection=False):
    """Current authenticated GETs outside the write lock; never send an order.

    One authenticated account position snapshot plus per-symbol algo history;
    only actionable rows enter the unchanged fresh apply/verify chain.
    Rejected history is conservative: any rejected row still enters legacy
    ownership/recovery checks, not an unverified close here.
    """
    client = BinanceClient(settings)
    prepared, actionable, errors = [], [], []
    cfg = settings.get('profit_lock_mirror') or {}
    owners = {}
    if refresh_owned_protection:
        from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
        owners = {r['candidate_id']:r for r in SuccessorReservations(successor_stop_ledger_path(settings)).active()
                  if r.get('state') == 'FILLED'}
    snapshot = client.position_risk() if rows else {'ok': True, 'data': []}
    def prepare_one(original):
        row = copy.deepcopy(original)
        plan = row.get('plan_snapshot') or row.get('source_plan') or row.get('plan') or {}
        symbol = str(plan.get('symbol') or row.get('symbol') or '').upper()
        position = row.get('position') if isinstance(row.get('position'), dict) else row
        side = side_from_amt(dec(position.get('positionAmt'), '0'))
        if not symbol or side not in {'long', 'short'}:
            return None, False, None
        live = live_position_context(client, symbol, side,
            response=management_position_response(snapshot, symbol))
        if not live.get('ok'):
            # A successfully read closed sibling is an ordinary lifecycle race,
            # not an API outage. It has no action; healthy siblings can proceed.
            if position_confirmed_flat(live):
                return None, False, None
            error = live.get('error')
            return None, False, {'symbol': symbol, 'reason': live.get('reason'),
                'http_status': (live.get('response') or {}).get('http_status'),
                'exchange_code': error.get('code') if isinstance(error, dict) else None}
        history = client.all_algo_orders(symbol, 100)
        if not history.get('ok'):
            return None, False, {'symbol': symbol, 'reason': 'rejected_history_read_incomplete'}
        # Keep plan/protection ownership, replace only authenticated position data.
        row['position'] = dict(position, **live['row'])
        if refresh_owned_protection and plan.get('engine') == 'cpc_successor_entry_v2':
            from execution_layer_v4.src.successor_management_steps_v2 import refresh_owned_stop
            try:
                row = refresh_owned_stop(sys.modules[__name__], row, history,
                    owners[plan['candidate_id']], live['row'])
            except (ValueError, KeyError, TypeError, ArithmeticError):
                return None, False, {'symbol': symbol, 'reason': 'post_action_owned_stop_not_verified'}
        tick = (tick_by_symbol.get(symbol) or {}).get('tick_size', Decimal('0'))
        mirror = mirror_row(row, tick, settings)
        if mirror.get('status') != 'mirrored':
            return None, False, {'symbol': symbol, 'reason': 'invalid_mirror_context'}
        profit = mirror.get('profit_lock') or {}
        life = mirror.get('lifecycle') or {}
        from execution_layer_v4.src.successor_stop_moves_v2 import read_pending
        try:
            pending = read_pending(successor_stop_ledger_path(settings), mirror.get('plan_meta') or {})
        except (ValueError, KeyError, TypeError, ArithmeticError, OSError, sqlite3.Error):
            return None, False, {'symbol': symbol, 'reason': 'pending_stop_move_read_incomplete'}
        rejected = any(str(item.get('algoStatus') or item.get('status') or '').upper() == 'REJECTED'
                       for item in response_rows(history))
        if (mirror.get('plan_meta') or {}).get('engine') == 'cpc_successor_entry_v2':
            mirror['management_legacy_required'] = rejected
        breached = target_stop_already_breached(side,
            dec(mirror.get('effective_stop_breach'), '0'), dec(mirror.get('markPrice'), '0'))
        needs_write = bool(pending or profit.get('recommended_stop_update') or rejected or breached
                or (mirror.get('llm_invalidation_guard') or {}).get('active')
                or ((cfg.get('tp2_capture') or {}).get('enabled') and life.get('tp2_hit')))
        return mirror, needs_write, None
    # Bounded GET-only history workers, deterministic row order. Ten supported
    # positions use 11 reads, not 20; no per-position account snapshot skew.
    with ThreadPoolExecutor(max_workers=4, thread_name_prefix='profit-lock-read') as pool:
        for mirror, needs_write, error in pool.map(prepare_one, rows):
            if error:
                errors.append(error)
            if mirror is not None:
                prepared.append(mirror)
                if needs_write:
                    actionable.append(mirror)
    return prepared, actionable, errors


def management_write_admitted(now_seconds, budget_seconds=60):
    phase = int(now_seconds) % 300
    return phase >= 20 and phase + budget_seconds < 280


def apply_prepared_management(settings, actionable, tick_by_symbol, errors):
    """Caller holds the SAME V4 lock and a checked read epoch.

    Keep the original write corridor and 60s execution budget. Read-only
    evaluations no longer inherit that budget admission blackout. A deferred
    action is explicitly visible; a fresh report is not proof of a stop write.
    """
    if errors:
        return [], 'PRIVATE_READ_INCOMPLETE'
    cfg = settings.get('profit_lock_mirror') or {}
    if not settings.get('apply_stop_update_enabled') or not cfg.get('apply_stop_update'):
        return [], 'WRITES_DISABLED'
    if not actionable:
        return [], 'NO_ACTION_REQUIRED'
    if not management_write_admitted(time.time()):
        return [], 'DEFERRED_CLOSE_CORRIDOR'
    # Same default terminating alarm as the previous timeout 60s shell stage;
    # no new concurrent writer or longer operation can escape the corridor.
    old = signal.setitimer(signal.ITIMER_REAL, 60)
    try:
        return apply_recommended_stop_updates(settings, actionable, tick_by_symbol), 'APPLY_CHAIN_EXECUTED'
    finally:
        signal.setitimer(signal.ITIMER_REAL, *old)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--settings", default=str(ROOT / "config" / "settings.json"))
    parser.add_argument("--input")
    parser.add_argument("--output")
    parser.add_argument("--read-outside-write-lock", action="store_true")
    args = parser.parse_args()

    settings = read_json(Path(args.settings), {})
    cfg = settings.get("profit_lock_mirror") or {}
    rows: list[dict[str, Any]] = []
    sources: list[str] = []
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")

    lifecycle_ok, lifecycle_reasons, lifecycle = lifecycle_allows_exchange_writes(runtime)
    if not lifecycle_ok:
        if args.read_outside_write_lock:
            # Do not replace a newer good projection without a captured epoch.
            print(json.dumps({'status': 'LIFECYCLE_INCOMPLETE_NO_PUBLICATION', 'reasons': lifecycle_reasons}))
            return 75
        report = {
            "updated_at": utc_now(),
            "version": "execution_v4_profit_lock_mirror_v1",
            "mode": cfg.get("mode", "mirror_only"),
            "apply_stop_update": bool(settings.get("apply_stop_update_enabled")),
            "status": "prepared_blocked",
            "reason": "lifecycle_not_complete_for_exchange_write",
            "reasons": lifecycle_reasons,
            "lifecycle_updated_at": lifecycle.get("updated_at") if isinstance(lifecycle, dict) else None,
            "input_count": 0,
            "mirrored_count": 0,
            "recommended_count": 0,
            "stop_update_count": 0,
            "stop_updates": [],
            "positions": [],
        }
        output = Path(args.output or cfg.get("output_path") or runtime / "profit_lock_mirror.json")
        report_path = Path(cfg.get("report_path") or ROOT / "reports" / "latest_profit_lock_mirror.json")
        atomic_write(output, report)
        atomic_write(report_path, report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2

    paths = [Path(args.input)] if args.input else configured_state_paths(settings)
    for path in paths:
        if not args.input and path.name == "state.json":
            continue
        payload = read_json(path, None)
        path_rows = extract_rows(payload)
        if path_rows:
            rows.extend(path_rows)
            sources.append(str(path))

    tick_by_symbol = load_symbol_rules(settings)
    epoch = None
    errors = []
    actionable = []
    if args.read_outside_write_lock:
        from execution_layer_v4.src.lifecycle_publication_guard import ReadEpoch
        activation = ROOT / 'config/successor_demo_activation_v2.json'
        if read_json(activation, {}).get('execution_authority') != 'V4_DEMO_SUCCESSOR_V2':
            raise ValueError('deferred_profit_lock_requires_current_successor_owner')
        output = Path(args.output or cfg.get('output_path') or runtime / 'profit_lock_mirror.json')
        epoch = ReadEpoch([Path(args.settings), activation, runtime / 'lifecycle_reconcile.json',
            runtime / 'order_intents.jsonl', runtime / 'manual_stop_overrides.json',
            runtime / 'market_close_guard.json', runtime / 'rejected_algo_recovery_state.json',
            runtime / 'profit_lock_peaks.json', output, *paths],
            runtime / 'successor_reservations_v2.sqlite3')
        # Input files were read before epoch capture: compare contents, not only
        # metadata, so a concurrent lifecycle publication cannot bless old rows.
        current_rows = []
        for path in paths:
            if not args.input and path.name == 'state.json':
                continue
            current_rows.extend(extract_rows(read_json(path, None)))
        if (current_rows != rows or read_json(Path(args.settings), {}) != settings
                or read_json(runtime / 'lifecycle_reconcile.json', {}) != lifecycle):
            epoch.close()
            return 75
        try:
            mirrored, actionable, errors = prepare_management_rows(settings, rows, tick_by_symbol)
        except BaseException:
            epoch.close()
            raise
    else:
        mirrored = [
            mirror_row(
                row,
                (tick_by_symbol.get(str(((row.get("plan_snapshot") or row.get("source_plan") or row.get("plan") or row).get("symbol") or "")).upper()) or {}).get("tick_size", Decimal("0")),
                settings,
            )
            for row in rows
        ]
    try:
        if epoch is not None:
            from execution_layer_v4.src.successor_management_steps_v2 import eligible, run_steps
            if eligible(sys.modules[__name__], settings, actionable, errors):
                # Verify the original read once, then RELEASE the lock. Each
                # normal stop owns a separate short checked section below.
                with epoch.publish():
                    pass
                expected_sources = dict(epoch.paths)
                epoch.close(); epoch = None
                event_path = Path(cfg.get('event_log_path') or runtime/'profit_lock_events.jsonl')
                updates = run_steps(sys.modules[__name__], settings, actionable, tick_by_symbol,
                    expected_sources, runtime/'successor_reservations_v2.sqlite3', event_path)
                return publish_after_bounded_steps(settings, cfg, args, paths, sources, runtime,
                    tick_by_symbol, expected_sources, updates)
        with epoch.publish() if epoch else nullcontext():
            return publish_management(settings, cfg, args, rows, sources, runtime,
                mirrored, actionable, errors, tick_by_symbol, bool(epoch))
    except ValueError as exc:
        from execution_layer_v4.src.lifecycle_publication_guard import SnapshotSuperseded
        if not isinstance(exc, SnapshotSuperseded):
            raise
        print(json.dumps({'status': 'READ_SNAPSHOT_SUPERSEDED_NO_PUBLICATION', 'reason': str(exc)}))
        return 75
    finally:
        if epoch:
            epoch.close()


def publish_after_bounded_steps(settings, cfg, args, paths, sources, runtime, ticks, source_paths, updates):
    """Refresh display data outside the lock after potentially several actions.

    Do not stamp old position/mark data as current. A failed refresh never erases
    action audit events or the durable pending/observed stop ownership.
    """
    from execution_layer_v4.src.lifecycle_publication_guard import ReadEpoch, SnapshotSuperseded
    fresh = ReadEpoch(source_paths, runtime/'successor_reservations_v2.sqlite3')
    try:
        if read_json(Path(args.settings), {}) != settings:
            raise SnapshotSuperseded('settings_changed_after_stop_steps')
        complete, reasons, _ = lifecycle_allows_exchange_writes(runtime)
        if not complete:
            raise SnapshotSuperseded('lifecycle_incomplete_after_stop_steps')
        rows = []
        for path in paths:
            if not args.input and path.name == 'state.json': continue
            rows.extend(extract_rows(read_json(path, None)))
        mirrored, actionable, errors = prepare_management_rows(settings, rows, ticks, refresh_owned_protection=True)
        with fresh.publish():
            return publish_management(settings, cfg, args, rows, sources, runtime,
                mirrored, actionable, errors, ticks, True,
                supplied_actions=(updates, 'BOUNDED_STOP_STEPS'), events_already_written=True)
    finally:
        fresh.close()


def publish_management(settings, cfg, args, rows, sources, runtime,
                       mirrored, actionable, errors, tick_by_symbol, deferred,
                       supplied_actions=None, events_already_written=False):
    """Publish and apply under caller-owned lock; all price/ownership writes unchanged."""
    try:
        peak_tracking = update_peak_tracking(mirrored, runtime)
    except Exception as exc:
        peak_tracking = {"ok": False, "error": str(exc)}
        print(f"peak_tracking_error: {exc}", file=sys.stderr)
    if supplied_actions is not None:
        stop_updates, write_status = supplied_actions
    elif deferred:
        stop_updates, write_status = apply_prepared_management(settings, actionable, tick_by_symbol, errors)
    else:
        stop_updates = apply_recommended_stop_updates(settings, mirrored, tick_by_symbol)
        write_status = 'LEGACY_CALLER_OWNED_APPLY'
    report = {
        "updated_at": utc_now(),
        "version": "execution_v4_profit_lock_mirror_v1",
        "mode": "apply_stop_update" if stop_updates else "mirror_only",
        "apply_stop_update": bool(settings.get("apply_stop_update_enabled") and cfg.get("apply_stop_update")),
        "event_log_path": str(Path(cfg.get("event_log_path") or runtime / "profit_lock_events.jsonl")),
        "sources": sources,
        "input_count": len(rows),
        "mirrored_count": sum(1 for row in mirrored if row.get("status") == "mirrored"),
        "recommended_count": sum(1 for row in mirrored if ((row.get("profit_lock") or {}).get("recommended_stop_update"))),
        "strategy_trail_shadow_count": sum(
            1
            for row in mirrored
            if ((row.get("profit_lock") or {}).get("strategy_trail_shadow") or {}).get("reason")
            not in {None, "not_strategy_portfolio_plan", "shadow_recommendations_disabled"}
        ),
        "strategy_trail_shadow_active_count": sum(
            1
            for row in mirrored
            if ((row.get("profit_lock") or {}).get("strategy_trail_shadow") or {}).get("active")
        ),
        "stop_update_count": len(stop_updates),
        "stop_updates": stop_updates,
        "write_status": write_status,
        "private_read_errors": errors,
        "actionable_count": len(actionable) if deferred else None,
        "publication_mode": 'VERSION_CHECKED_READ_PREPARATION' if deferred else 'CALLER_OWNED_LOCK',
        "peak_tracking": peak_tracking,
        "positions": mirrored,
    }

    output = Path(args.output or cfg.get("output_path") or runtime / "profit_lock_mirror.json")
    report_path = Path(cfg.get("report_path") or ROOT / "reports" / "latest_profit_lock_mirror.json")
    event_log_path = Path(cfg.get("event_log_path") or runtime / "profit_lock_events.jsonl")
    if not events_already_written:
        append_jsonl(event_log_path, stop_updates)
    atomic_write(output, report)
    atomic_write(report_path, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

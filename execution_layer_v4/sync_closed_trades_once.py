#!/usr/bin/env python3
from __future__ import annotations

import json
import hashlib
import sys
import time
import sqlite3
from contextlib import closing, ExitStack
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from binance_client import BinanceClient  # noqa: E402
from protection_client_ids import protection_client_id  # noqa: E402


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


def read_jsonl_tail(path: Path, limit: int = 500) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        size = path.stat().st_size
        if size == 0:
            return []
        if size < 100 * 1024:
            return read_jsonl(path, limit)
        
        lines: list[str] = []
        block_size = 1024 * 64
        with path.open("rb") as f:
            f.seek(0, 2)
            pos = f.tell()
            data = bytearray()
            newlines_found = 0
            while pos > 0 and newlines_found <= limit + 1:
                to_read = min(block_size, pos)
                pos -= to_read
                f.seek(pos, 0)
                chunk = f.read(to_read)
                data = chunk + data
                newlines_found += chunk.count(b'\n')
            
            text = data.decode("utf-8", errors="ignore")
            lines = text.splitlines()
            if len(lines) > 1 and not text.startswith('\n'):
                lines = lines[1:]
                
        target_lines = lines[-limit:]
        rows: list[dict[str, Any]] = []
        for line in target_lines:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
                if isinstance(item, dict):
                    rows.append(item)
            except Exception:
                continue
        return rows
    except Exception:
        return read_jsonl(path, limit)


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    tmp.replace(path)


def dec(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None or value == "":
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def source_label_from_plan(plan: dict[str, Any], row: dict[str, Any] | None = None) -> tuple[str, str]:
    row = row if isinstance(row, dict) else {}
    source = str(plan.get("v4_mirror_source") or row.get("v4_mirror_source") or "").lower()
    producer = str(plan.get("producer") or row.get("producer") or "").lower()
    strategy = str(plan.get("strategy_source") or row.get("strategy_source") or "").lower()
    source_layer = str(plan.get("source_layer") or row.get("source_layer") or "").lower()
    identity = str(
        plan.get("execution_identity")
        or row.get("execution_identity")
        or row.get("v4_execution_identity")
        or row.get("execution_identity_version")
        or ""
    ).lower()
    reason_blob = json.dumps(
        {
            "reason": plan.get("reason") or row.get("reason"),
            "policy_reasons": plan.get("policy_reasons") or row.get("policy_reasons"),
            "source_signal": plan.get("source_signal") or row.get("source_signal"),
            "llm_telemetry": plan.get("llm_telemetry") or row.get("llm_telemetry"),
        },
        ensure_ascii=False,
        default=str,
    ).lower()
    if (
        "llm" in source
        or "llm" in producer
        or "llm" in strategy
        or "llm" in source_layer
        or identity.startswith("llm_v4:")
        or "llm_v4" in identity
        or "llm_signal_trader" in reason_blob
        or "lab_exploration" in reason_blob
    ):
        return "LLM", source or producer or strategy or source_layer or identity or "llm_inferred"
    if "shadow" in source or "shadow" in producer or "shadow" in source_layer or "shadow" in identity:
        return "Shadow", source or producer or source_layer or identity
    return "Signal", source or producer or strategy or source_layer or "-"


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


def iso_ms(value: Any) -> str | None:
    try:
        return datetime.fromtimestamp(int(value) / 1000, timezone.utc).isoformat()
    except Exception:
        return None


def load_cpc_runtime_intents(project_root: Path) -> list[dict[str, Any]]:
    """Project CPC artifacts are durable intents but not V4 order_intents rows.

    Project them into the bounded closed-trade synchronizer so CPC fills and
    exits are not invisible in the canonical close history.
    """
    artifact_dir = project_root / "research_lab" / "runtime" / "cpc_artifacts"
    rows: list[dict[str, Any]] = []
    if not artifact_dir.is_dir():
        return rows
    for path in sorted(artifact_dir.glob("*.json")):
        artifact = read_json(path, {})
        intent = artifact.get("intent") if isinstance(artifact, dict) else None
        execution = artifact.get("execution_plan") if isinstance(artifact, dict) else None
        if not isinstance(intent, dict) or not isinstance(execution, dict):
            continue
        alpha = intent.get("alpha_plan") if isinstance(intent.get("alpha_plan"), dict) else {}
        zone = alpha.get("desired_entry_zone") if isinstance(alpha.get("desired_entry_zone"), dict) else {}
        request = execution.get("entry_request") if isinstance(execution.get("entry_request"), dict) else {}
        protection = execution.get("protection_spec") if isinstance(execution.get("protection_spec"), dict) else {}
        created_ms = intent.get("created_at_ms") or execution.get("prepared_at_ms")
        created_at = iso_ms(created_ms)
        symbol = str(intent.get("symbol") or execution.get("symbol") or "").upper()
        side = str(intent.get("side") or execution.get("side") or "").lower()
        plan_hash_value = str(execution.get("plan_hash") or "")
        if not created_at or not symbol or side not in {"long", "short"} or not plan_hash_value:
            continue
        zone_min, zone_max = dec(zone.get("min_price")), dec(zone.get("max_price"))
        original_entry = ((zone_min + zone_max) / 2
                          if zone_min > 0 and zone_max > 0 else dec(request.get("price")))
        rows.append({
            "created_at": created_at,
            "symbol": symbol,
            "side": side,
            "engine": "cpc_alpha_program_v1",
            "timeframe": "1h",
            "plan_hash": plan_hash_value,
            "source_plan": {
                "plan_hash": plan_hash_value,
                "source_layer": "research_lab/alpha_program_v1",
                "producer": "research_lab/alpha_program_v1/cpc_runtime_once.py",
                "strategy_source": "coordinated_participation_continuation_v1",
                "entry": request.get("price"),
                "original_entry": str(original_entry),
                "stop": protection.get("invalidation_price"),
                "tp1": protection.get("pre_fill_target_price"),
                "tp2": None,
                "source_signal": "cpc_trade_intent",
            },
        })
    return rows


def load_cpc_journal_close_reasons(project_root: Path) -> dict[str, dict[str, Any]]:
    """Index explicit CPC close reasons by immutable execution plan hash."""
    path = project_root / "research_lab" / "runtime" / "cpc_execution_events.jsonl"
    reasons: dict[str, dict[str, Any]] = {}
    for event in read_jsonl(path, limit=100_000):
        if event.get("state") != "CLOSED":
            continue
        payload = event.get("payload")
        identity = payload.get("identity") if isinstance(payload, dict) else None
        plan_hash_value = identity.get("plan_hash") if isinstance(identity, dict) else None
        close_reason = payload.get("close_reason") if isinstance(payload, dict) else None
        if (isinstance(plan_hash_value, str) and plan_hash_value
                and close_reason == "time_exit_24h"):
            reasons[plan_hash_value] = {
                "close_reason": close_reason,
                "closed_at_ms": payload.get("at_ms"),
                "execution_id": event.get("execution_id"),
            }
    return reasons


def apply_cpc_journal_close_reasons(
    rows: list[dict[str, Any]], reasons: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Replace generic cpcx labels only when the journal proves the reason."""
    projected = []
    for row in rows:
        normalized = dict(row)
        evidence = reasons.get(str(normalized.get("plan_hash") or ""))
        if evidence and evidence.get("close_reason") == "time_exit_24h":
            normalized["outcome"] = "time_exit_24h"
            normalized["closed_reason"] = "time_exit_24h"
            normalized["outcome_source"] = "cpc_execution_journal"
            normalized["stop_source"] = None
            normalized["exit_order_behavior"] = "time_exit_reduce_only_market"
            normalized["lifecycle_close_evidence"] = dict(evidence)
        projected.append(normalized)
    return projected


def trade_time(row: dict[str, Any]) -> int:
    try:
        return int(row.get("time") or 0)
    except Exception:
        return 0


def avg_price(trades: list[dict[str, Any]]) -> Decimal:
    qty = sum(dec(t.get("qty")) for t in trades)
    if qty <= 0:
        return Decimal("0")
    notional = sum(dec(t.get("qty")) * dec(t.get("price")) for t in trades)
    return notional / qty


def qty_sum(trades: list[dict[str, Any]]) -> Decimal:
    return sum(dec(t.get("qty")) for t in trades)


def has_realized_pnl(row: dict[str, Any]) -> bool:
    return dec(row.get("realizedPnl")) != 0


def plan_hash(row: dict[str, Any]) -> str:
    return str(row.get("plan_hash") or "")


def safe_client_algo_id(prefix: str, symbol: Any, plan_hash_value: Any) -> str:
    raw = f"{symbol}|{plan_hash_value}|{prefix}".encode("utf-8", errors="ignore")
    digest = hashlib.sha256(raw).hexdigest()[:24]
    return f"{prefix}_{digest}"


def next_intent_bounds(intents: list[dict[str, Any]]) -> dict[int, int | None]:
    indexed = [(idx, row, parse_ms(row.get("created_at"))) for idx, row in enumerate(intents)]
    out: dict[int, int | None] = {idx: None for idx, _, _ in indexed}
    by_symbol: dict[str, list[tuple[int, dict[str, Any], int]]] = {}
    for idx, row, created_ms in indexed:
        symbol = str(row.get("symbol") or "").upper()
        if symbol and created_ms:
            by_symbol.setdefault(symbol, []).append((idx, row, created_ms))
    for rows in by_symbol.values():
        rows.sort(key=lambda item: item[2])
        for pos, (idx, _row, _created_ms) in enumerate(rows[:-1]):
            out[idx] = rows[pos + 1][2]
    return out


def actual_submit_bounds(intents: list[dict[str, Any]], runtime: Path) -> dict[int, int | None]:
    """Upper bounds based on next real entry_submit_ack from a DIFFERENT plan_hash."""
    out: dict[int, int | None] = {idx: None for idx, _row in enumerate(intents)}

    events_path = runtime / "execution_quality_events.jsonl"
    if not events_path.exists():
        return out

    try:
        lines = events_path.read_text(errors="ignore").splitlines()
    except Exception:
        return out

    submit_events: list[dict[str, Any]] = []
    for line in lines:
        try:
            row = json.loads(line)
        except Exception:
            continue
        if row.get("event") != "entry_submit_ack":
            continue
        symbol = str(row.get("symbol") or "").upper()
        event_ms = parse_ms(row.get("event_at"))
        phash = str(row.get("plan_hash") or "")
        if symbol and event_ms:
            submit_events.append({
                "symbol": symbol,
                "event_ms": event_ms,
                "plan_hash": phash,
            })

    if not submit_events:
        return out

    by_symbol: dict[str, list[dict[str, Any]]] = {}
    for ev in submit_events:
        by_symbol.setdefault(ev["symbol"], []).append(ev)

    for rows in by_symbol.values():
        rows.sort(key=lambda item: item["event_ms"])

    for idx, intent in enumerate(intents):
        symbol = str(intent.get("symbol") or "").upper()
        created_ms = parse_ms(intent.get("created_at"))
        current_hash = str(intent.get("plan_hash") or "")
        if not symbol or not created_ms:
            continue

        # First find this intent's own real submit time if available.
        own_submit_ms = None
        for ev in by_symbol.get(symbol, []):
            if ev["event_ms"] >= created_ms and current_hash and ev.get("plan_hash") == current_hash:
                own_submit_ms = ev["event_ms"]
                break

        # If own submit exists, search after it. Otherwise search after created_at.
        lower_ms = own_submit_ms if own_submit_ms is not None else created_ms

        for ev in by_symbol.get(symbol, []):
            if ev["event_ms"] <= lower_ms:
                continue
            if current_hash and ev.get("plan_hash") == current_hash:
                continue
            out[idx] = ev["event_ms"]
            break

    return out


def close_outcome(plan: dict[str, Any], exit_price: Decimal, side: str) -> str:
    stop = dec(plan.get("stop"))
    tp1 = dec(plan.get("tp1"))
    tp2 = dec(plan.get("tp2"))
    if side == "long":
        if stop and exit_price <= stop:
            return "stop"
        if tp2 and exit_price >= tp2:
            return "tp2"
        if tp1 and exit_price >= tp1:
            return "tp1"
    if side == "short":
        if stop and exit_price >= stop:
            return "stop"
        if tp2 and exit_price <= tp2:
            return "tp2"
        if tp1 and exit_price <= tp1:
            return "tp1"
    return "closed"


def expected_algo_ids(symbol: str, plan_hash_value: str) -> set[str]:
    suffix = plan_hash_value[:12]
    return {
        safe_client_algo_id("v4s", symbol, plan_hash_value),
        safe_client_algo_id("v4t1", symbol, plan_hash_value),
        safe_client_algo_id("v4t2", symbol, plan_hash_value),
        f"v4stop_{symbol}_{suffix}",
        f"v4tp1_{symbol}_{suffix}",
        f"v4tp2_{symbol}_{suffix}",
        protection_client_id("v4stop", symbol, suffix),
        protection_client_id("v4tp1", symbol, suffix),
        protection_client_id("v4tp2", symbol, suffix),
    }


RESEARCH_TELEMETRY_KEYS = (
    "research_context",
    "main_research_policy_emulation",
    "experimental_research_policy_emulation",
    "main_continuation_policy_emulation",
    "experimental_continuation_policy_emulation",
    "research_policy_tags",
    "research_policy_primary",
    "research_policy_attach",
    "v4_research_policy",
    "continuation_context",
    "continuation_quality",
    "continuation_risk_flags",
    "continuation_risk_score",
    "continuation_behavior_label",
    "continuation_behavior_note",
    "entry_timing_version",
    "entry_timing_mode",
    "entry_timing_label",
    "entry_timing_reasons",
    "entry_timing_context",
    "late_entry_risk",
    "pullback_required",
    "pullback_entry_applied",
    "pullback_entry_delta",
    "pullback_entry_source",
    "overbought_oversold_reaction_risk",
    "htf_location_version",
    "htf_1h_location_mode",
    "htf_1h_location_zone",
    "htf_1h_location_score",
    "htf_1h_trade_alignment",
    "htf_1h_location_reasons",
    "htf_1h_location_context",
    "setup_model_version",
    "setup_model_mode",
    "early_formation_requires_retest",
    "exhaustion_trend_alignment",
    "setup_entry_intent",
    "setup_context_reasons",
    "quality_gate_version",
    "quality_score",
    "quality_reasons",
    "entry_style",
    "reason",
    "invalidation",
    "risk_profile",
    "llm_profile_strength_contract",
    "profile_strength_proof",
    "profile_strength_reason",
    "watch_candidate",
    "overbought_oversold_state",
    "same_direction_chase_allowed",
    "same_direction_chase_blocked_side",
    "reversal_candidate_side",
    "exhaustion_reversal_direction",
    "extreme_chase_guard_reasons",
    "reaction_risk_entry_adjustment",
    "pullback_entry_adjustment",
    "pending_entry_recheck_force",
    "v4_reentry_after_cancel",
    "llm_telemetry",
    "_v4_research_telemetry_source",
    "_v4_research_telemetry_source_updated_at",
    "_v4_research_telemetry_fields",
)


def research_telemetry_snapshot(plan: dict[str, Any]) -> dict[str, Any]:
    out = {key: plan.get(key) for key in RESEARCH_TELEMETRY_KEYS if key in plan}
    nested_llm = out.get("llm_telemetry") if isinstance(out.get("llm_telemetry"), dict) else {}
    for key in (
        "entry_style",
        "entry_timing_label",
        "reason",
        "invalidation",
        "risk_profile",
        "llm_profile_strength_contract",
        "profile_strength_proof",
        "profile_strength_reason",
        "pending_entry_recheck_force",
        "v4_reentry_after_cancel",
    ):
        if out.get(key) is None and key in nested_llm:
            out[key] = nested_llm.get(key)
    out["available"] = any(
        key in out
        for key in (
            "research_context",
            "main_research_policy_emulation",
            "research_policy_primary",
            "research_policy_tags",
            "llm_profile_strength_contract",
            "llm_telemetry",
            "entry_timing_label",
        )
    )
    out["source"] = plan.get("_v4_research_telemetry_source") or ("source_plan" if out["available"] else None)
    return out


def plan_tuple(row: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        str(row.get("symbol") or "").upper(),
        str(row.get("engine") or ""),
        str(row.get("timeframe") or ""),
        str(row.get("side") or "").lower(),
    )


def normalize_hash(value: Any) -> str:
    text = str(value or "")
    return text.split(":", 1)[1] if text.startswith("sha256:") else text


def load_shadow_research_index(settings: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str, str, str], list[dict[str, Any]]]]:
    default_path = ROOT.parent / "signal_layer" / "runtime" / "shadow_positions.json"
    path = Path(settings.get("shadow_positions_path") or default_path)
    payload = read_json(path, {})
    positions = payload.get("positions") if isinstance(payload, dict) else {}
    rows = list(positions.values()) if isinstance(positions, dict) else []
    by_hash: dict[str, dict[str, Any]] = {}
    by_tuple: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        h = normalize_hash(row.get("source_plan_hash"))
        if h:
            by_hash[h] = row
        by_tuple.setdefault(plan_tuple(row), []).append(row)
    return by_hash, by_tuple


def fallback_shadow_telemetry(
    plan: dict[str, Any],
    plan_hash_value: str,
    by_hash: dict[str, dict[str, Any]],
    by_tuple: dict[tuple[str, str, str, str], list[dict[str, Any]]],
) -> dict[str, Any] | None:
    row = by_hash.get(normalize_hash(plan_hash_value))
    method = "shadow_source_hash"
    if row is None:
        candidates = by_tuple.get(plan_tuple(plan), [])
        if not candidates:
            return None
        entry = dec(plan.get("entry"))
        row = sorted(candidates, key=lambda item: abs(dec(item.get("entry")) - entry))[0]
        method = "shadow_tuple_nearest_entry"
    telemetry = research_telemetry_snapshot(row)
    telemetry["source"] = method
    telemetry["shadow_match"] = {
        "id": row.get("id"),
        "status": row.get("status"),
        "outcome": row.get("outcome"),
        "opened_at": row.get("opened_at"),
        "updated_at": row.get("updated_at"),
        "entry": row.get("entry"),
    }
    return telemetry


def algo_trigger_time(row: dict[str, Any]) -> int:
    try:
        return int(row.get("triggerTime") or row.get("updateTime") or 0)
    except Exception:
        return 0


def is_near_price(left: Decimal, right: Decimal) -> bool:
    if left <= 0 or right <= 0:
        return False
    return abs(left - right) <= max(left, right) * Decimal("0.001")


def label_algo_row(row: dict[str, Any], plan: dict[str, Any]) -> str:
    client_id = str(row.get("clientAlgoId") or "").lower()
    order_type = str(row.get("orderType") or "").upper()
    if client_id.startswith("cpctp_"):
        return "tp1"
    if client_id.startswith("cpcsl_"):
        return "stop"
    if "v4tp2" in client_id or "v4t2" in client_id:
        return "tp2"
    if "v4tp1" in client_id or "v4t1" in client_id:
        return "tp1"
    if "v4ls" in client_id:
        return "stop_lock"
    if "v4pl" in client_id:
        trigger = dec(row.get("triggerPrice") or row.get("actualPrice"))
        be_stop = dec(plan.get("break_even_stop") or plan.get("entry"))
        return "be_stop" if is_near_price(trigger, be_stop) else "profit_lock"
    if "v4stop" in client_id or "v4s_" in client_id or "STOP" in order_type:
        return "stop"
    if "TAKE_PROFIT" in order_type:
        return "tp"
    return "closed"


def label_normal_exit_order(row: dict[str, Any] | None) -> str | None:
    if not row:
        return None
    client_id = str(row.get("clientOrderId") or row.get("origClientOrderId") or "").lower()
    order_type = str(row.get("type") or row.get("origType") or "").upper()
    if client_id.startswith("v4pl_"):
        return "profit_lock"
    if client_id.startswith("v4ls_"):
        return "stop_lock"
    if client_id.startswith("v4capclose_"):
        return "protective_market_close"
    if client_id.startswith("cpcx_"):
        return "protective_market_close"
    if client_id.startswith("v4stop_") or "STOP" in order_type:
        return "stop"
    if client_id.startswith("v4tp2_"):
        return "tp2"
    if client_id.startswith("v4tp1_"):
        return "tp1"
    return None


def is_v4pl_normal_market_exit(row: dict[str, Any] | None) -> bool:
    if not row:
        return False
    client_id = str(row.get("clientOrderId") or row.get("origClientOrderId") or "").lower()
    order_type = str(row.get("type") or row.get("origType") or "").upper()
    return client_id.startswith("v4pl_") and order_type == "MARKET"


def is_v4pl_market_outcome_order(row: dict[str, Any] | None) -> bool:
    if not row:
        return False
    client_id = str(row.get("clientOrderId") or row.get("origClientOrderId") or "").lower()
    order_type = str(row.get("type") or row.get("origType") or row.get("orderType") or "").upper()
    return client_id.startswith("v4pl_") and order_type == "MARKET"


def normalize_closed_row(row: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(row)
    telemetry = normalized.get("research_telemetry") if isinstance(normalized.get("research_telemetry"), dict) else {}
    nested_llm = normalized.get("llm_telemetry") if isinstance(normalized.get("llm_telemetry"), dict) else {}
    if not nested_llm and isinstance(telemetry.get("llm_telemetry"), dict):
        nested_llm = telemetry.get("llm_telemetry")
        normalized["llm_telemetry"] = nested_llm
    for key in (
        "entry_style",
        "entry_timing_label",
        "reason",
        "invalidation",
        "risk_profile",
        "llm_profile_strength_contract",
        "profile_strength_proof",
        "profile_strength_reason",
        "pending_entry_recheck_force",
        "v4_reentry_after_cancel",
    ):
        if normalized.get(key) is None:
            if key in telemetry:
                normalized[key] = telemetry.get(key)
            elif key in nested_llm:
                normalized[key] = nested_llm.get(key)

    if (
        str(normalized.get("outcome") or "").lower() in {"profit_lock_loss", "protective_market_loss"}
        and is_v4pl_market_outcome_order(normalized.get("outcome_order") if isinstance(normalized.get("outcome_order"), dict) else None)
        and dec(normalized.get("realized_pnl_usdt")) <= 0
    ):
        normalized["outcome"] = "stop"
        normalized["closed_reason"] = "stop"
        normalized["stop_source"] = "profit_lock_stop_market_fallback"
        normalized["exit_order_behavior"] = "profit_lock_stop_market_fallback"
        normalized["locked_price"] = None
        normalized["locked_pnl_usdt"] = None
        normalized["locked_r"] = None
    return normalized


def algo_label_rank(label: str) -> int:
    return {
        "tp2": 60,
        "profit_lock": 55,
        "stop_lock": 52,
        "be_stop": 50,
        "tp1": 45,
        "stop": 40,
        "tp": 30,
        "closed": 10,
    }.get(label, 0)


def algo_outcome(
    algo_orders: list[dict[str, Any]],
    symbol: str,
    plan_hash_value: str,
    created_ms: int,
    upper_ms: int | None,
    plan: dict[str, Any],
) -> tuple[str | None, dict[str, Any] | None]:
    suffix = plan_hash_value[:12]
    expected_ids = expected_algo_ids(symbol, plan_hash_value)
    profit_lock_prefix = f"v4pl_{symbol}_".lower()
    finished = []
    for row in algo_orders:
        client_id = str(row.get("clientAlgoId") or "")
        trigger_ms = algo_trigger_time(row)
        if trigger_ms and trigger_ms < created_ms:
            continue
        if upper_ms is not None and trigger_ms and trigger_ms >= upper_ms:
            continue
        client_id_lower = client_id.lower()
        recognized_v4_id = client_id_lower.startswith((
            "v4s_",
            "v4t1_",
            "v4t2_",
            "v4stop_",
            "v4tp1_",
            "v4tp2_",
            "v4pl_",
            "v4ls_",
            "cpcsl_",
            "cpctp_",
        ))
        matched = (
            client_id in expected_ids
            or (client_id.startswith("v4") and suffix and suffix in client_id)
            or recognized_v4_id
            or client_id_lower.startswith(profit_lock_prefix)
        )
        if not matched:
            continue
        if row.get("algoStatus") == "FINISHED":
            finished.append(row)
    if not finished:
        return None, None
    row = sorted(
        finished,
        key=lambda x: (algo_label_rank(label_algo_row(x, plan)), algo_trigger_time(x)),
        reverse=True,
    )[0]
    return label_algo_row(row, plan), row


def final_exit_algo_outcome(
    algo_orders: list[dict[str, Any]],
    symbol: str,
    plan_hash_value: str,
    created_ms: int,
    upper_ms: int | None,
    plan: dict[str, Any],
    final_order_id: Any,
) -> tuple[str | None, dict[str, Any] | None]:
    final_order_id_text = str(final_order_id or "")
    if not final_order_id_text:
        return None, None
    suffix = plan_hash_value[:12]
    expected_ids = expected_algo_ids(symbol, plan_hash_value)
    profit_lock_prefix = f"v4pl_{symbol}_".lower()
    candidates = []
    for row in algo_orders:
        if str(row.get("actualOrderId") or "") != final_order_id_text:
            continue
        trigger_ms = algo_trigger_time(row)
        if trigger_ms and trigger_ms < created_ms:
            continue
        if upper_ms is not None and trigger_ms and trigger_ms >= upper_ms:
            continue
        client_id = str(row.get("clientAlgoId") or "")
        client_id_lower = client_id.lower()
        recognized_v4_id = client_id_lower.startswith((
            "v4s_",
            "v4t1_",
            "v4t2_",
            "v4stop_",
            "v4tp1_",
            "v4tp2_",
            "v4pl_",
            "v4ls_",
            "cpcsl_",
            "cpctp_",
        ))
        matched = (
            client_id in expected_ids
            or (client_id.startswith("v4") and suffix and suffix in client_id)
            or recognized_v4_id
            or client_id_lower.startswith(profit_lock_prefix)
        )
        if matched and row.get("algoStatus") == "FINISHED":
            candidates.append(row)
    if not candidates:
        return None, None
    row = sorted(candidates, key=algo_trigger_time, reverse=True)[0]
    return label_algo_row(row, plan), row


def close_group_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        str(row.get("symbol") or "").upper(),
        str(row.get("timeframe") or "").lower(),
        str(row.get("side") or "").lower(),
        row.get("opened_at"),
        row.get("closed_at"),
        row.get("entry_price"),
        row.get("qty"),
        row.get("realized_pnl_usdt"),
    )


def close_preference(row: dict[str, Any]) -> tuple[int, int, float]:
    outcome = str(row.get("outcome") or "").lower()
    source = str(row.get("outcome_source") or "").lower()
    outcome_rank = {"tp2": 5, "tp1": 4, "profit_lock": 4, "stop_lock": 3, "be_stop": 3, "stop": 3, "closed": 1}.get(outcome, 2)
    source_rank = 2 if source == "algo_order" else 1
    try:
        latency = float(row.get("latency_seconds") or 0)
    except Exception:
        latency = 0
    return source_rank, outcome_rank, -latency


def pct_slippage(plan_entry: Decimal, actual_entry: Decimal, side: str) -> Decimal | None:
    if plan_entry <= 0 or actual_entry <= 0:
        return None
    if side == "short":
        return ((plan_entry - actual_entry) / plan_entry) * Decimal("100")
    return ((actual_entry - plan_entry) / plan_entry) * Decimal("100")


def realized_r(plan: dict[str, Any], entry: Decimal, realized: Decimal, qty: Decimal, side: str) -> Decimal | None:
    stop = dec(plan.get("stop"))
    if entry <= 0 or stop <= 0 or qty <= 0:
        return None
    risk_per_unit = entry - stop if side == "long" else stop - entry
    risk_usdt = abs(risk_per_unit * qty)
    if risk_usdt <= 0:
        return None
    return realized / risk_usdt


def risk_usdt(plan: dict[str, Any], entry: Decimal, qty: Decimal, side: str) -> Decimal | None:
    stop = dec(plan.get("stop"))
    if entry <= 0 or stop <= 0 or qty <= 0:
        return None
    risk_per_unit = entry - stop if side == "long" else stop - entry
    risk = abs(risk_per_unit * qty)
    return risk if risk > 0 else None


def locked_metrics(
    plan: dict[str, Any],
    entry: Decimal,
    qty: Decimal,
    side: str,
    outcome: str,
    outcome_order: dict[str, Any] | None,
    exit_price: Decimal,
) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    trigger = dec((outcome_order or {}).get("triggerPrice"))
    if trigger <= 0:
        trigger = exit_price
    if trigger <= 0 or entry <= 0 or qty <= 0:
        return None, None, None
    locked = (trigger - entry) * qty if side == "long" else (entry - trigger) * qty
    risk = risk_usdt(plan, entry, qty, side)
    locked_r = locked / risk if risk else None
    return trigger, locked, locked_r


def is_locked_outcome(outcome: str) -> bool:
    return str(outcome or "").lower() in {"profit_lock", "profit_lock_fee_loss", "stop_lock", "be_stop", "be"}


def pnl_class(realized: Decimal, commission: Decimal) -> str:
    net = realized - commission
    if net > 0:
        return "win"
    if net < 0:
        return "loss"
    return "flat"


def canonical_outcome(label: str, realized: Decimal, commission: Decimal) -> str:
    outcome = str(label or "closed").lower()
    net = realized - commission
    if outcome == "unattributed_close":
        return "unattributed_close"
    if outcome == "profit_lock":
        if realized <= 0:
            return "profit_lock_loss"
        if net <= 0:
            return "profit_lock_fee_loss"
        return "profit_lock"
    if outcome == "protective_market_close":
        return "protective_market_close" if net >= 0 else "protective_market_loss"
    if outcome == "stop_lock":
        return "stop_lock"
    if outcome in {"be", "break_even", "break_even_stop"}:
        return "be_stop"
    if outcome == "closed":
        return "profit_lock" if net >= 0 else "stop"
    if outcome == "tp":
        return "tp1"
    return outcome


def stop_source_label(outcome: str, label: str, outcome_order: dict[str, Any] | None, algo_label: str | None) -> str | None:
    normalized = str(outcome or "").lower()
    raw_label = str(label or "").lower()
    if normalized not in {"stop", "stop_lock", "be_stop", "profit_lock", "profit_lock_fee_loss", "profit_lock_loss", "protective_market_close", "protective_market_loss"}:
        return None
    if normalized == "stop_lock":
        return "loss_stop_lock" if raw_label == "stop_lock" else "stop_lock"
    if normalized == "profit_lock_fee_loss":
        return "profit_lock_fee_loss"
    if normalized == "profit_lock_loss":
        return "profit_lock_stop_loss"
    if normalized == "profit_lock":
        return "profit_lock_stop"
    if normalized in {"protective_market_close", "protective_market_loss"}:
        return "protective_market_close"
    if normalized == "be_stop":
        return "break_even_stop"
    if not outcome_order:
        return "price_inferred_plan_stop"
    client_id = str(outcome_order.get("clientAlgoId") or outcome_order.get("clientOrderId") or "").lower()
    order_type = str(outcome_order.get("orderType") or "").upper()
    if "v4ls" in client_id or raw_label == "stop_lock":
        return "loss_stop_lock"
    if "v4pl" in client_id or raw_label == "profit_lock":
        return "profit_lock_stop"
    if "v4stop" in client_id or "v4s_" in client_id or "STOP" in order_type or algo_label == "stop":
        return "original_plan_stop"
    return "algo_stop"


def close_reason_and_source(algo_label: str | None, inferred_label: str, normal_order_label: str | None = None) -> tuple[str, str]:
    if algo_label:
        return algo_label, "algo_order"
    if normal_order_label:
        return normal_order_label, "normal_order_client_id"
    if inferred_label in {"stop", "tp1", "tp2"}:
        return inferred_label, "price_inferred_exit_fill"
    return "unattributed_close", "unmatched_exchange_fill"


def is_cpc_sync_intent(intent: dict[str, Any]) -> bool:
    plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
    return (
        str(intent.get("engine") or "") == "cpc_alpha_program_v1"
        or str(plan.get("source_signal") or "") == "cpc_trade_intent"
        or str(plan.get("strategy_source") or "") == "coordinated_participation_continuation_v1"
    )


def closed_sync_priority(intent: dict[str, Any]) -> tuple[int, int]:
    """Active successor closes cannot starve behind retired CPC artifacts."""
    return (
        2 if intent.get('engine') == 'cpc_successor_entry_v2' else (1 if is_cpc_sync_intent(intent) else 0),
        parse_ms(intent.get("created_at")) or 0,
    )


def build_closed_rows(
    settings: dict[str, Any], *, known_closed_plan_hashes: set[str] | None = None,
    prioritize_new_successor_closes: bool = False,
    successor_only: bool = False,
    read_metrics: dict[str, Any] | None = None,
    on_verified_rows=None,
) -> list[dict[str, Any]]:
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    intent_limit = int(settings.get("closed_sync_intent_limit", 300))
    budget_seconds = float(settings.get("closed_sync_budget_seconds", 150))
    symbol_limit = int(settings.get("closed_sync_symbol_limit", 25))
    started_monotonic = time.monotonic()
    deadline = started_monotonic + max(1.0, budget_seconds)
    intents = read_jsonl_tail(Path(settings.get("order_intents_path") or runtime / "order_intents.jsonl"), limit=intent_limit)
    intents.extend(load_cpc_runtime_intents(ROOT.parent))
    intent_upper_bounds = next_intent_bounds(intents)
    submit_upper_bounds = actual_submit_bounds(intents, runtime)
    upper_bounds = {}
    for idx in range(len(intents)):
        candidates = [value for value in (intent_upper_bounds.get(idx), submit_upper_bounds.get(idx)) if value is not None]
        upper_bounds[idx] = min(candidates) if candidates else None
    client = BinanceClient(settings)
    known_closed = known_closed_plan_hashes or set()
    intent_order = sorted(range(len(intents)), key=lambda idx: closed_sync_priority(intents[idx]), reverse=True)
    # Attribution uses ALL intents above, including known/cold rows. Only GET
    # scheduling is partitioned; workers never write runtime or financial data.
    selected: list[int] = []
    symbols: set[str] = set()
    for idx in intent_order:
        intent = intents[idx]
        if successor_only and intent.get('engine') != 'cpc_successor_entry_v2':
            continue
        symbol = str(intent.get('symbol') or '').upper()
        if plan_hash(intent) in known_closed or not symbol or not parse_ms(intent.get('created_at')):
            continue
        if symbol not in symbols and symbol_limit > 0 and len(symbols) >= symbol_limit:
            break
        symbols.add(symbol)
        selected.append(idx)
    workers = settings.get('closed_sync_read_workers', 4)
    if type(workers) is not int or not 1 <= workers <= 4:
        raise ValueError('closed_sync_read_workers_out_of_bounds')
    metrics = read_metrics if read_metrics is not None else {}
    metrics.update(version=1, workers=workers, scheduled_symbols=len(symbols),
                   completed_symbols=0, get_calls=0, read_failures=[], read_recoveries=[], worker_failures=[])

    def project(indices):
        reader = ClosedProjectionReader(client, deadline)
        try:
            result = _project_closed_intents(settings, intents, upper_bounds, indices,
                deadline, reader, known_closed, prioritize_new_successor_closes)
            return result, reader, None
        except Exception as exc:
            # A failed symbol cannot erase verified closes from other workers.
            # No fabricated financial row, no secret-bearing exception text.
            return [], reader, type(exc).__name__

    def accept(outcome):
        result, reader, error = outcome
        metrics['get_calls'] += reader.calls
        metrics['read_failures'].extend(reader.failures)
        metrics['read_recoveries'].extend(reader.recoveries)
        if error:
            metrics['worker_failures'].append(error)
        else:
            metrics['completed_symbols'] += len(reader.symbols)
        return result

    rows: list[dict[str, Any]] = []
    if workers > 1 and (successor_only or prioritize_new_successor_closes):
        groups: dict[str, list[int]] = {}
        cold = []
        for idx in selected:
            if intents[idx].get('engine') == 'cpc_successor_entry_v2':
                groups.setdefault(str(intents[idx]['symbol']).upper(), []).append(idx)
            else:
                cold.append(idx)
        # One job per symbol retains its existing per-cycle caches. Client GETs
        # use independent urllib requests; credentials/settings are read-only.
        # No speculative algo GET for an open/partially closed position.
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix='closed-read') as pool:
            futures = [pool.submit(project, indices) for indices in groups.values()]
            if on_verified_rows is None:
                for future in futures:
                    rows.extend(accept(future.result()))
            else:
                # Workers only GET/project. The calling sync owner alone
                # publishes completed groups while unrelated reads continue.
                pending=set(futures);outcomes={};published=0
                while pending:
                    done,pending=wait(pending,return_when=FIRST_COMPLETED)
                    ready=[]
                    for future in futures:
                        if future in done:
                            result=accept(future.result());outcomes[future]=result
                            ready.extend(result)
                    if ready:
                        on_verified_rows(deduplicate_closed_rows(ready))
                        published+=1
                # Preserve the previous deterministic intent/group ordering
                # in the terminal result, regardless of completion ordering.
                for future in futures:rows.extend(outcomes[future])
                metrics['progress_publication_batches']=published
        if not rows and cold and time.monotonic() < deadline:
            rows.extend(accept(project(cold)))
    else:
        rows.extend(accept(project(selected)))
    metrics['elapsed_seconds'] = round(time.monotonic() - started_monotonic, 3)
    metrics['budget_exhausted'] = time.monotonic() >= deadline
    metrics['quality'] = 'DEGRADED' if (metrics['read_failures'] or metrics['worker_failures']
        or metrics['budget_exhausted']) else 'OK'
    return deduplicate_closed_rows(rows)


class ClosedProjectionReader:
    """Worker-local observability and a strictly GET-only capability."""
    def __init__(self, client, deadline=float('inf')):
        self.client = client
        self.deadline = deadline
        self.calls = 0
        self.failures: list[dict[str, Any]] = []
        self.recoveries: list[dict[str, Any]] = []
        self.symbols: set[str] = set()

    def _read(self, path, symbol, call):
        # The shared client already retries HTTP errors. It does NOT retry a
        # transport response with no HTTP status (e.g. temporary DNS failure).
        # One additional GET only, only a known transient error, within the
        # common cycle deadline. Never retry auth/config or an exchange write.
        transient = ('temporary failure in name resolution', 'timed out',
                     'connection reset', 'remote end closed', 'network is unreachable',
                     'no route to host', 'connection refused')
        for attempt in range(2):
            self.calls += 1
            self.symbols.add(symbol)
            result = call()
            if result.get('ok'):
                if attempt:
                    self.recoveries.append(dict(symbol=symbol, path=path, attempts=2))
                return result
            error = str(result.get('error') or '').lower()
            if (attempt == 0 and result.get('http_status') is None
                    and any(reason in error for reason in transient)
                    and time.monotonic() < self.deadline):
                continue
            self.failures.append(dict(symbol=symbol, path=path, http_status=result.get('http_status')))
            return result

    def signed_get(self, path, params):
        if path not in ('/fapi/v1/userTrades', '/fapi/v1/allAlgoOrders', '/fapi/v1/order'):
            raise ValueError('closed_projection_read_path_not_allowed')
        symbol = str(params['symbol'])
        return self._read(path, symbol, lambda: self.client.signed_get(path, params))

    def user_trades(self, symbol, limit):
        # Retain these public method boundaries for compatibility with clients.
        return self._read('/fapi/v1/userTrades', symbol, lambda: self.client.user_trades(symbol, limit))

    def all_algo_orders(self, symbol, limit):
        return self._read('/fapi/v1/allAlgoOrders', symbol, lambda: self.client.all_algo_orders(symbol, limit))


def direct_exit_hint(runtime, intent, final_order_id):
    """Exact persisted normal-exit identity is a hint, never closure authority."""
    source = intent.get('source_plan') if isinstance(intent.get('source_plan'),dict) else {}
    candidate = source.get('candidate_id')
    if intent.get('engine') != 'cpc_successor_entry_v2' or not candidate:
        return None
    try:
        database = Path(runtime)/'successor_reservations_v2.sqlite3'
        with closing(sqlite3.connect(database.resolve().as_uri()+'?mode=ro', uri=True, timeout=2)) as db:
            record = db.execute('SELECT state,plan_hash,payload FROM reservations WHERE candidate=?', (candidate,)).fetchone()
        if not record or record[0]!='CLOSED' or record[1]!=plan_hash(intent):
            return None
        payload = json.loads(record[2])
        entry = payload['entry_order']; order = payload['exit_order']
        if (str(entry.get('orderId')) != str(intent.get('entry_order_id'))
                or not order.get('orderId')
                or (final_order_id is not None and str(order.get('orderId')) != str(final_order_id))
                or order.get('clientOrderId') != 'sv2exit_'+str(entry['orderId'])
                or order.get('symbol') != intent.get('symbol')
                or order.get('status') != 'FILLED' or order.get('type') != 'MARKET'
                or order.get('origType', 'MARKET') != 'MARKET'
                or order.get('reduceOnly') not in (True,'true')
                or order.get('positionSide','BOTH') != 'BOTH'):
            return None
        return order
    except (sqlite3.Error, OSError, KeyError, ValueError, TypeError, AttributeError):
        return None


def verified_direct_exit(order, hint, symbol, side, final_order_id, entry_qty):
    """Only fresh authenticated exact normal MARKET exits can omit algo history."""
    return bool(isinstance(order,dict) and isinstance(hint,dict)
        and order.get('symbol')==symbol and str(order.get('orderId'))==str(final_order_id)
        and order.get('clientOrderId')==hint.get('clientOrderId')
        and order.get('status')=='FILLED' and order.get('type')=='MARKET'
        and order.get('origType','MARKET')=='MARKET'
        and order.get('positionSide','BOTH')=='BOTH'
        and order.get('side')==('SELL' if side=='long' else 'BUY')
        and order.get('reduceOnly') in (True,'true')
        and dec(order.get('executedQty'))==entry_qty
        and dec(order.get('executedQty'))>0)


def verified_missing_exit_fills(fills, hint, symbol, side, entry_qty, created_ms, upper_ms):
    """Authenticated exact-order fills only; never synthesize PnL from an ACK."""
    if not isinstance(fills, list) or not fills or not isinstance(hint, dict):
        return []
    seen = set()
    expected_side = 'SELL' if side == 'long' else 'BUY'
    for fill in fills:
        if not isinstance(fill, dict):
            return []
        identity = fill.get('id')
        at = trade_time(fill)
        if (identity is None or identity in seen
                or fill.get('symbol') != symbol
                or str(fill.get('orderId')) != str(hint.get('orderId'))
                or fill.get('side') != expected_side or dec(fill.get('qty')) <= 0
                or at < created_ms or (upper_ms is not None and at >= upper_ms)
                or any(fill.get(key) is None for key in ('price','realizedPnl','commission','commissionAsset'))
                or dec(fill.get('price')) <= 0):
            return []
        seen.add(identity)
    return fills if qty_sum(fills) == entry_qty else []


def _project_closed_intents(settings, intents, upper_bounds, intent_order, deadline,
                            client, known_closed, prioritize_new_successor_closes):
    shadow_index = None
    trade_cache: dict[str, list[dict[str, Any]]] = {}
    algo_cache: dict[str, list[dict[str, Any]]] = {}
    normal_order_cache: dict[tuple[str, str], dict[str, Any] | None] = {}
    rows: list[dict[str, Any]] = []
    successor_close_found = False
    # CPC is the active entry owner and its lifecycle closes must not starve
    # behind a high-volume legacy intent tail. Already-materialized plan hashes
    # are skipped before they consume the per-cycle symbol/API budget.
    for intent_idx in intent_order:
        intent = intents[intent_idx]
        # Finish the whole active-engine group, then publish verified fresh
        # closes before cold legacy reconciliation consumes the cycle budget.
        # With no new successor close, the usual legacy catch-up still runs.
        if prioritize_new_successor_closes and successor_close_found and intent.get('engine')!='cpc_successor_entry_v2':
            break
        if time.monotonic() >= deadline:
            break
        symbol = str(intent.get("symbol") or "").upper()
        side = str(intent.get("side") or "").lower()
        created_ms = parse_ms(intent.get("created_at"))
        if plan_hash(intent) in known_closed:
            continue
        if not symbol or not created_ms:
            continue
        if symbol not in trade_cache:
            if time.monotonic() >= deadline:
                break
            res = client.user_trades(symbol, 100)
            trade_cache[symbol] = res.get("data") or [] if res.get("ok") else []
            if time.monotonic() >= deadline:
                break
        if not trade_cache[symbol]:
            continue
        upper_ms = upper_bounds.get(intent_idx)
        trades = [
            t for t in trade_cache[symbol]
            if trade_time(t) >= created_ms and (upper_ms is None or trade_time(t) < upper_ms)
        ]
        if not trades:
            continue
        if side == "long":
            entry_trades = [t for t in trades if t.get("side") == "BUY"]
            exit_candidates = [t for t in trades if t.get("side") == "SELL"]
        else:
            entry_trades = [t for t in trades if t.get("side") == "SELL"]
            exit_candidates = [t for t in trades if t.get("side") == "BUY"]
        # A completed exit may contain both profitable/loss fills and fills
        # exactly at break-even. Zero realized PnL does NOT mean zero executed
        # quantity: dropping those fills hides valid full closures forever and
        # also drops their commission. Symbol/side/time bounds above remain
        # unchanged; include every authenticated exit fill in that interval.
        realized_exit_trades = [t for t in exit_candidates if has_realized_pnl(t)]
        exit_trades = exit_candidates
        entry_qty = qty_sum(entry_trades)
        exit_qty = qty_sum(exit_trades)
        if entry_qty > 0 and exit_qty < entry_qty and time.monotonic() < deadline:
            hint = direct_exit_hint(Path(settings.get('runtime_dir') or ROOT/'runtime'), intent, None)
            if hint is not None:
                exact_id = str(hint['orderId'])
                key = (symbol, exact_id)
                if key not in normal_order_cache:
                    response = client.signed_get('/fapi/v1/order', {'symbol':symbol,'orderId':exact_id})
                    normal_order_cache[key] = response.get('data') if response.get('ok') else None
                if (verified_direct_exit(normal_order_cache[key], hint, symbol, side, exact_id, entry_qty)
                        and time.monotonic() < deadline):
                    response = client.signed_get('/fapi/v1/userTrades', {'symbol':symbol,'orderId':exact_id,'limit':100})
                    exact = verified_missing_exit_fills(response.get('data') if response.get('ok') else None,
                        hint, symbol, side, entry_qty, created_ms, upper_ms)
                    if exact:
                        # Reject unrelated interval exits rather than mixing owners.
                        if any(str(fill.get('orderId')) != exact_id for fill in exit_trades):
                            continue
                        exit_trades = exact
                        exit_qty = qty_sum(exit_trades)
                        realized_exit_trades = [t for t in exit_trades if has_realized_pnl(t)]
        if entry_qty <= 0 or exit_qty <= 0:
            continue
        if exit_qty < entry_qty:
            continue
        final_exit_trade = max(exit_trades, key=trade_time)
        plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
        actual_entry = avg_price(entry_trades)
        last_price = avg_price(exit_trades)
        realized = sum(dec(t.get("realizedPnl")) for t in exit_trades)
        commission = sum(dec(t.get("commission")) for t in entry_trades + exit_trades)
        plan_entry = dec(plan.get("entry"))
        original_entry = dec(plan.get("original_entry"))
        slip = pct_slippage(plan_entry, actual_entry, side)
        slip_original = pct_slippage(original_entry, actual_entry, side)
        rr = realized_r(plan, actual_entry, realized, entry_qty, side)
        opened_at = min(trade_time(t) for t in entry_trades)
        closed_at = max(trade_time(t) for t in exit_trades)
        inferred_label = close_outcome(plan, last_price, side)
        normal_order_label = None
        normal_order_row = None
        final_order_id_text = str(final_exit_trade.get('orderId') or '')
        cache_key = (symbol, final_order_id_text)
        hint = direct_exit_hint(Path(settings.get('runtime_dir') or ROOT/'runtime'), intent, final_order_id_text)
        direct_verified = False
        if hint is not None and time.monotonic() < deadline:
            if cache_key not in normal_order_cache:
                order_res = client.signed_get('/fapi/v1/order', {'symbol':symbol,'orderId':final_order_id_text})
                normal_order_cache[cache_key] = order_res.get('data') if order_res.get('ok') and isinstance(order_res.get('data'),dict) else None
            direct_verified = verified_direct_exit(normal_order_cache[cache_key],hint,symbol,side,final_order_id_text,entry_qty)
        if not direct_verified and symbol not in algo_cache:
            if time.monotonic() >= deadline:
                break
            algo_res = client.all_algo_orders(symbol, 100)
            algo_cache[symbol] = algo_res.get("data") or [] if algo_res.get("ok") else []
            if time.monotonic() >= deadline:
                break
        algo_label, algo_row = final_exit_algo_outcome(
            [] if direct_verified else algo_cache[symbol],
            symbol,
            plan_hash(intent),
            created_ms,
            upper_ms,
            plan,
            final_exit_trade.get("orderId"),
        )
        if not algo_label and final_order_id_text:
            cache_key = (symbol, final_order_id_text)
            if cache_key not in normal_order_cache:
                order_res = client.signed_get("/fapi/v1/order", {"symbol": symbol, "orderId": final_order_id_text})
                normal_order_cache[cache_key] = order_res.get("data") if order_res.get("ok") and isinstance(order_res.get("data"), dict) else None
            normal_order_row = normal_order_cache.get(cache_key)
            normal_order_label = label_normal_exit_order(normal_order_row)
        final_label, outcome_source = close_reason_and_source(algo_label, inferred_label, normal_order_label)
        # A v4pl_ reduce-only MARKET with negative realized PnL is a stop
        # outcome, not a separate stop type. Preserve the execution evidence
        # separately so reports can distinguish natural STOP_MARKET fills from
        # profit-lock stop breach followed by MARKET fallback close.
        profit_lock_stop_market_fallback = (
            normal_order_label == "profit_lock"
            and is_v4pl_normal_market_exit(normal_order_row)
            and realized <= 0
        )
        if profit_lock_stop_market_fallback:
            final_label = "stop"
        final_outcome = canonical_outcome(final_label, realized, commission)
        final_pnl_class = pnl_class(realized, commission)
        outcome_order = {
            "clientAlgoId": algo_row.get("clientAlgoId"),
            "orderType": algo_row.get("orderType"),
            "algoStatus": algo_row.get("algoStatus"),
            "actualOrderId": algo_row.get("actualOrderId"),
            "actualPrice": algo_row.get("actualPrice"),
            "triggerPrice": algo_row.get("triggerPrice"),
            "triggerTime": iso_ms(algo_row.get("triggerTime")),
        } if algo_row else ({
            "clientOrderId": normal_order_row.get("clientOrderId"),
            "orderId": normal_order_row.get("orderId"),
            "type": normal_order_row.get("type"),
            "origType": normal_order_row.get("origType"),
            "status": normal_order_row.get("status"),
            "avgPrice": normal_order_row.get("avgPrice"),
            "reduceOnly": normal_order_row.get("reduceOnly"),
            "updateTime": iso_ms(normal_order_row.get("updateTime")),
        } if normal_order_row else None)
        trigger_price, trigger_pnl, trigger_r = locked_metrics(plan, actual_entry, entry_qty, side, final_label, outcome_order, last_price)
        if outcome_source not in {"algo_order", "normal_order_client_id", "price_inferred_exit_fill"}:
            trigger_price = None
            trigger_pnl = None
            trigger_r = None
        locked_pnl = trigger_pnl if is_locked_outcome(final_outcome) else None
        locked_r = trigger_r if is_locked_outcome(final_outcome) else None
        stop_source = stop_source_label(final_outcome, final_label, outcome_order, algo_label)
        if profit_lock_stop_market_fallback:
            stop_source = "profit_lock_stop_market_fallback"
        rr_display = rr if outcome_source in {"algo_order", "normal_order_client_id", "price_inferred_exit_fill"} else None
        research_telemetry = research_telemetry_snapshot(plan)
        if not research_telemetry.get("available") and intent.get('engine')!='cpc_successor_entry_v2':
            if shadow_index is None:shadow_index=load_shadow_research_index(settings)
            shadow_by_hash,shadow_by_tuple=shadow_index
            fallback = fallback_shadow_telemetry(plan, plan_hash(intent), shadow_by_hash, shadow_by_tuple)
            if fallback:
                research_telemetry = fallback
        entry_timing_label = research_telemetry.get("entry_timing_label")
        entry_timing_version = research_telemetry.get("entry_timing_version")
        late_entry_risk = research_telemetry.get("late_entry_risk")
        pullback_required = research_telemetry.get("pullback_required")
        pullback_entry_applied = research_telemetry.get("pullback_entry_applied")
        overbought_oversold_reaction_risk = research_telemetry.get("overbought_oversold_reaction_risk")
        htf_1h_location_zone = research_telemetry.get("htf_1h_location_zone")
        htf_1h_trade_alignment = research_telemetry.get("htf_1h_trade_alignment")
        early_formation_requires_retest = research_telemetry.get("early_formation_requires_retest")
        exhaustion_trend_alignment = research_telemetry.get("exhaustion_trend_alignment")
        setup_entry_intent = research_telemetry.get("setup_entry_intent")
        entry_style = research_telemetry.get("entry_style")
        decision_reason = research_telemetry.get("reason")
        invalidation = research_telemetry.get("invalidation")
        risk_profile = research_telemetry.get("risk_profile")
        llm_profile_strength_contract = research_telemetry.get("llm_profile_strength_contract")
        profile_strength_proof = research_telemetry.get("profile_strength_proof")
        profile_strength_reason = research_telemetry.get("profile_strength_reason")
        pending_entry_recheck_force = research_telemetry.get("pending_entry_recheck_force")
        llm_telemetry = research_telemetry.get("llm_telemetry")
        source_label, source_detail = source_label_from_plan(plan, intent)
        rows.append({
            "schema_version": "execution_v4_closed_trade_v1",
            "source_layer": "execution_layer_v4",
            "producer": "execution_layer_v4/sync_closed_trades_once.py",
            "generated_at": utc_now(),
            "id": f"{symbol}_{plan_hash(intent)[:12]}",
            "updated_at": utc_now(),
            "symbol": symbol,
            "reporting_cohort_id": intent.get('reporting_cohort_id') or plan.get('reporting_cohort_id'),
            "successor_candidate_id": plan.get('candidate_id') if intent.get('engine') == 'cpc_successor_entry_v2' else None,
            "source_label": source_label,
            "source_detail": source_detail,
            "execution_identity": intent.get("execution_identity"),
            "execution_identity_version": intent.get("execution_identity_version"),
            "source_signal": plan.get("source_signal"),
            "v4_mirror_source": plan.get("v4_mirror_source"),
            "strategy_source": plan.get("strategy_source"),
            "plan_source_layer": plan.get("source_layer"),
            "engine": intent.get("engine"),
            "timeframe": intent.get("timeframe"),
            "side": side,
            "status": "closed",
            "outcome": final_outcome,
            "closed_reason": final_outcome if final_outcome in {"profit_lock_loss", "protective_market_close", "protective_market_loss"} else ("stop_lock" if final_outcome == "stop_lock" else final_label),
            "pnl_class": final_pnl_class,
            "outcome_source": outcome_source,
            "stop_source": stop_source,
            "outcome_order": outcome_order,
            "exit_order_behavior": "profit_lock_stop_market_fallback" if profit_lock_stop_market_fallback else None,
            "exit_match_source": "realized_pnl_exit_fill" if realized_exit_trades else "opposite_side_fallback",
            "entry_price": str(actual_entry),
            "plan_entry": str(plan_entry),
            "original_entry": str(original_entry),
            "last_price": str(last_price),
            "trigger_price": str(trigger_price) if trigger_price is not None else None,
            "trigger_pnl_usdt": str(trigger_pnl) if trigger_pnl is not None else None,
            "trigger_r": str(trigger_r) if trigger_r is not None else None,
            "locked_price": str(trigger_price) if is_locked_outcome(final_outcome) and trigger_price is not None else None,
            "qty": str(entry_qty),
            "realized_pnl_usdt": str(realized),
            "locked_pnl_usdt": str(locked_pnl) if locked_pnl is not None else None,
            "commission_usdt": str(commission),
            "net_pnl_usdt": str(realized - commission),
            "realized_r": str(rr_display) if rr_display is not None else None,
            "locked_r": str(locked_r) if locked_r is not None else None,
            "slippage_pct": str(slip) if slip is not None else None,
            "slippage_vs_original_pct": str(slip_original) if slip_original is not None else None,
            "latency_seconds": round((opened_at - created_ms) / 1000, 3),
            "opened_at": iso_ms(opened_at),
            "closed_at": iso_ms(closed_at),
            "plan_hash": plan_hash(intent),
            "execution_identity": intent.get("execution_identity") or plan.get("execution_identity"),
            "execution_identity_version": intent.get("execution_identity_version") or plan.get("execution_identity_version"),
            "entry_timing_label": entry_timing_label,
            "entry_timing_version": entry_timing_version,
            "late_entry_risk": late_entry_risk,
            "pullback_required": pullback_required,
            "pullback_entry_applied": pullback_entry_applied,
            "overbought_oversold_reaction_risk": overbought_oversold_reaction_risk,
            "htf_1h_location_zone": htf_1h_location_zone,
            "htf_1h_trade_alignment": htf_1h_trade_alignment,
            "early_formation_requires_retest": early_formation_requires_retest,
            "exhaustion_trend_alignment": exhaustion_trend_alignment,
            "setup_entry_intent": setup_entry_intent,
            "entry_style": entry_style,
            "reason": decision_reason,
            "invalidation": invalidation,
            "risk_profile": risk_profile,
            "llm_profile_strength_contract": llm_profile_strength_contract,
            "profile_strength_proof": profile_strength_proof,
            "profile_strength_reason": profile_strength_reason,
            "pending_entry_recheck_force": pending_entry_recheck_force,
            "llm_telemetry": llm_telemetry,
            "research_telemetry": research_telemetry,
        })
        if intent.get('engine')=='cpc_successor_entry_v2':successor_close_found=True
    return deduplicate_closed_rows(rows)


def deduplicate_closed_rows(rows):
    by_id = {row["id"]: row for row in rows}
    by_close: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row in by_id.values():
        key = close_group_key(row)
        current = by_close.get(key)
        if current is None or close_preference(row) > close_preference(current):
            by_close[key] = row
    return sorted(by_close.values(), key=lambda row: row.get("closed_at") or "", reverse=True)


def merge_closed_rows(existing_rows: list[dict[str, Any]], fresh_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    anonymous: list[dict[str, Any]] = []
    for row in existing_rows + fresh_rows:
        if not isinstance(row, dict):
            continue
        row = normalize_closed_row(row)
        row_id = str(row.get("id") or "")
        if row_id:
            by_id[row_id] = row
        else:
            anonymous.append(row)
    by_close: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row in list(by_id.values()) + anonymous:
        key = close_group_key(row)
        current = by_close.get(key)
        if current is None or close_preference(row) > close_preference(current):
            by_close[key] = row
    return sorted(by_close.values(), key=lambda row: row.get("closed_at") or "", reverse=True)


def stamp_new_close_publication(rows, fresh_rows, existing_rows):
    """Stamp only newly published identities after projection work has finished."""
    existing_ids = {r.get('id') for r in existing_rows if r.get('id')}
    new_ids = {r.get('id') for r in fresh_rows if r.get('id')} - existing_ids
    ready_at = utc_now()
    for row in rows:
        if row.get('id') in new_ids:
            row['projection_completed_at'] = row.get('updated_at')
            row['updated_at'] = ready_at
            row['publication_timing_version'] = 2
    return rows


def prepare_close_publication(project_root, existing_rows, fresh_rows):
    """Shared canonical enrichment for progress and final publications."""
    rows=merge_closed_rows(existing_rows,fresh_rows)
    rows=apply_cpc_journal_close_reasons(rows,load_cpc_journal_close_reasons(project_root))
    try:
        from execution_layer_v4.src.successor_evaluation_v2 import annotate_closes
    except ModuleNotFoundError:
        from src.successor_evaluation_v2 import annotate_closes
    return stamp_new_close_publication(annotate_closes(project_root,rows),fresh_rows,existing_rows)


def materialize_close_progress(project_root, session=None):
    try:
        from execution_layer_v4.materialize_closed_trades_duckdb import materialize
    except ModuleNotFoundError:
        from materialize_closed_trades_duckdb import materialize
    return materialize(project_root,session=session) if session is not None else materialize(project_root)


class CloseProgressPublisher:
    """Owned by the calling sync process, never a thread or another writer.

    A failed publication propagates; committed ledger rows remain recoverable
    by the existing normal cadence. No speculative closure or worker writes.
    """
    def __init__(self,project_root,runtime,existing_rows,exit_stack=None):
        self.root=project_root;self.runtime=runtime;self.rows=existing_rows
        self.timings={};self.batches=0
        self.exit_stack=exit_stack;self.session=None

    def materialize(self):
        if self.exit_stack is not None and self.session is None:
            try:
                from execution_layer_v4.materialize_closed_trades_duckdb import ClosedTradeMaterializationSession
            except ModuleNotFoundError:
                from materialize_closed_trades_duckdb import ClosedTradeMaterializationSession
            self.session=self.exit_stack.enter_context(ClosedTradeMaterializationSession(self.root))
        return (materialize_close_progress(self.root,session=self.session) if self.session is not None
                else materialize_close_progress(self.root))

    def publish(self,fresh_rows):
        rows=prepare_close_publication(self.root,self.rows,fresh_rows)
        write_jsonl(self.runtime/'closed_trades.jsonl',rows)
        result=self.materialize()
        if result.get('status')!='ok' or not all(result.get('parity',{}).values()) or not result.get('parity'):
            raise ValueError('progress_closed_db_parity_not_verified')
        self.rows=rows;self.batches+=1
        ids={r['id'] for r in fresh_rows}
        for row in rows:
            if row.get('id') in ids and row['id'] not in self.timings:
                self.timings[row['id']]={key:row[key] for key in
                    ('updated_at','projection_completed_at','publication_timing_version') if key in row}

    def finalize(self,original_rows,fresh_rows):
        # Rebuild in the original deterministic order, retaining actual first
        # publication timestamps rather than moving them to the slowest read.
        rows=prepare_close_publication(self.root,original_rows,fresh_rows)
        for row in rows:
            if row.get('id') in self.timings:row.update(self.timings[row['id']])
        return rows


def active_owner_scan(settings, runtime, now_ms):
    """Current owner's hot closes every cycle; cold catch-up at bounded cadence.

    This selects GET work only, never entry/close authority. Original standalone
    invocation is unchanged. Failed/unknown cadence cannot suppress hot scans.
    """
    activation=read_json(ROOT/'config/successor_demo_activation_v2.json',{})
    if (activation.get('execution_authority')!='V4_DEMO_SUCCESSOR_V2'
            or activation.get('environment')!='binance_futures_demo'):
        return False,dict(mode='LEGACY_FULL_SCAN',reason='current_successor_owner_not_selected')
    interval=int(settings.get('closed_sync_legacy_catchup_seconds',900))
    if not 60<=interval<=86400:
        raise ValueError('closed_legacy_catchup_interval_out_of_bounds')
    path=runtime/'closed_legacy_scan_cadence.json'
    state={};raw=b''
    try:
        if path.is_symlink():raise OSError('cadence_symlink_not_owned')
        if path.exists():
            with path.open('rb') as stream:
                raw=stream.read(4097)
            if len(raw)>4096:raise ValueError('cadence_oversize')
            state=json.loads(raw)
            if not isinstance(state,dict):raise ValueError('cadence_invalid_shape')
            version=state.get('schema_version');last=state['last_attempt_ms']
            defer=state.get('defer_until_ms',0) if version=='ClosedLegacyScanCadenceV2' else 0
            if (version not in ('ClosedLegacyScanCadenceV1','ClosedLegacyScanCadenceV2')
                    or (last is None and version!='ClosedLegacyScanCadenceV2')
                    or (last is not None and (type(last) is not int or last<0 or last>now_ms))
                    or type(defer) is not int or not 0<=defer<=now_ms+interval*1000):
                raise ValueError('cadence_invalid')
        else:last=None;defer=0
    except OSError:
        return True,dict(mode='SUCCESSOR_ONLY',quality='DEGRADED',reason='legacy_cadence_unreadable')
    except (ValueError,KeyError,TypeError,UnicodeError):
        # This is rebuildable scheduling state, not financial history. Never
        # run a cold burst in the damaged-file cycle, or pretend a scan occurred.
        recovery=dict(at_ms=now_ms,reason='invalid_or_future_cadence',
            bounded_prefix_sha256=hashlib.sha256(raw).hexdigest())
        repaired=dict(schema_version='ClosedLegacyScanCadenceV2',last_attempt_ms=None,
            defer_until_ms=now_ms+interval*1000,last_recovery=recovery)
        try:atomic_write(path,repaired)
        except OSError:
            return True,dict(mode='SUCCESSOR_ONLY',quality='DEGRADED',
                reason='legacy_cadence_repair_failed',repaired=False)
        return True,dict(mode='SUCCESSOR_ONLY',quality='DEGRADED',
            reason='legacy_cadence_repaired_cold_deferred',repaired=True,
            next_legacy_eligible_ms=repaired['defer_until_ms'],last_recovery=recovery)
    due=(last is None or now_ms-last>=interval*1000) and now_ms>=defer
    if due:
        # Attempt time survives a cold API timeout; a retired engine cannot
        # occupy every subsequent hot cycle because one scan did not finish.
        try:
            atomic_write(path,dict(schema_version='ClosedLegacyScanCadenceV2',last_attempt_ms=now_ms,
                defer_until_ms=0,**({'last_recovery':state['last_recovery']} if 'last_recovery' in state else {})))
        except OSError as exc:
            # A scheduling cache cannot suppress the current owner's closures.
            # Without durable attempt time do not launch cold work repeatedly.
            # Preserve the old cache and retry normal scheduling next cycle;
            # never pretend a cold scan ran or that the cycle is healthy.
            return True,dict(mode='SUCCESSOR_ONLY',quality='DEGRADED',legacy_due=False,
                reason='legacy_cadence_attempt_write_failed',error_type=type(exc).__name__,
                legacy_interval_seconds=interval)
    return not due,dict(mode='HOT_THEN_LEGACY' if due else 'SUCCESSOR_ONLY',
        quality='OK',legacy_due=due,legacy_interval_seconds=interval,
        **({'last_recovery':state['last_recovery']} if 'last_recovery' in state else {}))


def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    report_path = runtime / "closed_trades_report.json"
    output_path = runtime / "closed_trades.jsonl"
    existing_rows = read_jsonl(output_path, limit=100000)
    known_closed_plan_hashes = {
        str(row.get("plan_hash") or "") for row in existing_rows
        if isinstance(row, dict) and row.get("plan_hash")
    }
    successor_only=False;scan=dict(mode='LEGACY_FULL_SCAN')
    if '--active-owner-first' in sys.argv[1:]:
        successor_only,scan=active_owner_scan(settings,runtime,int(time.time()*1000))
    read_metrics: dict[str, Any] = {}
    with ExitStack() as publications:
        progress=(CloseProgressPublisher(ROOT.parent,runtime,existing_rows,exit_stack=publications)
                  if '--active-owner-first' in sys.argv[1:] else None)
        fresh_rows = build_closed_rows(
            settings, known_closed_plan_hashes=known_closed_plan_hashes,
            prioritize_new_successor_closes=True,successor_only=successor_only,read_metrics=read_metrics,
            on_verified_rows=progress.publish if progress else None)
        rows=(progress.finalize(existing_rows,fresh_rows) if progress
              else prepare_close_publication(ROOT.parent,existing_rows,fresh_rows))
        write_jsonl(output_path, rows)
        # Finish deterministic ledger order in the SAME connection, before its
        # single shutdown checkpoint. No verified rows means no DB is opened.
        if progress is not None and progress.batches:
            result=progress.materialize()
            if result.get('status')!='ok' or not result.get('parity') or not all(result['parity'].values()):
                raise ValueError('final_closed_db_parity_not_verified')
    report = {
        "updated_at": utc_now(),
        "action": "v4_sync_closed_trades_once",
        "status": "degraded" if 'DEGRADED' in (scan.get('quality'), read_metrics.get('quality')) else "ok",
        "scan": scan,
        "read_metrics": read_metrics,
        "count": len(rows),
        "fresh_count": len(fresh_rows),
        "existing_count_before_merge": len(existing_rows),
        "sync_intent_limit": int(settings.get("closed_sync_intent_limit", 300)),
        "sync_budget_seconds": float(settings.get("closed_sync_budget_seconds", 150)),
        "sync_symbol_limit": int(settings.get("closed_sync_symbol_limit", 25)),
        "output_path": str(output_path),
        "rows": rows[:50],
    }
    atomic_write(report_path, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

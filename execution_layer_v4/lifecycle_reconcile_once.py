#!/usr/bin/env python3
from __future__ import annotations

import json
import hashlib
from contextlib import closing, nullcontext
import sqlite3
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent
CLOSED_OWNER_PROJECTION_CONTRACT = "successor_closed_owner_precedes_cached_open_v1"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT))

from binance_client import BinanceClient  # noqa: E402
from execution_layer_v4.src.lifecycle_publication_guard import ReadEpoch, SnapshotSuperseded
from research_lab.alpha_program_v1.cpc_acceptance import ReservationLedger  # noqa: E402
from research_lab.alpha_program_v1.cpc_portfolio_ownership import project_owned_positions  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def manual_stop_overrides(settings: dict[str, Any] | None = None) -> dict[str, Any]:
    settings = settings or {}
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    payload = read_json(runtime / "manual_stop_overrides.json", {})
    rows = payload.get("overrides") if isinstance(payload, dict) else {}
    return rows if isinstance(rows, dict) else {}


def manual_stop_override_for(settings: dict[str, Any] | None, symbol: str) -> dict[str, Any]:
    row = manual_stop_overrides(settings).get(str(symbol or "").upper())
    return row if isinstance(row, dict) and row.get("enabled", True) else {}


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def dec(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None or value == "":
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def load_symbol_rules(settings: dict[str, Any]) -> dict[str, dict[str, Decimal]]:
    payload = read_json(Path(settings.get("exchange_info_cache_path") or ""), {})
    out: dict[str, dict[str, Decimal]] = {}
    for row in payload.get("symbols") or []:
        if not isinstance(row, dict) or not row.get("symbol"):
            continue
        filters = {f.get("filterType"): f for f in row.get("filters") or [] if isinstance(f, dict)}
        out[str(row["symbol"]).upper()] = {
            "tick_size": dec((filters.get("PRICE_FILTER") or {}).get("tickSize"), "0"),
        }
    return out


def side_from_amt(amount: Decimal) -> str:
    if amount > 0:
        return "long"
    if amount < 0:
        return "short"
    return ""


def plan_key(plan: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(plan.get("symbol") or "").upper(),
        str(plan.get("side") or "").lower(),
        str(plan.get("engine") or ""),
    )


def load_plans(settings: dict[str, Any]) -> list[dict[str, Any]]:
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    rows: list[dict[str, Any]] = []
    for file_name, keys in [
        ("sanitized_plans.json", ("tradeable_plans", "plans")),
        ("execution_candidates.json", ("candidates",)),
        ("policy_plans.json", ("tradeable_plans", "pro_scalp_plans", "plans")),
    ]:
        payload = read_json(runtime / file_name, {})
        if not isinstance(payload, dict):
            continue
        for key in keys:
            data = payload.get(key)
            if isinstance(data, list):
                rows.extend(x for x in data if isinstance(x, dict))
    allowed = set(((settings.get("lifecycle") or {}).get("allowed_engines")) or [])
    dedup: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in rows:
        if allowed and row.get("engine") not in allowed:
            continue
        key = plan_key(row)
        if not key[0] or not key[1]:
            continue
        current = dedup.get(key)
        if current is None or bool(row.get("tradeable")):
            dedup[key] = row
    return list(dedup.values())


def find_plan(position: dict[str, Any], plans: list[dict[str, Any]]) -> dict[str, Any] | None:
    symbol = str(position.get("symbol") or "").upper()
    side = side_from_amt(dec(position.get("positionAmt")))
    same_symbol_side = [p for p in plans if str(p.get("symbol") or "").upper() == symbol and str(p.get("side") or "").lower() == side]
    if same_symbol_side:
        return sorted(same_symbol_side, key=lambda p: (bool(p.get("tradeable")), float(p.get("score") or 0), float(p.get("quality_score") or 0)), reverse=True)[0]
    same_symbol = [p for p in plans if str(p.get("symbol") or "").upper() == symbol]
    if same_symbol:
        return sorted(same_symbol, key=lambda p: (bool(p.get("tradeable")), float(p.get("score") or 0), float(p.get("quality_score") or 0)), reverse=True)[0]
    return None


def normalize_intent_plan(intent: dict[str, Any]) -> dict[str, Any] | None:
    plan = intent.get("source_plan")
    if not isinstance(plan, dict):
        source_candidate = intent.get("source_candidate")
        if isinstance(source_candidate, dict):
            plan = source_candidate.get("source_plan")
    if not isinstance(plan, dict):
        return None
    out = dict(plan)
    out.setdefault("symbol", intent.get("symbol"))
    out.setdefault("side", intent.get("side"))
    out.setdefault("engine", intent.get("engine"))
    out.setdefault("timeframe", intent.get("timeframe"))
    out.setdefault("plan_hash", intent.get("plan_hash"))
    out["_recovered_from_order_intent"] = True
    out["_order_intent_created_at"] = intent.get("created_at")
    return out


def load_intent_plans(runtime: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    path = runtime / "order_intents.jsonl"
    if not path.exists():
        return rows
    try:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            try:
                intent = json.loads(line)
            except Exception:
                continue
            if not isinstance(intent, dict):
                continue
            plan = normalize_intent_plan(intent)
            if plan:
                rows.append(plan)
    except Exception:
        return rows
    return rows


def cpc_plan_from_artifact(
    claim: dict[str, Any], artifact: dict[str, Any]
) -> dict[str, Any] | None:
    candidate = artifact.get("candidate")
    execution = artifact.get("execution_plan")
    intent = artifact.get("intent")
    protection = artifact.get("protection_plan")
    if not all(isinstance(value, dict) for value in (candidate, execution, intent, protection)):
        return None
    entry_request = execution.get("entry_request")
    margin_request = execution.get("margin_request")
    stop_request = protection.get("stop_request")
    target_request = protection.get("target_request")
    strategy = intent.get("strategy")
    alpha_plan = intent.get("alpha_plan")
    if not all(isinstance(value, dict) for value in (
        entry_request, margin_request, stop_request, target_request, strategy, alpha_plan
    )):
        return None
    symbol = str(claim.get("symbol") or "").upper()
    side = str(claim.get("side") or "").lower()
    candidate_id = str(claim.get("candidate_id") or "")
    if (not symbol or side not in {"long", "short"} or not candidate_id
            or str(execution.get("symbol") or "").upper() != symbol
            or str(execution.get("side") or "").lower() != side):
        return None
    target_price = target_request.get("stopPrice")
    return {
        "symbol": symbol,
        "side": side,
        "engine": "cpc_portfolio_v2",
        "timeframe": "1h",
        "entry": entry_request.get("price"),
        "stop": stop_request.get("stopPrice"),
        "initial_stop": stop_request.get("stopPrice"),
        "tp1": target_price,
        "tp2": None,
        "target": target_price,
        "target_count": 1,
        "target_r": ((alpha_plan.get("exit_objective") or {}).get("target_r")
                     if isinstance(alpha_plan.get("exit_objective"), dict) else "2"),
        "target_model": "single_full_quantity_2r",
        "target_quantity": target_request.get("quantity"),
        "leverage": margin_request.get("leverage"),
        "margin_type": margin_request.get("margin_type"),
        "strategy_id": strategy.get("strategy_id"),
        "strategy_version": strategy.get("strategy_version"),
        "strategy_source": strategy.get("strategy_id"),
        "exit_profile": alpha_plan.get("exit_profile"),
        "exit_policy_id": "cpc_fixed_single_2r_v1",
        "producer": "cpc_portfolio_runtime_once",
        "source_layer": "cpc_portfolio_v2",
        "execution_identity": f"cpc_v2:{candidate_id}",
        "plan_hash": execution.get("plan_hash"),
        "candidate_id": candidate_id,
        "protection_client_ids": list(claim.get("protection_client_ids") or []),
        "break_even_after_tp1": False,
        "trailing_enabled": False,
        "_recovered_from_cpc_portfolio": True,
        "_cpc_artifact_schema": artifact.get("schema_version"),
    }


def load_cpc_owned_plans(project_root: Path = PROJECT_ROOT) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    runtime = project_root / "research_lab" / "runtime"
    try:
        ledger = ReservationLedger(runtime / "cpc_runtime.sqlite3")
        active = ledger.active_reservations()
        artifacts: dict[str, dict[str, Any]] = {}
        for row in active:
            candidate_id = str(row.get("candidate_id") or "")
            artifact = read_json(runtime / "cpc_artifacts" / f"{candidate_id}.json", {})
            if candidate_id and isinstance(artifact, dict):
                artifacts[candidate_id] = artifact
        ownership = project_owned_positions(
            active_reservations=active, artifacts_by_candidate=artifacts
        )
        plans = []
        for claim in ownership.get("claims") or []:
            if not isinstance(claim, dict):
                continue
            artifact = artifacts.get(str(claim.get("candidate_id") or ""))
            plan = cpc_plan_from_artifact(claim, artifact or {})
            if plan:
                plans.append(plan)
        return plans, {
            "status": ownership.get("status"),
            "active_reservation_count": len(active),
            "claim_count": len(ownership.get("claims") or []),
            "plan_count": len(plans),
            "errors": ownership.get("errors") or [],
        }
    except Exception as exc:
        return [], {"status": "UNAVAILABLE", "reason": f"{type(exc).__name__}:{exc}"}


def find_cpc_owned_plan(
    position: dict[str, Any], cpc_plans: list[dict[str, Any]]
) -> dict[str, Any] | None:
    symbol = str(position.get("symbol") or "").upper()
    side = side_from_amt(dec(position.get("positionAmt")))
    matches = [
        plan for plan in cpc_plans
        if str(plan.get("symbol") or "").upper() == symbol
        and str(plan.get("side") or "").lower() == side
        and plan.get("_recovered_from_cpc_portfolio") is True
    ]
    if not matches:
        return None
    return sorted(matches, key=lambda row: str(row.get("candidate_id") or ""), reverse=True)[0]


def find_recovered_intent_plan(position: dict[str, Any], intent_plans: list[dict[str, Any]]) -> dict[str, Any] | None:
    symbol = str(position.get("symbol") or "").upper()
    side = side_from_amt(dec(position.get("positionAmt")))
    matches = [
        p for p in intent_plans
        if str(p.get("symbol") or "").upper() == symbol and str(p.get("side") or "").lower() == side
    ]
    if not matches:
        matches = [p for p in intent_plans if str(p.get("symbol") or "").upper() == symbol]
    if not matches:
        return None
    return sorted(matches, key=lambda p: str(p.get("_order_intent_created_at") or ""), reverse=True)[0]


def order_identity_tokens(symbol: str, open_orders: list[dict[str, Any]]) -> set[str]:
    tokens: set[str] = set()
    for row in open_orders:
        if str(row.get("symbol") or "").upper() != symbol:
            continue
        for key in ("clientOrderId", "clientAlgoId", "origClientOrderId"):
            value = str(row.get(key) or "")
            if value:
                tokens.add(value)
    return tokens


def find_order_bound_intent_plan(position: dict[str, Any], intent_plans: list[dict[str, Any]], open_orders: list[dict[str, Any]]) -> dict[str, Any] | None:
    symbol = str(position.get("symbol") or "").upper()
    side = side_from_amt(dec(position.get("positionAmt")))
    tokens = order_identity_tokens(symbol, open_orders)
    if not tokens:
        return None
    matches = []
    for plan in intent_plans:
        if str(plan.get("symbol") or "").upper() != symbol:
            continue
        if str(plan.get("side") or "").lower() not in {"", side}:
            continue
        plan_hash = str(plan.get("plan_hash") or "")
        if not plan_hash:
            continue
        hash_prefix = plan_hash[:12]
        if any(hash_prefix and hash_prefix in token for token in tokens):
            matches.append(plan)
    if not matches:
        return None
    return sorted(matches, key=lambda p: str(p.get("_order_intent_created_at") or ""), reverse=True)[0]


def find_entry_bound_intent_plan(position: dict[str, Any], intent_plans: list[dict[str, Any]]) -> dict[str, Any] | None:
    symbol = str(position.get("symbol") or "").upper()
    side = side_from_amt(dec(position.get("positionAmt")))
    entry = dec(position.get("entryPrice"), "0")
    if not symbol or side not in {"long", "short"} or entry <= 0:
        return None
    candidates = []
    for plan in intent_plans:
        if str(plan.get("symbol") or "").upper() != symbol:
            continue
        if str(plan.get("side") or "").lower() != side:
            continue
        plan_entry = dec(plan.get("entry") or plan.get("original_entry"), "0")
        if plan_entry <= 0:
            continue
        distance_pct = abs(plan_entry - entry) / entry
        if distance_pct <= Decimal("0.01"):
            candidates.append((distance_pct, str(plan.get("_order_intent_created_at") or ""), plan))
    if not candidates:
        return None
    return sorted(candidates, key=lambda item: (item[0], item[1]))[0][2]


def expected_close_side(side: str) -> str:
    if side == "long":
        return "SELL"
    if side == "short":
        return "BUY"
    return ""


def classify_orders(symbol: str, open_orders: list[dict[str, Any]], side: str = "") -> dict[str, Any]:
    rows = [x for x in open_orders if str(x.get("symbol") or "").upper() == symbol]
    expected_side = expected_close_side(side)
    stop_orders = []
    tp_orders = []
    other_orders = []
    wrong_side_orders = []
    for row in rows:
        order_type = str(row.get("type") or row.get("origType") or row.get("orderType") or "")
        order_side = str(row.get("side") or "").upper()
        reduce_only = bool(row.get("reduceOnly"))
        is_protection = "STOP" in order_type or "TAKE_PROFIT" in order_type or reduce_only
        if expected_side and is_protection and order_side and order_side != expected_side:
            wrong_side_orders.append(row)
            continue
        if "STOP" in order_type:
            stop_orders.append(row)
        elif "TAKE_PROFIT" in order_type or reduce_only:
            tp_orders.append(row)
        else:
            other_orders.append(row)
    return {
        "stop_orders": stop_orders,
        "tp_orders": tp_orders,
        "other_orders": other_orders,
        "wrong_side_orders": wrong_side_orders,
        "stop_count": len(stop_orders),
        "tp_count": len(tp_orders),
        "other_count": len(other_orders),
        "wrong_side_count": len(wrong_side_orders),
        "current_stop": None,
    }


def stop_trigger(order: dict[str, Any]) -> Decimal:
    return dec(order.get("stopPrice") or order.get("triggerPrice") or order.get("price"), "0")


def best_current_stop(side: str, stop_orders: list[dict[str, Any]]) -> str | None:
    triggers = [stop_trigger(row) for row in stop_orders]
    triggers = [value for value in triggers if value > 0]
    if not triggers:
        return None
    if side == "long":
        return str(max(triggers))
    if side == "short":
        return str(min(triggers))
    return str(triggers[0])


def stop_protects_plan(side: str, stop_price: Decimal, plan_stop: Decimal, tick_size: Decimal = Decimal("0")) -> bool:
    if stop_price <= 0 or plan_stop <= 0:
        return False
    tolerance = tick_size if tick_size > 0 else Decimal("0")
    if side == "long":
        return stop_price + tolerance >= plan_stop
    if side == "short":
        return stop_price - tolerance <= plan_stop
    return False


def lifecycle_state(
    plan: dict[str, Any] | None,
    position: dict[str, Any],
    protection: dict[str, Any],
    symbol_rules: dict[str, dict[str, Decimal]],
    settings: dict[str, Any] | None = None,
) -> tuple[str, list[str]]:
    reasons = []
    if plan is None:
        return "UNMATCHED_EXCHANGE_POSITION", ["no_v4_plan_for_exchange_position"]
    symbol = str(position.get("symbol") or "").upper()
    side = side_from_amt(dec(position.get("positionAmt")))
    plan_side = str(plan.get("side") or "").lower()
    if protection.get("wrong_side_count", 0) > 0:
        reasons.append("wrong_side_protection_order")
    if protection.get("stop_count", 0) <= 0:
        reasons.append("missing_stop_order")
    else:
        override = manual_stop_override_for(settings, symbol)
        plan_stop = dec(override.get("stopPrice") or override.get("stop") or plan.get("initial_stop") or plan.get("stop"), "0")
        stop_orders = protection.get("stop_orders") if isinstance(protection.get("stop_orders"), list) else []
        tick_size = (symbol_rules.get(symbol) or {}).get("tick_size", Decimal("0"))
        has_protective_stop = any(stop_protects_plan(side, stop_trigger(row), plan_stop, tick_size) for row in stop_orders)
        if plan_stop > 0 and not has_protective_stop:
            reasons.append("stop_worse_than_plan")
    mirror_cfg = (
        settings.get("profit_lock_mirror")
        if isinstance(settings, dict)
        and isinstance(settings.get("profit_lock_mirror"), dict)
        else {}
    )
    trail_cfg = (
        mirror_cfg.get("strategy_trail")
        if isinstance(mirror_cfg.get("strategy_trail"), dict)
        else {}
    )
    strategy_version = str(
        plan.get("strategy_version") or plan.get("strategy_source") or ""
    )
    trail_exit_owner = bool(
        str(plan.get("exit_policy_id") or "") == "profit_lock_trail_v1"
        and trail_cfg.get("enabled") is True
        and trail_cfg.get("validated") is True
        and strategy_version
        in {str(value) for value in (trail_cfg.get("strategy_versions") or [])}
        and isinstance(settings, dict)
        and settings.get("apply_stop_update_enabled") is True
        and mirror_cfg.get("apply_stop_update") is True
    )
    if protection.get("tp_count", 0) <= 0 and not trail_exit_owner:
        reasons.append("missing_tp_order")
    if reasons:
        stop_orders = protection.get("stop_orders") if isinstance(protection.get("stop_orders"), list) else []
        if reasons == ["stop_worse_than_plan"] and any(str(row.get("clientAlgoId") or "").startswith("v4es_") for row in stop_orders):
            return "EMERGENCY_STOP_ONLY", reasons
        if plan_side and plan_side != side and protection.get("stop_count", 0) > 0:
            return "EMERGENCY_STOP_ONLY", sorted(set(reasons + ["plan_side_mismatch_stop_only"]))
        return "OPEN_UNPROTECTED", reasons
    if trail_exit_owner:
        return "PROTECTED_OPEN", ["stop_and_strategy_trail_seen"]
    return "PROTECTED_OPEN", ["stop_and_tp_seen"]


def build_state(
    position: dict[str, Any],
    plan: dict[str, Any] | None,
    open_orders: list[dict[str, Any]],
    symbol_rules: dict[str, dict[str, Decimal]],
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    symbol = str(position.get("symbol") or "").upper()
    amount = dec(position.get("positionAmt"))
    side = side_from_amt(amount)
    protection = classify_orders(symbol, open_orders, side)
    protection["current_stop"] = best_current_stop(side, protection.get("stop_orders") or [])
    if protection.get("current_stop") is None and plan:
        protection["current_stop"] = str(plan.get("stop") or "")
    state, reasons = lifecycle_state(plan, position, protection, symbol_rules, settings)
    plan_snapshot = dict(plan or {})
    override = manual_stop_override_for(settings, symbol)
    if override:
        plan_snapshot["manual_stop_override"] = override
    if plan_snapshot and "initial_stop" not in plan_snapshot:
        plan_snapshot["initial_stop"] = plan_snapshot.get("stop")
    recovered = bool(plan_snapshot.get("_recovered_from_order_intent"))
    if recovered and "recovered_plan_source" not in plan_snapshot:
        plan_snapshot["recovered_plan_source"] = "runtime/order_intents.jsonl"
    if recovered and state == "PROTECTED_OPEN":
        reasons = [*reasons, "plan_recovered_from_order_intent"]
    cpc_recovered = bool(plan_snapshot.get("_recovered_from_cpc_portfolio"))
    if cpc_recovered and "recovered_plan_source" not in plan_snapshot:
        plan_snapshot["recovered_plan_source"] = "research_lab/runtime/cpc_runtime.sqlite3+cpc_artifacts"
    if cpc_recovered and state == "PROTECTED_OPEN":
        reasons = [*reasons, "plan_recovered_from_cpc_portfolio"]
    return {
        "updated_at": utc_now(),
        "version": "execution_v4_lifecycle_reconcile_v1",
        "state": state,
        "state_reasons": reasons,
        "position_open": True,
        "symbol": symbol,
        "engine": plan_snapshot.get("engine"),
        "timeframe": plan_snapshot.get("timeframe"),
        "side": side,
        "position": {
            "symbol": symbol,
            "side": side,
            "positionAmt": str(position.get("positionAmt")),
            "entryPrice": str(position.get("entryPrice")),
            "markPrice": str(position.get("markPrice")),
            "unRealizedProfit": str(position.get("unRealizedProfit")),
            "leverage": position.get("leverage"),
            "marginType": position.get("marginType"),
            "notional": position.get("notional"),
        },
        "plan_snapshot": plan_snapshot,
        "protection": protection,
        "execution_ready": False,
        "apply_stop_update": False,
    }


def retry_private_read(label: str, fn: Any, attempts: int, delay_seconds: float) -> dict[str, Any]:
    last: dict[str, Any] = {}
    errors: list[Any] = []
    for attempt in range(1, max(1, attempts) + 1):
        last = fn()
        if last.get("ok"):
            if attempt > 1:
                last = dict(last)
                last["retry_attempt"] = attempt
                last["retry_recovered"] = True
            return last
        errors.append(last.get("error"))
        if attempt < attempts:
            time.sleep(max(0.0, delay_seconds))
    if isinstance(last, dict):
        last = dict(last)
        last["retry_attempts"] = max(1, attempts)
        last["retry_errors"] = errors[-3:]
        last["read_label"] = label
    return last


def account_position_rows(account_res: dict[str, Any]) -> list[dict[str, Any]]:
    data = account_res.get("data") if isinstance(account_res, dict) else None
    rows = data.get("positions") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return []
    out = []
    for row in rows:
        if not isinstance(row, dict) or dec(row.get("positionAmt")) == 0:
            continue
        item = dict(row)
        item.setdefault("entryPrice", row.get("entryPrice"))
        item.setdefault("markPrice", row.get("markPrice"))
        item.setdefault("unRealizedProfit", row.get("unrealizedProfit") or row.get("unRealizedProfit"))
        out.append(item)
    return out


def read_exchange(settings: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    if not settings.get("private_read_enabled", True):
        return [], [], {"ok": False, "reason": "private_read_disabled"}
    client = BinanceClient(settings)
    if not client.has_credentials():
        return [], [], {"ok": False, "reason": "missing_binance_api_credentials", "env_file": settings.get("env_file")}
    read_cfg = settings.get("private_read_retry") if isinstance(settings.get("private_read_retry"), dict) else {}
    attempts = int(read_cfg.get("attempts") or 3)
    delay_seconds = float(read_cfg.get("delay_seconds") or 0.35)
    pos_res = retry_private_read("position_risk", client.position_risk, attempts, delay_seconds)
    order_res = retry_private_read("open_orders", client.open_orders, attempts, delay_seconds)
    algo_res = retry_private_read("open_algo_orders", client.open_algo_orders, attempts, delay_seconds)
    account_res: dict[str, Any] | None = None
    positions = pos_res.get("data") if pos_res.get("ok") and isinstance(pos_res.get("data"), list) else []
    account_positions: list[dict[str, Any]] = []
    if not positions and not pos_res.get("ok"):
        account_res = retry_private_read("account", client.account, attempts, delay_seconds)
        account_positions = account_position_rows(account_res)
        if account_positions:
            positions = account_positions
    open_orders = order_res.get("data") if order_res.get("ok") and isinstance(order_res.get("data"), list) else []
    algo_orders = algo_res.get("data") if algo_res.get("ok") and isinstance(algo_res.get("data"), list) else []
    open_positions = [p for p in positions if dec(p.get("positionAmt")) != 0]
    position_status = {"ok": pos_res.get("ok"), "http_status": pos_res.get("http_status"), "error": pos_res.get("error")}
    if pos_res.get("retry_recovered"):
        position_status["retry_recovered"] = True
        position_status["retry_attempt"] = pos_res.get("retry_attempt")
    if account_positions:
        position_status["fallback_ok"] = True
        position_status["fallback_source"] = "account.positions"
    return open_positions, open_orders + algo_orders, {
        "position_risk": position_status,
        "account_positions_fallback": {"ok": bool(account_positions), "count": len(account_positions)} if account_res is not None else None,
        "open_orders": {"ok": order_res.get("ok"), "http_status": order_res.get("http_status"), "error": order_res.get("error"), "retry_recovered": order_res.get("retry_recovered"), "retry_attempt": order_res.get("retry_attempt")},
        "open_algo_orders": {"ok": algo_res.get("ok"), "http_status": algo_res.get("http_status"), "error": algo_res.get("error"), "retry_recovered": algo_res.get("retry_recovered"), "retry_attempt": algo_res.get("retry_attempt")},
        "private_read_retry": {"attempts": attempts, "delay_seconds": delay_seconds},
    }


def previous_open_states(state_path: Path) -> list[dict[str, Any]]:
    previous = read_json(state_path, {})
    if not isinstance(previous, dict):
        return []
    rows = previous.get("positions")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict) and row.get("position_open")]


def exclude_verified_closed_successor_states(
    previous: list[dict[str, Any]], open_orders: list[dict[str, Any]], ledger_path: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """A durable closed owner supersedes its cached open projection, not a live position.

    Caller requires successful current empty private position/order reads. Never
    create a ledger, release a reservation, or cancel an order here. The existing
    publication epoch checks the same ledger again before publishing this view.
    """
    evidence: dict[str, Any] = {"resolved": [], "authority": "EXISTING_CLOSED_OWNER_AND_CURRENT_EMPTY_PRIVATE_READS"}
    if not ledger_path.is_file() or len(previous) > 64:
        return previous, dict(evidence, state="UNAVAILABLE")
    keep = []
    try:
        with closing(sqlite3.connect(ledger_path.resolve().as_uri()+"?mode=ro", uri=True, timeout=1)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            for row in previous:
                plan = row.get("plan_snapshot") or {}
                cid = plan.get("candidate_id")
                if (plan.get("engine") != "cpc_successor_entry_v2" or not isinstance(cid, str)
                        or type(plan.get("entry_order_id")) is not int
                        or not isinstance(plan.get("plan_hash"), str) or not plan["plan_hash"]
                        or not isinstance(row.get("symbol"), str) or not row["symbol"]
                        or row.get("side") not in ("long", "short")
                        or any(o.get("symbol") == row.get("symbol") for o in open_orders)):
                    keep.append(row); continue
                record = db.execute("SELECT state,payload FROM reservations WHERE candidate=?", (cid,)).fetchone()
                if record is None or record[0] != "CLOSED" or len(record[1].encode()) > 262144:
                    keep.append(row); continue
                owner = json.loads(record[1]); entry = owner.get("entry_order") or {}
                source = owner.get("signal_plan") or {}; progress = owner.get("exit_progress") or {}
                qty = dec(entry.get("executedQty"))
                exits = progress.get("exit_orders") or []
                conserved = (qty.is_finite() and qty > 0 and progress.get("closure_ready") is True
                    and progress.get("flat") is True and not progress.get("pending_child_order_ids")
                    and dec(progress.get("original_quantity")) == qty and dec(progress.get("exited_quantity")) == qty
                    and dec(progress.get("remaining_quantity")) == 0 and bool(exits)
                    and len({e.get("orderId") for e in exits}) == len(exits)
                    and all(e.get("symbol") == row.get("symbol") and e.get("status") == "FILLED"
                        and e.get("reduceOnly") in (True, "true") and e.get("positionSide", "BOTH") == "BOTH"
                        and e.get("side") == ("SELL" if entry.get("side") == "BUY" else "BUY") for e in exits)
                    and sum((dec(e.get("executedQty")) for e in exits), Decimal(0)) == qty)
                exact = (owner.get("candidate_id") == cid == source.get("candidate_id")
                    and source.get("plan_hash") == plan.get("plan_hash")
                    and source.get("symbol") == entry.get("symbol") == row.get("symbol")
                    and source.get("side") == row.get("side")
                    and entry.get("side") == ("BUY" if row.get("side") == "long" else "SELL")
                    and entry.get("orderId") == plan.get("entry_order_id"))
                active = db.execute("SELECT 1 FROM reservations WHERE symbol=? AND state NOT IN "
                    "('CLOSED','EXPIRED_UNSENT','TERMINAL_REJECTED','TERMINAL_ZERO_FILL') LIMIT 1",
                    (row.get("symbol"),)).fetchone()
                if not (conserved and exact) or active is not None:
                    keep.append(row); continue
                evidence["resolved"].append({"candidate_id": cid, "entry_order_id": entry["orderId"],
                    "symbol": row["symbol"], "closure_ready": True,
                    "owner_payload_sha256": hashlib.sha256(record[1].encode()).hexdigest()})
            db.rollback()
    except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, ArithmeticError) as exc:
        # Uncertain ownership preserves the old read guard, never fabricates flatness.
        return previous, dict(evidence, resolved=[], state="UNAVAILABLE", error_type=type(exc).__name__)
    return keep, dict(evidence, state="RESOLVED" if evidence["resolved"] else "NO_VERIFIED_CLOSED_OWNER")


def validate_closed_owner_projection(ledger_path: Path, guard: dict[str, Any] | None) -> None:
    """Check only consumed closed owners again under the existing publication lock.

    ReadEpoch intentionally ignores unrelated cold history; this projection now
    consumes a few exact closed identities, which therefore need their own read
    witness. No full historical ledger becomes a live publication dependency.
    """
    evidence = (guard or {}).get("closed_owner_projection") or {}
    resolved = evidence.get("resolved") or []
    if not resolved: return
    try:
        with closing(sqlite3.connect(ledger_path.resolve().as_uri()+"?mode=ro", uri=True, timeout=1)) as db:
            db.execute("PRAGMA query_only=ON"); db.execute("BEGIN")
            for item in resolved:
                record = db.execute("SELECT state,payload FROM reservations WHERE candidate=?", (item["candidate_id"],)).fetchone()
                active = db.execute("SELECT 1 FROM reservations WHERE symbol=? AND state NOT IN "
                    "('CLOSED','EXPIRED_UNSENT','TERMINAL_REJECTED','TERMINAL_ZERO_FILL') LIMIT 1", (item["symbol"],)).fetchone()
                if (record is None or record[0] != "CLOSED" or active is not None
                        or hashlib.sha256(record[1].encode()).hexdigest() != item["owner_payload_sha256"]):
                    raise SnapshotSuperseded("closed_owner_projection_changed")
            db.rollback()
    except (sqlite3.Error, OSError, ValueError, TypeError, KeyError) as exc:
        raise SnapshotSuperseded("closed_owner_projection_witness_unavailable") from exc


def hold_transient_empty_position_read(
    state_path: Path,
    positions: list[dict[str, Any]],
    open_orders: list[dict[str, Any]],
    exchange_status: dict[str, Any],
    owner_ledger_path: Path | None = None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any] | None]:
    previous = previous_open_states(state_path)
    if not previous:
        return False, [], None
    position_status = exchange_status.get("position_risk") if isinstance(exchange_status.get("position_risk"), dict) else {}
    order_status = exchange_status.get("open_orders") if isinstance(exchange_status.get("open_orders"), dict) else {}
    algo_status = exchange_status.get("open_algo_orders") if isinstance(exchange_status.get("open_algo_orders"), dict) else {}
    account_fallback = exchange_status.get("account_positions_fallback") if isinstance(exchange_status.get("account_positions_fallback"), dict) else {}
    position_read_ok = bool(position_status.get("ok") or (position_status.get("fallback_ok") and account_fallback.get("ok")))
    private_read_incomplete = not (position_read_ok and order_status.get("ok") and algo_status.get("ok"))
    closed_owner_evidence = None
    if not positions and not private_read_incomplete and owner_ledger_path is not None:
        previous, closed_owner_evidence = exclude_verified_closed_successor_states(previous, open_orders, owner_ledger_path)
        if not previous:
            return False, [], {"active": False, "reason": "previous_successor_owner_verified_closed",
                               "closed_owner_projection": closed_owner_evidence}
    empty_position_with_orders = not positions and bool(open_orders)
    empty_position_after_previous_open = not positions and bool(previous)
    previous_hold_count = max(int(row.get("stale_empty_read_hold_count") or 0) for row in previous) if previous else 0
    empty_hold_limit = 6
    if (
        empty_position_after_previous_open
        and not private_read_incomplete
        and previous_hold_count >= empty_hold_limit
    ):
        return False, [], None
    if not (private_read_incomplete or empty_position_with_orders or empty_position_after_previous_open):
        return False, [], None
    now = utc_now()
    held: list[dict[str, Any]] = []
    for row in previous:
        item = dict(row)
        reasons = list(item.get("state_reasons") or [])
        reasons.append(
            "private_exchange_read_incomplete"
            if private_read_incomplete
            else "transient_empty_position_read_after_previous_open"
        )
        previous_state = str(item.get("state") or "")
        item.update({
            "updated_at": now,
            "state_reasons": reasons,
            "execution_ready": False,
            "apply_stop_update": False,
            "stale_exchange_read": True,
            "read_health": {
                "state": "STALE_PRIVATE_READ",
                "previous_state_preserved": previous_state,
                "reason": "private_exchange_read_incomplete" if private_read_incomplete else "transient_empty_position_read_after_previous_open",
                "position_read_ok": position_read_ok,
                "open_orders_ok": bool(order_status.get("ok")),
                "open_algo_orders_ok": bool(algo_status.get("ok")),
            },
            "stale_empty_read_hold_count": previous_hold_count + 1 if empty_position_after_previous_open else previous_hold_count,
        })
        held.append(item)
    guard = {
        "active": True,
        "reason": (
            "private_exchange_read_incomplete"
            if private_read_incomplete
            else "position_risk_returned_empty_after_previous_open"
        ),
        "previous_open_position_count": len(previous),
        "current_open_position_count": len(positions),
        "open_order_count": len(open_orders),
        "held_position_count": len(held),
        "stale_empty_read_hold_count": previous_hold_count + 1 if empty_position_after_previous_open else previous_hold_count,
        "empty_hold_limit": empty_hold_limit,
        "position_risk_ok": bool(position_status.get("ok")),
        "position_read_ok": position_read_ok,
        "position_read_fallback_ok": bool(position_status.get("fallback_ok") and account_fallback.get("ok")),
        "open_orders_ok": bool(order_status.get("ok")),
        "open_algo_orders_ok": bool(algo_status.get("ok")),
    }
    if closed_owner_evidence is not None:
        guard["closed_owner_projection"] = closed_owner_evidence
    return True, held, guard


def main() -> int:
    deferred='--read-outside-write-lock' in sys.argv[1:]
    settings = read_json(ROOT / "config" / "settings.json", {})
    lifecycle_cfg = settings.get("lifecycle") or {}
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    reports = Path(settings.get("reports_dir") or ROOT / "reports")
    positions_dir = Path(lifecycle_cfg.get("positions_dir") or runtime / "positions")
    state_path = Path(lifecycle_cfg.get("state_path") or runtime / "positions_state.json")
    report_path = Path(lifecycle_cfg.get("report_path") or reports / "latest_lifecycle_reconcile.json")

    epoch=None
    if deferred:
        activation=read_json(ROOT/'config/successor_demo_activation_v2.json',{})
        if activation.get('execution_authority')!='V4_DEMO_SUCCESSOR_V2':
            raise ValueError('deferred_lifecycle_requires_current_successor_owner')
        epoch=ReadEpoch([ROOT/'config/settings.json',ROOT/'config/successor_demo_activation_v2.json',
            runtime/'order_intents.jsonl',runtime/'manual_stop_overrides.json',state_path],
            runtime/'successor_reservations_v2.sqlite3')
        if read_json(ROOT/'config/settings.json',{})!=settings:
            epoch.close()
            raise SnapshotSuperseded('settings_changed_before_read_epoch')

    plans = load_plans(settings)
    intent_plans = load_intent_plans(runtime)
    cpc_plans, cpc_ownership = load_cpc_owned_plans(ROOT.parent)
    symbol_rules = load_symbol_rules(settings)
    positions, open_orders, exchange_status = read_exchange(settings)
    hold_empty_read, held_states, empty_read_guard = hold_transient_empty_position_read(
        state_path,
        positions,
        open_orders,
        exchange_status,
        owner_ledger_path=runtime / "successor_reservations_v2.sqlite3",
    )
    states = []
    if hold_empty_read:
        states = held_states
    else:
        for position in positions:
            plan = find_cpc_owned_plan(position, cpc_plans)
            if plan is None:
                plan = find_order_bound_intent_plan(position, intent_plans, open_orders)
            if plan is None:
                plan = find_entry_bound_intent_plan(position, intent_plans)
            if plan is None:
                plan = find_plan(position, plans)
            if plan is None:
                plan = find_recovered_intent_plan(position, intent_plans)
            state = build_state(position, plan, open_orders, symbol_rules, settings)
            states.append(state)
    if empty_read_guard:
        exchange_status["empty_position_read_guard"] = empty_read_guard

    report = {
        "updated_at": utc_now(),
        "version": "execution_v4_lifecycle_reconcile_v1",
        "closed_owner_projection_contract": CLOSED_OWNER_PROJECTION_CONTRACT,
        "mode": settings.get("mode"),
        "environment": settings.get("environment"),
        "base_url": settings.get("base_url"),
        "private_read_enabled": settings.get("private_read_enabled"),
        "order_submit_enabled": settings.get("order_submit_enabled"),
        "apply_stop_update_enabled": settings.get("apply_stop_update_enabled"),
        "exchange_status": exchange_status,
        "state_write_skipped": bool(hold_empty_read),
        "state_write_skip_reason": "transient_empty_position_read_guard" if hold_empty_read else None,
        "plan_count": len(plans),
        "intent_plan_count": len(intent_plans),
        "cpc_owned_plan_count": len(cpc_plans),
        "cpc_ownership": cpc_ownership,
        "open_position_count": len(states) if hold_empty_read else len(positions),
        "open_order_count": len(open_orders),
        "open_orders": open_orders,
        "tracked_count": len(states),
        "positions": states,
    }
    state_payload = {
        "schema_version": "execution_v4_positions_state_v1",
        "closed_owner_projection_contract": CLOSED_OWNER_PROJECTION_CONTRACT,
        "source_layer": "execution_v4",
        "producer": "lifecycle_reconcile_once.py",
        "generated_at": report["updated_at"],
        "updated_at": report["updated_at"],
        "open_position_count": len(states) if hold_empty_read else len(positions),
        "open_order_count": len(open_orders),
        "stale_exchange_read_guard": empty_read_guard,
        "positions": states,
    }
    try:
        with epoch.publish() if epoch else nullcontext():
            validate_closed_owner_projection(runtime / "successor_reservations_v2.sqlite3", empty_read_guard)
            if not hold_empty_read:
                for state in states:
                    atomic_write(positions_dir/state['symbol']/'state.json',state)
            atomic_write(state_path,state_payload)
            report['publication_mode']='VERSION_CHECKED_SHORT_LOCK' if epoch else 'CALLER_OWNED_LOCK'
            atomic_write(runtime / "lifecycle_reconcile.json", report)
            atomic_write(report_path, report)
    except SnapshotSuperseded as exc:
        print(json.dumps(dict(status='READ_SNAPSHOT_SUPERSEDED_NO_PUBLICATION',reason=str(exc))))
        return 75
    finally:
        if epoch:epoch.close()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


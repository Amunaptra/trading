"""Pure-boundary CPC producer for the new Demo execution runtime.

Network reads are caller-owned.  This module converts one current frozen CPC
decision plus measured Demo evidence into an immutable CPCTradeIntent.  Its
only side effects are the durable reservation and accepted-selection records.
It never imports the legacy V4 alpha/order builder.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from .cpc_acceptance import ReservationLedger, estimate_cost_acceptance
from .cpc_demo_decision import decide
from .cpc_demo_geometry import prepare_demo_geometry
from .cpc_execution_contract import _hash, prepare_execution_contract
from .cpc_portfolio_decision import decide_candidate_pool
from .cpc_trade_intent import build_cpc_trade_intent


VERSION = "CPCIntentProducerV1"


def _reject(step: str, value: Any) -> dict[str, Any]:
    reason = value
    if isinstance(value, Mapping):
        reason = value.get("reason") or value.get("reasons") or value.get("status")
    return {"schema_version": VERSION, "status": "REJECTED", "ready": False,
            "failed_step": step, "reason": reason, "intent": None}


def _prepare_candidate_intent(
    *, feature_snapshot: Mapping[str, Any], quote: Mapping[str, Any],
    commission: Mapping[str, Any], symbol_rules: Mapping[str, Any],
    approved_policy: Mapping[str, Any], reservation_ledger: ReservationLedger,
    now_ms: int, candidate: Mapping[str, Any], decision: Mapping[str, Any],
) -> dict[str, Any]:
    decision_time = feature_snapshot.get("decision_time")
    selected = next((row for row in feature_snapshot.get("rows", ())
                     if isinstance(row, Mapping) and row.get("symbol") == candidate["symbol"]), None)
    closed = (selected.get("source_refs") or {}).get("closed_1h") if isinstance(selected, Mapping) else None
    if not isinstance(closed, Mapping):
        return _reject("source_bar", "closed_1h_provenance_missing")
    lineage = {"snapshot_id": feature_snapshot.get("snapshot_id"),
               "symbol": candidate["symbol"], "closed_1h_ref": closed.get("ref"),
               "event_time_ms": closed.get("event_time_ms"),
               "knowledge_time_ms": closed.get("knowledge_time_ms")}
    try:
        lineage_raw = json.dumps(lineage, sort_keys=True, separators=(",", ":"), allow_nan=False)
        source_bar = {
            "symbol": candidate["symbol"], "close_time": decision_time,
            "received_at_ms": closed["knowledge_time_ms"],
            "market_environment": "binance_usdm_public",
            "source_ref": "cpc-snapshot-lineage:" + hashlib.sha256(lineage_raw.encode()).hexdigest(),
            "snapshot_source_ref": closed["ref"],
            "public_reference_price": selected["close"],
        }
    except (KeyError, TypeError, ValueError) as exc:
        return _reject("source_bar", str(exc))
    draft = prepare_execution_contract(candidate, feature_snapshot, source_bar, approved_policy)
    if draft.get("status") != "DRAFT_READY":
        return _reject("execution_contract", draft)
    geometry = prepare_demo_geometry(
        draft, quote=quote, rules=symbol_rules, now_ms=now_ms,
        max_quote_age_ms=approved_policy["max_quote_age_ms"],
    )
    if geometry.get("status") != "GEOMETRY_READY":
        return _reject("geometry", geometry)
    plan, geom = draft["plan"], geometry["geometry"]
    cost = estimate_cost_acceptance(
        draft_id=plan["draft_id"], candidate_id=plan["candidate_id"], geometry=geom,
        commission=commission, quote=quote, max_cost_r=approved_policy["max_cost_r"],
        adverse_slippage_band_bp=approved_policy["max_entry_adverse_band_bp"],
        max_demo_spread_bp=approved_policy["max_demo_spread_bp"],
        now_ms=now_ms, max_quote_age_ms=approved_policy["max_quote_age_ms"],
        max_commission_age_ms=approved_policy["max_commission_age_ms"],
    )
    if cost.get("status") != "ACCEPTED":
        return _reject("cost_acceptance", cost)
    geometry_hash = _hash(geom)
    reservation = reservation_ledger.reserve(
        draft_id=plan["draft_id"], candidate_id=plan["candidate_id"],
        geometry_hash=geometry_hash, risk_usdt=geom["stop_risk_usdt"],
        max_positions=approved_policy["max_positions"],
        total_risk_usdt=approved_policy["total_risk_usdt"], accepted_at_ms=now_ms,
    )
    if reservation.get("status") != "ACCEPTED":
        return _reject("portfolio_reservation", reservation)
    evidence = {"draft_id": plan["draft_id"], "candidate_id": plan["candidate_id"],
                "geometry_hash": geometry_hash, "cost_acceptance": cost,
                "portfolio_reservation": reservation}
    built = build_cpc_trade_intent(
        draft=draft, geometry_result=geometry, evidence=evidence, now_ms=now_ms)
    if built.get("status") != "TRADE_INTENT_READY":
        reservation_ledger.transition(
            reference=reservation["reference"], draft_id=plan["draft_id"],
            candidate_id=plan["candidate_id"], to_state="RELEASED", at_ms=now_ms)
        return _reject("trade_intent", built)
    return {"schema_version": VERSION, "status": "TRADE_INTENT_READY", "ready": True,
            "failed_step": None, "reason": None, "intent": built["intent"],
            "decision": decision, "draft": draft, "geometry": geometry,
            "evidence": evidence, "selection": None}


def prepare_cpc_trade_intent_from_snapshot(
    *, feature_snapshot: Mapping[str, Any], quote: Mapping[str, Any],
    commission: Mapping[str, Any], symbol_rules: Mapping[str, Any],
    approved_policy: Mapping[str, Any], reservation_ledger: ReservationLedger,
    now_ms: int, enabled: bool,
) -> dict[str, Any]:
    """Preserved V1 Top-1 intent path."""
    if enabled is not True or approved_policy.get("automatic_execution_enabled") is not True:
        return _reject("authorization", "cpc_demo_automatic_execution_not_enabled")
    if feature_snapshot.get("runtime_authority") not in (None, "NONE"):
        return _reject("authorization", "snapshot_authority_invalid")
    decision_time = feature_snapshot.get("decision_time")
    decision = decide(
        feature_snapshot, decision_time=decision_time,
        last_selected=reservation_ledger.last_selected(),
    )
    if decision.get("status") != "CANDIDATE":
        return _reject("decision", decision)
    return _prepare_candidate_intent(
        feature_snapshot=feature_snapshot, quote=quote, commission=commission,
        symbol_rules=symbol_rules, approved_policy=approved_policy,
        reservation_ledger=reservation_ledger, now_ms=now_ms,
        candidate=decision["candidate"], decision=decision)


def prepare_cpc_portfolio_trade_intent(
    *, feature_snapshot: Mapping[str, Any], candidate: Mapping[str, Any],
    allocation_plan: Mapping[str, Any], quote: Mapping[str, Any],
    commission: Mapping[str, Any], symbol_rules: Mapping[str, Any],
    approved_policy: Mapping[str, Any], reservation_ledger: ReservationLedger,
    now_ms: int, enabled: bool,
) -> dict[str, Any]:
    """Build one V2 intent only for an accepted, identity-bound allocation."""
    if (enabled is not True
            or approved_policy.get("automatic_execution_enabled") is not True
            or approved_policy.get("schema_version") != "CPCPortfolioRiskApprovalCardV2"
            or approved_policy.get("approval_status") != "APPROVED"):
        return _reject("authorization", "cpc_portfolio_automatic_execution_not_enabled")
    if feature_snapshot.get("runtime_authority") not in (None, "NONE"):
        return _reject("authorization", "snapshot_authority_invalid")
    if (allocation_plan.get("schema_version") != "CPCPortfolioAllocationPlanV1"
            or allocation_plan.get("status") != "ALLOCATION_READY"
            or allocation_plan.get("snapshot_id") != feature_snapshot.get("snapshot_id")):
        return _reject("allocation", "allocation_plan_lineage_invalid")
    candidate_id = candidate.get("candidate_id")
    accepted = (allocation_plan.get("allocation") or {}).get("accepted")
    allocation = next((row for row in accepted or ()
                       if isinstance(row, Mapping)
                       and row.get("candidate_id") == candidate_id), None)
    if not isinstance(allocation, Mapping) or allocation.get("allocation_reason") != "ACCEPTED":
        return _reject("allocation", "candidate_not_allocated")
    decision_time = feature_snapshot.get("decision_time")
    pool = decide_candidate_pool(
        feature_snapshot, decision_time=decision_time,
        last_selected=reservation_ledger.last_selected())
    canonical = next((row for row in pool.get("candidates", ())
                      if row.get("candidate_id") == candidate_id), None)
    if not isinstance(canonical, Mapping):
        return _reject("decision", "candidate_not_in_current_pool")
    decision = {"version": pool.get("version"), "status": "ALLOCATED_CANDIDATE",
                "snapshot_id": pool.get("snapshot_id"), "candidate": canonical,
                "allocation_plan_id": allocation_plan.get("allocation_plan_id")}
    return _prepare_candidate_intent(
        feature_snapshot=feature_snapshot, quote=quote, commission=commission,
        symbol_rules=symbol_rules, approved_policy=approved_policy,
        reservation_ledger=reservation_ledger, now_ms=now_ms,
        candidate=canonical, decision=decision)

"""Fail-closed CPC demo producer; no queue-file, network, or exchange writes.

The only side effect is the caller-supplied :class:`ReservationLedger`.  The
snapshot remains research-owned (``runtime_authority`` is neither mutated nor
promoted); this producer adds its own narrowly scoped demo-adapter authority.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from execution_layer_v4.src.cpc_source_contract import register_cpc_v4_source_plan

from .cpc_acceptance import ReservationLedger, estimate_cost_acceptance
from .cpc_demo_decision import decide
from .cpc_demo_geometry import prepare_demo_geometry
from .cpc_execution_contract import _hash, prepare_execution_contract
from .cpc_v4_adapter import EVIDENCE_SCHEMA_VERSION, adapt_cpc_geometry_to_v4_intent

PRODUCER_VERSION = "cpc_demo_queue_producer_v1"
DEMO_AUTHORITY = "CPC_DEMO_ADAPTER"
ENTRY_MODEL = "bounded_marketable_ioc"


def _failed(step: str, value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        reasons = value.get("reasons")
        if not reasons:
            reasons = [value.get("reason") or value.get("status") or "rejected"]
    elif isinstance(value, (list, tuple)):
        reasons = list(value)
    else:
        reasons = [str(value)]
    return {"version": PRODUCER_VERSION, "status": "REJECTED", "ready": False,
            "failed_step": step, "reasons": reasons, "queue_document": None}


def produce_cpc_queue_document(
    *, feature_snapshot: Mapping[str, Any], quote: Mapping[str, Any],
    commission: Mapping[str, Any], symbol_rules: Mapping[str, Any],
    approved_policy: Mapping[str, Any], reservation_ledger: ReservationLedger,
    now_ms: int, last_selected: Mapping[str, int], enabled: bool = False,
) -> dict[str, Any]:
    """Produce one registered CPC V4 plan from current caller-owned evidence.

    ``enabled`` and the policy's ``automatic_execution_enabled`` must both be
    explicitly true. Required policy execution fields have no defaults:
    ``entry_execution_model``, quote/commission maximum ages, adverse band,
    and the complete approved risk-card fields consumed downstream.
    """
    if not isinstance(approved_policy, Mapping):
        return _failed("authorization", "approved_policy_missing")
    if enabled is not True or approved_policy.get("automatic_execution_enabled") is not True:
        return _failed("authorization", "cpc_demo_automatic_execution_not_enabled")
    if approved_policy.get("entry_execution_model") != ENTRY_MODEL:
        return _failed("authorization", "unsupported_entry_execution_model")
    if not isinstance(feature_snapshot, Mapping):
        return _failed("decision", "feature_snapshot_missing")
    # Research authority is preserved, never silently upgraded by this adapter.
    if feature_snapshot.get("runtime_authority") not in (None, "NONE"):
        return _failed("authorization", "snapshot_runtime_authority_not_none")
    decision_time = feature_snapshot.get("decision_time")
    decision = decide(feature_snapshot, decision_time=decision_time, last_selected=last_selected)
    if decision.get("status") != "CANDIDATE":
        return _failed("decision", decision)
    candidate = decision["candidate"]
    selected = next((row for row in feature_snapshot.get("rows", ())
                     if isinstance(row, Mapping) and row.get("symbol") == candidate["symbol"]), None)
    if not isinstance(selected, Mapping):
        return _failed("source_bar", "selected_row_missing")
    closed = (selected.get("source_refs") or {}).get("closed_1h")
    if not isinstance(closed, Mapping):
        return _failed("source_bar", "closed_1h_provenance_missing")
    lineage = {"snapshot_id": feature_snapshot.get("snapshot_id"),
               "symbol": candidate["symbol"], "closed_1h_ref": closed.get("ref"),
               "event_time_ms": closed.get("event_time_ms"),
               "knowledge_time_ms": closed.get("knowledge_time_ms")}
    try:
        lineage_raw = json.dumps(lineage, sort_keys=True, separators=(",", ":"), allow_nan=False)
        source_ref = "cpc-snapshot-lineage:" + hashlib.sha256(lineage_raw.encode()).hexdigest()
        source_bar = {
            "symbol": candidate["symbol"], "close_time": decision_time,
            "received_at_ms": closed["knowledge_time_ms"],
            "market_environment": "binance_usdm_public", "source_ref": source_ref,
            "snapshot_source_ref": closed["ref"], "public_reference_price": selected["close"],
        }
    except (KeyError, TypeError, ValueError) as exc:
        return _failed("source_bar", exc)
    draft = prepare_execution_contract(candidate, feature_snapshot, source_bar, approved_policy)
    if draft.get("status") != "DRAFT_READY":
        return _failed("execution_contract", draft)
    try:
        geometry = prepare_demo_geometry(
            draft, quote=quote, rules=symbol_rules, now_ms=now_ms,
            max_quote_age_ms=approved_policy["max_quote_age_ms"])
    except (KeyError, TypeError, ValueError) as exc:
        return _failed("geometry", exc)
    if geometry.get("status") != "GEOMETRY_READY":
        return _failed("geometry", geometry)
    plan, geom = draft["plan"], geometry["geometry"]
    try:
        cost = estimate_cost_acceptance(
            draft_id=plan["draft_id"], candidate_id=plan["candidate_id"], geometry=geom,
            commission=commission, quote=quote, max_cost_r=approved_policy["max_cost_r"],
            adverse_slippage_band_bp=approved_policy["max_entry_adverse_band_bp"],
            max_demo_spread_bp=approved_policy["max_demo_spread_bp"],
            now_ms=now_ms, max_quote_age_ms=approved_policy["max_quote_age_ms"],
            max_commission_age_ms=approved_policy["max_commission_age_ms"])
    except (KeyError, TypeError, ValueError) as exc:
        return _failed("cost_acceptance", exc)
    if cost.get("status") != "ACCEPTED":
        return _failed("cost_acceptance", cost)
    geometry_hash = _hash(geom)
    try:
        reservation = reservation_ledger.reserve(
            draft_id=plan["draft_id"], candidate_id=plan["candidate_id"],
            geometry_hash=geometry_hash, risk_usdt=geom["stop_risk_usdt"],
            max_positions=approved_policy["max_positions"],
            total_risk_usdt=approved_policy["total_risk_usdt"], accepted_at_ms=now_ms)
    except (KeyError, TypeError, ValueError) as exc:
        return _failed("portfolio_reservation", exc)
    if reservation.get("status") != "ACCEPTED":
        return _failed("portfolio_reservation", reservation)
    evidence = {"schema_version": EVIDENCE_SCHEMA_VERSION,
                "draft_id": plan["draft_id"], "candidate_id": plan["candidate_id"],
                "geometry_hash": geometry_hash, "cost_acceptance": cost,
                "portfolio_reservation": reservation}
    adapted = adapt_cpc_geometry_to_v4_intent(
        draft=draft, geometry_result=geometry, approval_card=approved_policy,
        evidence=evidence, now_ms=now_ms)
    if adapted.get("status") != "V4_INTENT_READY":
        reservation_ledger.transition(reference=reservation["reference"],
                                      draft_id=plan["draft_id"], candidate_id=plan["candidate_id"],
                                      to_state="RELEASED", at_ms=now_ms)
        return _failed("v4_adapter", adapted)
    # Registration explicitly supports this optional, approved execution model.
    adapted["intent"]["source_plan"]["entry_execution_model"] = ENTRY_MODEL
    registered, reasons = register_cpc_v4_source_plan(adapted["intent"], now_ms)
    if registered is None:
        reservation_ledger.transition(reference=reservation["reference"],
                                      draft_id=plan["draft_id"], candidate_id=plan["candidate_id"],
                                      to_state="RELEASED", at_ms=now_ms)
        return _failed("v4_registration", reasons)
    queue_document = {
        "version": PRODUCER_VERSION, "status": "READY", "ready": True,
        "runtime_authority": feature_snapshot.get("runtime_authority", "NONE"),
        "execution_authority": DEMO_AUTHORITY, "snapshot_id": feature_snapshot["snapshot_id"],
        "decision": decision, "registered_plan": registered, "evidence": evidence,
    }
    return {"version": PRODUCER_VERSION, "status": "READY", "ready": True,
            "failed_step": None, "reasons": [], "queue_document": queue_document}

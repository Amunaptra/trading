"""Pure CPC-to-V4 intent adapter. No IO, no network, no config writes, no
runtime writes and no order submission of any kind.

This module converts an already-validated CPC demo-geometry result
(`cpc_demo_geometry.prepare_demo_geometry`) plus explicit, already-accepted
cost and portfolio-reservation evidence into the V4-consumer-shaped
single-target "intent" that
execution_layer_v4/protect_position_once.py's is_cpc_single_target_source_plan()
recognizes. See docs/ops/CPC_V4_ADAPTER_REVIEW_20260912.md for the
integration boundary this closes and the ones it deliberately leaves open.

Nothing here approves risk, accepts cost, reserves portfolio capacity or
binds a V4 intent to the live queue. Every acceptance the adapter relies on
must arrive as caller-supplied evidence naming its own status, reference and
timestamp; a missing or mismatched field rejects the conversion, it is never
defaulted to "accepted".
"""
from __future__ import annotations

from typing import Any, Mapping

from .cpc_execution_contract import (
    MARGIN_TYPE,
    PURPOSE,
    STOP_ATR,
    TARGET_R,
    VERSION as CONTRACT_VERSION,
    _hash,
    _positive_decimal,
    _positive_int,
    _text,
    validate_approved_risk_card,
)

ADAPTER_VERSION = "cpc_v4_adapter_v2"
EVIDENCE_SCHEMA_VERSION = "cpc_v4_binding_evidence_v1"

# Must stay byte-identical to execution_layer_v4/protect_position_once.py's
# CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION constant. Not imported directly:
# that module imports BinanceClient at module scope and is not importable
# from this package's local, no-network test environment.
CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION = "cpc_single_target_source_plan_v1"

# CPC gets its own engine/timeframe identity here; it is never aliased onto
# an existing execution_layer_v4/src/strategy_source_contracts.py engine.
CPC_V4_ENGINE = "cpc_alpha_program_v1"
CPC_V4_TIMEFRAME = "1h"

_ACCEPTANCE_FIELDS = ("status", "reference", "accepted_at_ms")


def _mapping(value: Any, reason: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(reason)
    return value


def _validate_acceptance(row: Any, key: str, now_ms: int) -> Mapping[str, Any]:
    row = _mapping(row, f"{key}_missing")
    missing = [field for field in _ACCEPTANCE_FIELDS if row.get(field) is None]
    if missing:
        raise ValueError(f"{key}_incomplete:{','.join(missing)}")
    if row.get("status") != "ACCEPTED":
        raise ValueError(f"{key}_not_accepted")
    _text(row["reference"])
    accepted_at = _positive_int(row["accepted_at_ms"])
    if accepted_at > now_ms:
        raise ValueError(f"{key}_accepted_in_future")
    return row


def adapt_cpc_geometry_to_v4_intent(
    *,
    draft: Mapping[str, Any],
    geometry_result: Mapping[str, Any],
    approval_card: Mapping[str, Any] | None,
    evidence: Mapping[str, Any],
    now_ms: int,
) -> dict[str, Any]:
    """Pure conversion: validated draft + geometry + accepted evidence -> V4 intent.

    `draft` is the output of cpc_execution_contract.prepare_execution_contract.
    `geometry_result` is the output of cpc_demo_geometry.prepare_demo_geometry
    for that same draft. `approval_card` is re-validated here (not trusted
    from the plan alone) and cross-checked against the plan's embedded risk
    contract so an approval cannot be swapped after drafting. `evidence` must
    carry its own status/reference/timestamp for cost_acceptance and
    portfolio_reservation, bound to this exact draft, candidate and geometry
    content by hash; a stale or altered geometry payload invalidates
    previously accepted evidence. Nothing is fabricated or defaulted.
    """
    try:
        now = _positive_int(now_ms)

        draft = _mapping(draft, "invalid_draft")
        if draft.get("status") != "DRAFT_READY" or draft.get("executable") is not False:
            raise ValueError("invalid_draft")
        plan = _mapping(draft.get("plan"), "invalid_plan")
        if plan.get("version") != CONTRACT_VERSION or plan.get("purpose") != PURPOSE:
            raise ValueError("invalid_contract_version")
        if plan.get("draft_id") != _hash({k: v for k, v in plan.items() if k != "draft_id"}):
            raise ValueError("draft_hash_mismatch")
        if _positive_decimal(plan.get("stop_atr_multiple")) != STOP_ATR:
            raise ValueError("stop_atr_not_frozen_1_25")
        if _positive_decimal(plan.get("target_r")) != TARGET_R:
            raise ValueError("target_r_not_frozen_2r")

        approved, errors = validate_approved_risk_card(approval_card)
        if approved is None:
            raise ValueError("risk_card_invalid:" + ",".join(errors))
        approval = _mapping(plan.get("approval"), "plan_approval_missing")
        if approval.get("approval_ref") != approved.approval_ref:
            raise ValueError("approval_ref_mismatch")
        risk = _mapping(plan.get("risk_contract"), "plan_risk_contract_missing")
        if (
            _positive_decimal(risk.get("target_risk_usdt")) != approved.target_risk_usdt
            or _positive_decimal(risk.get("total_risk_usdt")) != approved.total_risk_usdt
            or _positive_decimal(risk.get("max_notional_usdt")) != approved.max_notional_usdt
            or int(risk.get("max_positions") or 0) != approved.max_positions
            or int(risk.get("leverage") or 0) != approved.leverage
            or int(risk.get("intent_ttl_seconds") or 0) != approved.intent_ttl_seconds
            or int(risk.get("signal_validity_seconds") or 0) != approved.signal_validity_seconds
            or int(risk.get("entry_attempt_ttl_seconds") or 0) != approved.entry_attempt_ttl_seconds
            or str(risk.get("margin_type") or "") != MARGIN_TYPE
        ):
            raise ValueError("risk_card_plan_mismatch")

        geometry_result = _mapping(geometry_result, "invalid_geometry_result")
        if geometry_result.get("status") != "GEOMETRY_READY" or geometry_result.get("executable") is not False:
            raise ValueError("geometry_not_ready")
        geometry = _mapping(geometry_result.get("geometry"), "geometry_missing")
        draft_id = _text(plan["draft_id"])
        candidate_id = _text(plan["candidate_id"])
        if geometry.get("draft_id") != draft_id or geometry.get("candidate_id") != candidate_id:
            raise ValueError("geometry_plan_identity_mismatch")
        if geometry.get("symbol") != plan.get("symbol") or geometry.get("side") != plan.get("side"):
            raise ValueError("geometry_plan_symbol_side_mismatch")
        if int(geometry.get("target_count") or 0) != 1:
            raise ValueError("geometry_not_single_target")
        side = _text(geometry.get("side"))
        if side not in ("long", "short"):
            raise ValueError("invalid_side")

        expires_at_ms = _positive_int(geometry.get("expires_at_ms"))
        expected_expiry = (_positive_int(plan.get("decision_time")) + 1
                           + approved.signal_validity_seconds * 1000)
        as_of = _positive_int(plan.get("as_of_ms"))
        if expires_at_ms != expected_expiry or now < as_of:
            raise ValueError("geometry_ttl_mismatch")
        if now >= expires_at_ms:
            raise ValueError("geometry_expired")

        entry = _positive_decimal(geometry.get("entry_anchor"))
        stop = _positive_decimal(geometry.get("stop"))
        target = _positive_decimal(geometry.get("target"))
        quantity = _positive_decimal(geometry.get("quantity"))
        if not (stop < entry < target if side == "long" else target < entry < stop):
            raise ValueError("geometry_direction_invalid")
        distance = abs(entry - stop)
        if abs(target - entry) < TARGET_R * distance:
            raise ValueError("geometry_reward_below_2r")
        if quantity * distance > approved.target_risk_usdt or quantity * entry > approved.max_notional_usdt:
            raise ValueError("geometry_exceeds_risk_card")
        if _positive_decimal(geometry.get("target_quantity")) != quantity:
            raise ValueError("geometry_target_quantity_mismatch")

        geometry_hash = _hash(geometry)
        evidence = _mapping(evidence, "invalid_evidence")
        if evidence.get("schema_version") != EVIDENCE_SCHEMA_VERSION:
            raise ValueError("evidence_schema_version_invalid")
        if evidence.get("draft_id") != draft_id or evidence.get("candidate_id") != candidate_id:
            raise ValueError("evidence_identity_mismatch")
        if evidence.get("geometry_hash") != geometry_hash:
            raise ValueError("evidence_geometry_hash_mismatch")
        cost = _validate_acceptance(evidence.get("cost_acceptance"), "cost_acceptance", now)
        portfolio = _validate_acceptance(evidence.get("portfolio_reservation"), "portfolio_reservation", now)
        if any(row["accepted_at_ms"] < as_of for row in (cost, portfolio)):
            raise ValueError("acceptance_predates_snapshot")

        symbol = _text(plan["symbol"]).upper()
        source_plan = {
            "schema_version": CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION,
            "target_count": 1,
            "side": side,
            "stop": geometry["stop"],
            "target": geometry["target"],
            "quantity": geometry["quantity"],
            "entry_anchor": geometry["entry_anchor"],
            "draft_id": draft_id,
            "candidate_id": candidate_id,
            "geometry_hash": geometry_hash,
            "expires_at_ms": min(
                expires_at_ms, now + approved.entry_attempt_ttl_seconds * 1000),
            "cost_acceptance_reference": cost["reference"],
            "portfolio_reservation_reference": portfolio["reference"],
            "approval_ref": approved.approval_ref,
            # Propagated from the already-validated ApprovedRiskCard (via the
            # draft's risk_contract, cross-checked above), never invented
            # here. This is the only place execution sizing/margin-mode
            # identity enters the V4-shaped intent.
            "leverage": approved.leverage,
            "margin_type": MARGIN_TYPE,
        }
        plan_hash = _hash({
            "adapter_version": ADAPTER_VERSION,
            "draft_id": draft_id,
            "candidate_id": candidate_id,
            "geometry_hash": geometry_hash,
            "source_plan_expires_at_ms": source_plan["expires_at_ms"],
        })
        intent = {
            "adapter_version": ADAPTER_VERSION,
            "symbol": symbol,
            "side": side,
            "engine": CPC_V4_ENGINE,
            "timeframe": CPC_V4_TIMEFRAME,
            "plan_hash": plan_hash,
            "candidate_id": candidate_id,
            "draft_id": draft_id,
            "expires_at_ms": source_plan["expires_at_ms"],
            "source_plan": source_plan,
            # Left open deliberately; see docs/ops/CPC_V4_ADAPTER_REVIEW_20260912.md.
            "pending": [
                "engine_allowlist_registration",
                "strategy_source_contract_registration",
                "entry_submission",
                "protection_acceptance",
                "lifecycle_verification",
            ],
        }
        return {"status": "V4_INTENT_READY", "executable": False, "intent": intent, "reasons": []}
    except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
        return {"status": "REJECTED", "executable": False, "intent": None, "reasons": [str(exc)]}

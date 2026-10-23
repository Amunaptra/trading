"""Pure, unbound CPC execution-contract preparation.

This module deliberately emits neither a V4 plan nor an order.  Financial
values have no defaults: an explicit operator-approved card is required before
even an engineering draft can be produced.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping


VERSION = "CPCExecutionContractDraftV2"
PURPOSE = "DRAFT_CPC_EXECUTION_CONTRACT"
NEEDS_APPROVAL = "NEEDS_OPERATOR_RISK_APPROVAL"
STOP_ATR = Decimal("1.25")
TARGET_R = Decimal("2")
HORIZON_HOURS = 24
PUBLIC_ENV = "binance_usdm_public"
MARGIN_TYPE = "ISOLATED"
V1_DECISION_VERSION = "cpc_demo_decision_v1"
V2_DECISION_VERSION = "CPCDemoPortfolioDecisionV2"


@dataclass(frozen=True)
class ApprovedRiskCard:
    target_risk_usdt: Decimal
    total_risk_usdt: Decimal
    max_positions: int
    max_notional_usdt: Decimal
    leverage: int
    intent_ttl_seconds: int
    signal_validity_seconds: int
    entry_attempt_ttl_seconds: int
    max_abs_basis_bp: Decimal
    max_basis_r_fraction: Decimal
    max_cost_r: Decimal
    max_demo_spread_bp: Decimal
    cost_policy_id: str
    approval_ref: str
    approved_by: str
    approved_at: str


def _decimal(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("boolean_is_not_numeric")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("invalid_number") from None
    if not number.is_finite():
        raise ValueError("nonfinite_number")
    return number


def _positive_decimal(value: Any) -> Decimal:
    number = _decimal(value)
    if number <= 0:
        raise ValueError("nonpositive_number")
    return number


def _positive_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("invalid_positive_integer")
    return value


def _text(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing_text")
    return value.strip()


def validate_approved_risk_card(card: Mapping[str, Any] | None) -> tuple[ApprovedRiskCard | None, list[str]]:
    """Validate explicit approval metadata and values without supplying defaults."""
    required = (
        "schema_version", "approval_status", "approval_ref", "approved_by", "approved_at",
        "target_risk_usdt", "total_risk_usdt", "max_positions", "max_notional_usdt",
        "leverage", "margin_type", "intent_ttl_seconds", "max_abs_basis_bp",
        "max_basis_r_fraction", "max_cost_r", "max_demo_spread_bp", "cost_policy_id",
    )
    if not isinstance(card, Mapping):
        return None, list(required)
    missing = [name for name in required if name not in card or card[name] is None]
    if missing:
        return None, missing
    try:
        if card["schema_version"] not in {
            "CPCRiskApprovalCardV1", "CPCPortfolioRiskApprovalCardV2"
        }:
            raise ValueError("schema_version")
        if card["approval_status"] != "APPROVED":
            raise ValueError("approval_status")
        if card["margin_type"] != MARGIN_TYPE:
            raise ValueError("margin_type")
        schema_version = card["schema_version"]
        if schema_version == "CPCPortfolioRiskApprovalCardV2":
            for field in ("signal_validity_seconds", "entry_attempt_ttl_seconds"):
                if card.get(field) is None:
                    raise ValueError(field)
            signal_validity_seconds = _positive_int(card["signal_validity_seconds"])
            entry_attempt_ttl_seconds = _positive_int(card["entry_attempt_ttl_seconds"])
        else:
            # The V1 single-candidate contract had one clock. Preserve that
            # exact behavior only for legacy callers and fixtures.
            signal_validity_seconds = _positive_int(card["intent_ttl_seconds"])
            entry_attempt_ttl_seconds = _positive_int(card["intent_ttl_seconds"])
        if entry_attempt_ttl_seconds > signal_validity_seconds:
            raise ValueError("entry_attempt_ttl_exceeds_signal_validity")
        parsed = ApprovedRiskCard(
            target_risk_usdt=_positive_decimal(card["target_risk_usdt"]),
            total_risk_usdt=_positive_decimal(card["total_risk_usdt"]),
            max_positions=_positive_int(card["max_positions"]),
            max_notional_usdt=_positive_decimal(card["max_notional_usdt"]),
            leverage=_positive_int(card["leverage"]),
            intent_ttl_seconds=_positive_int(card["intent_ttl_seconds"]),
            signal_validity_seconds=signal_validity_seconds,
            entry_attempt_ttl_seconds=entry_attempt_ttl_seconds,
            max_abs_basis_bp=_positive_decimal(card["max_abs_basis_bp"]),
            max_basis_r_fraction=_positive_decimal(card["max_basis_r_fraction"]),
            max_cost_r=_positive_decimal(card["max_cost_r"]),
            max_demo_spread_bp=_positive_decimal(card["max_demo_spread_bp"]),
            cost_policy_id=_text(card["cost_policy_id"]),
            approval_ref=_text(card["approval_ref"]),
            approved_by=_text(card["approved_by"]),
            approved_at=_text(card["approved_at"]),
        )
        if parsed.target_risk_usdt > parsed.total_risk_usdt:
            raise ValueError("target_risk_exceeds_total_risk")
        # V1 used max_positions as both hard and funded capacity.  V2 keeps a
        # separate aggregate-risk cap, so its hard position ceiling may be
        # larger than the number of full-risk slots the aggregate cap funds.
        if (card["schema_version"] == "CPCRiskApprovalCardV1"
                and parsed.target_risk_usdt * parsed.max_positions > parsed.total_risk_usdt):
            raise ValueError("position_risk_capacity_exceeds_total_risk")
    except ValueError as exc:
        return None, [str(exc)]
    return parsed, []


def _hash(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def _fmt(value: Decimal) -> str:
    return format(value.normalize(), "f")


def prepare_execution_contract(
    candidate: Mapping[str, Any],
    snapshot: Mapping[str, Any],
    source_bar: Mapping[str, Any],
    approval_card: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Return a deterministic engineering draft, never an executable intent."""
    approved, errors = validate_approved_risk_card(approval_card)
    if approved is None:
        return {"version": VERSION, "purpose": PURPOSE, "status": NEEDS_APPROVAL,
                "executable": False, "missing_or_invalid": errors, "plan": None}

    try:
        candidate_id = _text(candidate.get("candidate_id"))
        snapshot_id = _text(snapshot.get("snapshot_id"))
        decision_time = _positive_int(candidate.get("decision_time"))
        as_of_ms = _positive_int(candidate.get("as_of_ms"))
        symbol = _text(candidate.get("symbol")).upper()
        side = _text(candidate.get("side")).lower()
        if side not in {"long", "short"}:
            raise ValueError("invalid_side")
        if candidate.get("snapshot_id") != snapshot_id:
            raise ValueError("candidate_snapshot_mismatch")
        if snapshot.get("decision_time") != decision_time or snapshot.get("as_of_ms") != as_of_ms:
            raise ValueError("candidate_snapshot_cutoff_mismatch")
        decision_version = candidate.get("decision_version", V1_DECISION_VERSION)
        if decision_version not in {V1_DECISION_VERSION, V2_DECISION_VERSION}:
            raise ValueError("candidate_decision_version_invalid")
        expected_candidate_id = hashlib.sha256(
            json.dumps([decision_version, snapshot_id, decision_time, symbol],
                       separators=(",", ":")).encode()
        ).hexdigest()
        if candidate_id != expected_candidate_id:
            raise ValueError("candidate_identity_mismatch")
        rows = snapshot.get("rows")
        row = next((item for item in rows if isinstance(item, Mapping) and item.get("symbol") == symbol), None)
        if row is None:
            raise ValueError("candidate_row_missing")
        closed_source = (row.get("source_refs") or {}).get("closed_1h")
        if not isinstance(closed_source, Mapping) or closed_source.get("quality") != "VALID":
            raise ValueError("snapshot_closed_bar_source_invalid")
        if source_bar.get("snapshot_source_ref") != closed_source.get("ref"):
            raise ValueError("source_bar_snapshot_ref_mismatch")
        if source_bar.get("market_environment") != PUBLIC_ENV:
            raise ValueError("source_bar_environment_mismatch")
        if source_bar.get("symbol") != symbol or source_bar.get("close_time") != decision_time:
            raise ValueError("source_bar_identity_mismatch")
        if not isinstance(source_bar.get("source_ref"), str) or not source_bar["source_ref"].strip():
            raise ValueError("source_bar_ref_missing")
        receipt = _positive_int(source_bar.get("received_at_ms"))
        if receipt > as_of_ms:
            raise ValueError("source_bar_after_asof")
        entry = _positive_decimal(source_bar.get("public_reference_price"))
        atr = _positive_decimal(row.get("atr14"))
    except (ValueError, TypeError, StopIteration) as exc:
        return {"version": VERSION, "purpose": PURPOSE, "status": "INVALID_INPUT",
                "executable": False, "reasons": [str(exc)], "plan": None}

    risk_distance = STOP_ATR * atr
    risk_quantity = approved.target_risk_usdt / risk_distance
    notional_quantity = approved.max_notional_usdt / entry
    quantity = min(risk_quantity, notional_quantity)
    notional = quantity * entry
    stop = entry - risk_distance if side == "long" else entry + risk_distance
    target = entry + TARGET_R * risk_distance if side == "long" else entry - TARGET_R * risk_distance
    if min(quantity, notional, stop, target) <= 0:
        return {"version": VERSION, "purpose": PURPOSE, "status": "INVALID_INPUT",
                "executable": False, "reasons": ["nonpositive_proposed_geometry"], "plan": None}

    identity = {
        "version": VERSION, "candidate_id": candidate_id, "snapshot_id": snapshot_id,
        "decision_time": decision_time, "as_of_ms": as_of_ms, "symbol": symbol,
        "side": side, "decision_version": decision_version,
        "source_bar_ref": source_bar["source_ref"],
        "snapshot_source_ref": source_bar["snapshot_source_ref"],
        "approval_ref": approved.approval_ref,
    }
    plan = {
        **identity,
        "purpose": PURPOSE, "executable": False,
        "entry_reference": _fmt(entry), "stop": _fmt(stop), "target": _fmt(target),
        "stop_atr_multiple": _fmt(STOP_ATR), "target_r": _fmt(TARGET_R),
        "horizon_hours": HORIZON_HOURS, "quantity": _fmt(quantity),
        "proposed_notional_usdt": _fmt(notional),
        "proposed_stop_risk_usdt": _fmt(quantity * risk_distance),
        "risk_contract": {
            "target_risk_usdt": _fmt(approved.target_risk_usdt),
            "total_risk_usdt": _fmt(approved.total_risk_usdt),
            "max_positions": approved.max_positions,
            "max_notional_usdt": _fmt(approved.max_notional_usdt),
            "leverage": approved.leverage, "margin_type": MARGIN_TYPE,
            "intent_ttl_seconds": approved.intent_ttl_seconds,
            "signal_validity_seconds": approved.signal_validity_seconds,
            "entry_attempt_ttl_seconds": approved.entry_attempt_ttl_seconds,
        },
        "public_demo_contract": {
            "rebase_policy": "relative_risk_geometry_v1",
            "max_abs_basis_bp": _fmt(approved.max_abs_basis_bp),
            "max_basis_r_fraction": _fmt(approved.max_basis_r_fraction),
            "max_cost_r": _fmt(approved.max_cost_r),
            "max_demo_spread_bp": _fmt(approved.max_demo_spread_bp),
            "cost_policy_id": approved.cost_policy_id,
        },
        "approval": {"approval_ref": approved.approval_ref, "approved_by": approved.approved_by,
                     "approved_at": approved.approved_at},
    }
    # Identity must bind the complete geometry and risk card, not just its label.
    plan["draft_id"] = _hash(plan)
    return {"version": VERSION, "purpose": PURPOSE, "status": "DRAFT_READY",
            "executable": False, "plan": plan}

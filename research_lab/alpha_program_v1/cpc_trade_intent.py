"""Content-addressed CPC alpha intent; never an exchange order request.

This is the ownership boundary between accepted alpha/risk evidence and the
execution runtime.  It deliberately excludes quantity, leverage, margin,
order type, time-in-force, limit price and client-order identifiers.  Those
are selected and validated by execution after this immutable document exists.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from .cpc_execution_contract import _hash


SCHEMA_VERSION = "CPCTradeIntentV2"
STRATEGY_ID = "coordinated_participation_continuation_v1"
STRATEGY_VERSION = "cpc_demo_decision_v1"
EXIT_PROFILE = "fixed_single_2r_24h_v1"
FORBIDDEN_EXECUTION_FIELDS = frozenset({
    "quantity", "target_quantity", "leverage", "margin_type", "order_type",
    "time_in_force", "tif", "limit_price", "client_order_id", "newClientOrderId",
    "reprice_policy", "reduce_only", "position_side",
})


def _decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{field}_invalid")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field}_invalid") from None
    if not number.is_finite() or number <= 0:
        raise ValueError(f"{field}_invalid")
    return number


def _integer(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field}_invalid")
    return value


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}_missing")
    return value.strip()


def _fmt(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _walk_forbidden(value: Any, path: str = "intent") -> list[str]:
    found: list[str] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if key in FORBIDDEN_EXECUTION_FIELDS:
                found.append(child_path)
            found.extend(_walk_forbidden(child, child_path))
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            found.extend(_walk_forbidden(child, f"{path}[{index}]"))
    return found


def _intent_hash(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def validate_cpc_trade_intent(intent: Mapping[str, Any], *, now_ms: int | None = None) -> list[str]:
    """Return fail-closed validation reasons; an empty list means valid."""
    if not isinstance(intent, Mapping):
        return ["intent_not_mapping"]
    errors = _walk_forbidden(intent)
    required = {
        "schema_version", "intent_id", "intent_revision", "candidate_id",
        "snapshot_id", "symbol", "side", "strategy", "created_at_ms",
        "valid_until_ms", "alpha_plan", "acceptance", "provenance",
    }
    missing = sorted(required - set(intent))
    if missing:
        errors.extend(f"missing:{name}" for name in missing)
        return errors
    try:
        if intent["schema_version"] != SCHEMA_VERSION:
            raise ValueError("schema_version_invalid")
        if intent["intent_revision"] != 1:
            raise ValueError("intent_revision_invalid")
        _text(intent["candidate_id"], "candidate_id")
        _text(intent["snapshot_id"], "snapshot_id")
        symbol = _text(intent["symbol"], "symbol")
        if symbol != symbol.upper() or not symbol.endswith("USDT"):
            raise ValueError("symbol_invalid")
        if intent["side"] not in ("LONG", "SHORT"):
            raise ValueError("side_invalid")
        created = _integer(intent["created_at_ms"], "created_at_ms")
        valid_until = _integer(intent["valid_until_ms"], "valid_until_ms")
        if valid_until <= created:
            raise ValueError("validity_window_invalid")
        if now_ms is not None and (_integer(now_ms, "now_ms") < created or now_ms >= valid_until):
            raise ValueError("intent_not_current")
        strategy = intent["strategy"]
        if (not isinstance(strategy, Mapping)
                or strategy.get("strategy_id") != STRATEGY_ID
                or strategy.get("strategy_version") != STRATEGY_VERSION
                or strategy.get("setup_id") != intent["candidate_id"]):
            raise ValueError("strategy_identity_invalid")
        plan = intent["alpha_plan"]
        if not isinstance(plan, Mapping):
            raise ValueError("alpha_plan_invalid")
        zone = plan.get("desired_entry_zone")
        if not isinstance(zone, Mapping):
            raise ValueError("entry_zone_invalid")
        low = _decimal(zone.get("min_price"), "entry_zone_min")
        high = _decimal(zone.get("max_price"), "entry_zone_max")
        if low > high:
            raise ValueError("entry_zone_invalid")
        if plan.get("entry_zone_model") != "demo_rebased_anchor_cost_band_v2":
            raise ValueError("entry_zone_model_invalid")
        anchor = _decimal(plan.get("entry_anchor"), "entry_anchor")
        if anchor < low or anchor > high:
            raise ValueError("entry_anchor_outside_zone")
        invalidation = _decimal(plan.get("invalidation_price"), "invalidation_price")
        if intent["side"] == "LONG" and invalidation >= low:
            raise ValueError("long_invalidation_not_below_zone")
        if intent["side"] == "SHORT" and invalidation <= high:
            raise ValueError("short_invalidation_not_above_zone")
        if _decimal(plan.get("max_acceptable_execution_cost_r"), "max_cost_r") >= 1:
            raise ValueError("max_cost_r_invalid")
        if plan.get("exit_profile") != EXIT_PROFILE:
            raise ValueError("exit_profile_invalid")
        objective = plan.get("exit_objective")
        if not isinstance(objective, Mapping) or objective != {
            "stop_atr_multiple": "1.25", "target_r": "2", "horizon_hours": 24,
        }:
            raise ValueError("exit_objective_invalid")
        risk = plan.get("risk_budget_request")
        if not isinstance(risk, Mapping):
            raise ValueError("risk_budget_request_invalid")
        _text(risk.get("reservation_id"), "reservation_id")
        _decimal(risk.get("max_loss_usdt"), "max_loss_usdt")
        _decimal(risk.get("max_notional_usdt"), "max_notional_usdt")
        acceptance = intent["acceptance"]
        if not isinstance(acceptance, Mapping):
            raise ValueError("acceptance_invalid")
        _text(acceptance.get("cost_reference"), "cost_reference")
        _text(acceptance.get("portfolio_reservation_reference"), "portfolio_reservation_reference")
        provenance = intent["provenance"]
        if not isinstance(provenance, Mapping):
            raise ValueError("provenance_invalid")
        for field in ("feature_snapshot_ref", "closed_bar_ref", "source_bar_ref",
                      "cost_geometry_hash", "risk_approval_ref"):
            _text(provenance.get(field), field)
        unhashed = dict(intent)
        supplied_id = _text(unhashed.pop("intent_id"), "intent_id")
        if supplied_id != _intent_hash(unhashed):
            raise ValueError("intent_hash_mismatch")
    except (KeyError, TypeError, ValueError) as exc:
        errors.append(str(exc))
    return errors


def build_cpc_trade_intent(
    *, draft: Mapping[str, Any], geometry_result: Mapping[str, Any],
    evidence: Mapping[str, Any], now_ms: int,
) -> dict[str, Any]:
    """Bind accepted CPC alpha semantics into a content-addressed intent.

    The existing draft/geometry are treated only as evidence inputs.  Their
    execution-owned fields are intentionally not copied into the returned
    intent.  A later V4 planner must independently derive and validate them.
    """
    try:
        now = _integer(now_ms, "now_ms")
        if not isinstance(draft, Mapping) or draft.get("status") != "DRAFT_READY":
            raise ValueError("draft_not_ready")
        plan = draft.get("plan")
        geometry = geometry_result.get("geometry") if isinstance(geometry_result, Mapping) else None
        if not isinstance(plan, Mapping) or not isinstance(geometry, Mapping):
            raise ValueError("geometry_not_ready")
        if geometry_result.get("status") != "GEOMETRY_READY":
            raise ValueError("geometry_not_ready")
        if (geometry.get("draft_id") != plan.get("draft_id")
                or geometry.get("candidate_id") != plan.get("candidate_id")):
            raise ValueError("geometry_identity_mismatch")
        geometry_hash = _hash(geometry)
        if not isinstance(evidence, Mapping):
            raise ValueError("acceptance_missing")
        if (evidence.get("draft_id") != plan.get("draft_id")
                or evidence.get("candidate_id") != plan.get("candidate_id")
                or evidence.get("geometry_hash") != geometry_hash):
            raise ValueError("acceptance_identity_mismatch")
        cost = evidence.get("cost_acceptance")
        reservation = evidence.get("portfolio_reservation")
        if not isinstance(cost, Mapping) or cost.get("status") != "ACCEPTED":
            raise ValueError("cost_not_accepted")
        if not isinstance(reservation, Mapping) or reservation.get("status") != "ACCEPTED":
            raise ValueError("portfolio_reservation_not_accepted")
        cost_ref = _text(cost.get("reference"), "cost_reference")
        reservation_ref = _text(reservation.get("reference"), "reservation_reference")
        for row, label in ((cost, "cost"), (reservation, "reservation")):
            accepted_at = _integer(row.get("accepted_at_ms"), f"{label}_accepted_at_ms")
            if accepted_at < _integer(plan.get("as_of_ms"), "as_of_ms") or accepted_at > now:
                raise ValueError(f"{label}_acceptance_time_invalid")
        signal_expires = _integer(
            geometry.get("signal_valid_until_ms", geometry.get("expires_at_ms")),
            "signal_valid_until_ms",
        )
        if now >= signal_expires:
            raise ValueError("intent_expired")
        risk_contract = plan.get("risk_contract")
        public_contract = plan.get("public_demo_contract")
        if not isinstance(risk_contract, Mapping) or not isinstance(public_contract, Mapping):
            raise ValueError("approved_contract_missing")
        attempt_ttl_seconds = _integer(
            risk_contract.get("entry_attempt_ttl_seconds", risk_contract.get("intent_ttl_seconds")),
            "entry_attempt_ttl_seconds",
        )
        expires = min(signal_expires, now + attempt_ttl_seconds * 1000)
        if expires <= now:
            raise ValueError("intent_expired")
        reference = _decimal(geometry.get("entry_anchor"), "entry_anchor")
        stop = _decimal(geometry.get("stop"), "stop")
        band_bp = _decimal(
            (cost.get("estimate") or {}).get("adverse_slippage_band_bp_each_way"),
            "entry_band_bp",
        )
        if band_bp > 100:
            raise ValueError("entry_band_bp_invalid")
        band = reference * band_bp / Decimal(10000)
        closed_ref = _text(plan.get("snapshot_source_ref"), "closed_bar_ref")
        source_bar_ref = _text(plan.get("source_bar_ref"), "source_bar_ref")
        payload: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "intent_revision": 1,
            "candidate_id": _text(plan.get("candidate_id"), "candidate_id"),
            "snapshot_id": _text(plan.get("snapshot_id"), "snapshot_id"),
            "symbol": _text(plan.get("symbol"), "symbol").upper(),
            "side": _text(plan.get("side"), "side").upper(),
            "strategy": {
                "strategy_id": STRATEGY_ID,
                "strategy_version": STRATEGY_VERSION,
                "setup_id": _text(plan.get("candidate_id"), "candidate_id"),
            },
            "created_at_ms": now,
            "valid_until_ms": expires,
            "alpha_plan": {
                "why": "frozen coordinated participation continuation candidate",
                "desired_entry_zone": {
                    "min_price": _fmt(reference - band),
                    "max_price": _fmt(reference + band),
                },
                "entry_anchor": _fmt(reference),
                "entry_zone_model": "demo_rebased_anchor_cost_band_v2",
                "trigger": {
                    "trigger_id": _text(plan.get("candidate_id"), "candidate_id"),
                    "event_time_ms": _integer(plan.get("decision_time"), "decision_time"),
                    "semantics": "first_bounded_entry_opportunity_after_closed_1h_decision",
                },
                "urgency_class": "BOUNDED",
                "max_acceptable_execution_cost_r": _fmt(
                    _decimal(public_contract.get("max_cost_r"), "max_cost_r")
                ),
                "invalidation_price": _fmt(stop),
                "risk_budget_request": {
                    "reservation_id": reservation_ref,
                    "max_loss_usdt": _fmt(_decimal(risk_contract.get("target_risk_usdt"), "target_risk_usdt")),
                    "max_notional_usdt": _fmt(_decimal(risk_contract.get("max_notional_usdt"), "max_notional_usdt")),
                },
                "exit_objective": {
                    "stop_atr_multiple": "1.25", "target_r": "2", "horizon_hours": 24,
                },
                "exit_profile": EXIT_PROFILE,
            },
            "acceptance": {
                "cost_reference": cost_ref,
                "portfolio_reservation_reference": reservation_ref,
            },
            "provenance": {
                "feature_snapshot_ref": _text(plan.get("snapshot_id"), "snapshot_id"),
                "closed_bar_ref": closed_ref,
                "source_bar_ref": source_bar_ref,
                "cost_geometry_hash": geometry_hash,
                "risk_approval_ref": _text((plan.get("approval") or {}).get("approval_ref"), "approval_ref"),
                "decision_time_ms": _integer(plan.get("decision_time"), "decision_time"),
                "knowledge_time_ms": _integer(plan.get("as_of_ms"), "as_of_ms"),
                "signal_valid_until_ms": signal_expires,
                "entry_attempt_ttl_seconds": attempt_ttl_seconds,
            },
        }
        payload["intent_id"] = _intent_hash(payload)
        errors = validate_cpc_trade_intent(payload, now_ms=now)
        if errors:
            raise ValueError(";".join(errors))
        return {"status": "TRADE_INTENT_READY", "executable": False, "intent": payload}
    except (ArithmeticError, KeyError, TypeError, ValueError) as exc:
        return {"status": "REJECTED", "executable": False, "reason": str(exc), "intent": None}

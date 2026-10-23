"""Pure CPC TradeIntent -> prebuilt Binance Demo execution request planner.

The alpha intent says *why/where/risk/exit*.  This module owns the final
quantity, LIMIT/IOC policy, tick/step rounding, leverage/margin request and
deterministic client order identifier.  It performs no file or network IO.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from research_lab.alpha_program_v1.cpc_trade_intent import validate_cpc_trade_intent

from .cpc_entry_order import build_cpc_entry_order


SCHEMA_VERSION = "CPCExecutionPlanV2"
DEMO_ENVIRONMENT = "binance_futures_demo"


def _d(value: Any, field: str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{field}_invalid")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field}_invalid") from None
    if not number.is_finite() or number <= 0:
        raise ValueError(f"{field}_invalid")
    return number


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}_missing")
    return value.strip()


def _canonical_hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def deterministic_client_order_id(intent_id: str, revision: int) -> str:
    if not isinstance(revision, int) or isinstance(revision, bool) or revision != 1:
        raise ValueError("intent_revision_invalid")
    digest = hashlib.sha256(f"{intent_id}:{revision}:entry".encode()).hexdigest()
    return "cpc_" + digest[:31]


def validate_cpc_execution_plan(plan: Mapping[str, Any], *, now_ms: int | None = None) -> list[str]:
    if not isinstance(plan, Mapping):
        return ["plan_not_mapping"]
    try:
        if plan.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("schema_version_invalid")
        unhashed = dict(plan)
        supplied_hash = _text(unhashed.pop("plan_hash"), "plan_hash")
        if supplied_hash != _canonical_hash(unhashed):
            raise ValueError("plan_hash_mismatch")
        execution_id = _text(plan.get("execution_id"), "execution_id")
        intent_id = _text(plan.get("intent_id"), "intent_id")
        if execution_id != "cpcexec_" + intent_id[:48]:
            raise ValueError("execution_id_invalid")
        request = plan.get("entry_request")
        if not isinstance(request, Mapping):
            raise ValueError("entry_request_invalid")
        if request.get("newClientOrderId") != deterministic_client_order_id(
                intent_id, plan.get("intent_revision")):
            raise ValueError("client_order_id_invalid")
        if (request.get("symbol") != plan.get("symbol")
                or request.get("type") != "LIMIT"
                or request.get("timeInForce") != "IOC"
                or request.get("newOrderRespType") != "RESULT"):
            raise ValueError("entry_request_contract_invalid")
        _d(request.get("price"), "entry_price")
        _d(request.get("quantity"), "quantity")
        if plan.get("environment") != DEMO_ENVIRONMENT:
            raise ValueError("demo_only")
        if now_ms is not None:
            if isinstance(now_ms, bool) or not isinstance(now_ms, int):
                raise ValueError("now_ms_invalid")
            if now_ms < plan.get("prepared_at_ms") or now_ms >= plan.get("valid_until_ms"):
                raise ValueError("execution_plan_not_current")
        return []
    except (ArithmeticError, KeyError, TypeError, ValueError) as exc:
        return [str(exc)]


def prepare_cpc_execution_plan(
    *, intent: Mapping[str, Any], quote: Mapping[str, Any], rules: Mapping[str, Any],
    execution_policy: Mapping[str, Any], final_guard: Mapping[str, Any], now_ms: int,
) -> dict[str, Any]:
    """Return an immutable-content execution plan, never submit it."""
    try:
        validation = validate_cpc_trade_intent(intent, now_ms=now_ms)
        if validation:
            raise ValueError("trade_intent_invalid:" + ",".join(validation))
        if not isinstance(execution_policy, Mapping) or execution_policy.get("status") != "APPROVED":
            raise ValueError("execution_policy_not_approved")
        if execution_policy.get("environment") != DEMO_ENVIRONMENT:
            raise ValueError("demo_only")
        if execution_policy.get("entry_execution_model") != "bounded_marketable_ioc":
            raise ValueError("entry_execution_model_invalid")
        leverage = execution_policy.get("leverage")
        if isinstance(leverage, bool) or not isinstance(leverage, int) or not 1 <= leverage <= 20:
            raise ValueError("leverage_invalid")
        if execution_policy.get("margin_type") != "ISOLATED":
            raise ValueError("margin_type_invalid")
        max_quote_age_ms = execution_policy.get("max_quote_age_ms")
        if isinstance(max_quote_age_ms, bool) or not isinstance(max_quote_age_ms, int) or max_quote_age_ms <= 0:
            raise ValueError("max_quote_age_ms_invalid")
        max_band = _d(execution_policy.get("max_entry_adverse_band_bp"), "max_entry_adverse_band_bp")
        if max_band > 15:
            raise ValueError("max_entry_adverse_band_bp_exceeds_demo_cap")
        max_demo_spread = _d(execution_policy.get("max_demo_spread_bp"), "max_demo_spread_bp")
        if not isinstance(final_guard, Mapping) or final_guard.get("status") != "ALLOWED":
            raise ValueError("final_guard_not_allowed")
        if final_guard.get("environment") != DEMO_ENVIRONMENT:
            raise ValueError("final_guard_not_demo")
        if final_guard.get("intent_id") != intent.get("intent_id"):
            raise ValueError("final_guard_intent_mismatch")
        observed = final_guard.get("observed_at_ms")
        if isinstance(observed, bool) or not isinstance(observed, int) or observed > now_ms:
            raise ValueError("final_guard_timestamp_invalid")
        max_guard_age = execution_policy.get("max_final_guard_age_ms")
        if isinstance(max_guard_age, bool) or not isinstance(max_guard_age, int) or max_guard_age <= 0:
            raise ValueError("max_final_guard_age_ms_invalid")
        if now_ms - observed > max_guard_age:
            raise ValueError("final_guard_stale")

        symbol = _text(intent.get("symbol"), "symbol")
        side = _text(intent.get("side"), "side").lower()
        alpha = intent["alpha_plan"]
        if alpha.get("entry_zone_model") != "demo_rebased_anchor_cost_band_v2":
            raise ValueError("entry_zone_model_invalid")
        zone = alpha["desired_entry_zone"]
        zone_min = _d(zone["min_price"], "desired_entry_zone_min")
        zone_max = _d(zone["max_price"], "desired_entry_zone_max")
        if zone_min > zone_max:
            raise ValueError("desired_entry_zone_invalid")
        invalidation = _d(alpha["invalidation_price"], "invalidation_price")
        max_loss = _d(alpha["risk_budget_request"]["max_loss_usdt"], "max_loss_usdt")
        max_notional = _d(alpha["risk_budget_request"]["max_notional_usdt"], "max_notional_usdt")
        if not isinstance(quote, Mapping) or quote.get("symbol") != symbol:
            raise ValueError("quote_symbol_mismatch")
        best_bid = _d(quote.get("best_bid"), "best_bid")
        best_ask = _d(quote.get("best_ask"), "best_ask")
        if best_bid > best_ask:
            raise ValueError("crossed_book")
        book_mid = (best_bid + best_ask) / Decimal(2)
        if book_mid <= 0:
            raise ValueError("book_mid_invalid")
        measured_spread_bp = (best_ask - best_bid) / book_mid * Decimal(10000)
        if measured_spread_bp > max_demo_spread:
            raise ValueError("demo_spread_exceeds_maximum")
        marketable = best_ask if side == "long" else best_bid
        # The alpha contract names a bounded entry *zone*, not merely a
        # one-sided limit-price floor/cap.  A favourable-looking quote beyond
        # the opposite edge can be a late extension and must not silently be
        # chased by the execution layer.
        if marketable < zone_min or marketable > zone_max:
            raise ValueError("marketable_price_outside_desired_entry_zone")
        if side == "long" and invalidation >= marketable:
            raise ValueError("long_invalidation_not_below_market")
        if side == "short" and invalidation <= marketable:
            raise ValueError("short_invalidation_not_above_market")
        approved_anchor = zone_max if side == "long" else zone_min
        conservative_anchor = _d(approved_anchor, "approved_entry_anchor")
        # Size against the worst price still allowed by alpha's entry zone.
        # A marketable IOC may execute anywhere up to that bound; sizing from
        # the current touch would exceed the approved loss when price slips.
        risk_distance = abs(conservative_anchor - invalidation)
        if risk_distance <= 0:
            raise ValueError("approved_entry_zone_risk_invalid")
        approved_quantity = min(max_loss / risk_distance, max_notional / conservative_anchor)
        entry, reasons = build_cpc_entry_order(
            symbol=symbol, side=side, approved_quantity=approved_quantity,
            quote=quote, rules=rules, now_ms=now_ms,
            max_quote_age_ms=max_quote_age_ms, max_adverse_band_bp=max_band,
            approved_entry_anchor=approved_anchor,
        )
        if entry is None:
            raise ValueError("entry_order_rejected:" + ",".join(reasons))
        client_id = deterministic_client_order_id(intent["intent_id"], intent["intent_revision"])
        entry["newClientOrderId"] = client_id
        entry_price = _d(entry["price"], "entry_price")
        quantity = _d(entry["quantity"], "quantity")
        actual_risk = quantity * abs(entry_price - invalidation)
        if actual_risk > max_loss:
            raise ValueError("rounded_plan_exceeds_max_loss")
        target = entry_price + Decimal(2) * abs(entry_price - invalidation) if side == "long" else entry_price - Decimal(2) * abs(entry_price - invalidation)
        if target <= 0:
            raise ValueError("target_invalid")
        plan: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "execution_id": "cpcexec_" + intent["intent_id"][:48],
            "intent_id": intent["intent_id"],
            "intent_revision": intent["intent_revision"],
            "environment": DEMO_ENVIRONMENT,
            "symbol": symbol,
            "side": side,
            "entry_request": entry,
            "margin_request": {"margin_type": "ISOLATED", "leverage": leverage},
            "protection_spec": {
                "invalidation_price": format(invalidation.normalize(), "f"),
                "target_r": "2",
                "pre_fill_target_price": format(target.normalize(), "f"),
                "target_count": 1,
                "recompute_target_from_actual_fill": True,
                "horizon_hours": 24,
            },
            "risk_evidence": {
                "reservation_id": alpha["risk_budget_request"]["reservation_id"],
                "max_loss_usdt": format(max_loss.normalize(), "f"),
                "planned_stop_risk_usdt": format(actual_risk.normalize(), "f"),
                "final_guard_reference": _text(final_guard.get("reference"), "final_guard_reference"),
                "measured_demo_spread_bp": format(measured_spread_bp.normalize(), "f"),
                "max_demo_spread_bp": format(max_demo_spread.normalize(), "f"),
            },
            "prepared_at_ms": now_ms,
            "valid_until_ms": intent["valid_until_ms"],
        }
        plan["plan_hash"] = _canonical_hash(plan)
        return {"status": "EXECUTION_PLAN_READY", "executable": False, "plan": plan}
    except (ArithmeticError, KeyError, TypeError, ValueError) as exc:
        return {"status": "REJECTED", "executable": False, "reason": str(exc), "plan": None}

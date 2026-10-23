"""Pure CPC single-target demo geometry. No queue, reservation or exchange writes.

The caller supplies timestamped quotes, symbol rules and explicit quote freshness.
This is an adapter component, NOT an executable V4 intent or portfolio approval.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from typing import Any, Mapping

from .cpc_execution_contract import (
    PURPOSE, VERSION, _hash, _positive_decimal, _positive_int, _fmt,
)


def prepare_demo_geometry(
    draft: Mapping[str, Any], *, quote: Mapping[str, Any],
    rules: Mapping[str, Any], now_ms: int, max_quote_age_ms: int,
) -> dict[str, Any]:
    """Rebase approved draft geometry without adding a second target or defaults.

    Signal validity is anchored to the next millisecond after the closed
    decision bar, never to adapter invocation or a refreshed snapshot receipt.
    The shorter per-attempt execution TTL is applied when the TradeIntent is
    created. Rounding must preserve at least 2R; position size is recomputed
    from the rounded stop.
    Costs and portfolio reservation remain downstream acceptance requirements.
    """
    try:
        if not isinstance(draft, Mapping):
            raise ValueError("not_unbound_cpc_draft")
        if draft.get("status") != "DRAFT_READY" or draft.get("executable") is not False:
            raise ValueError("not_unbound_cpc_draft")
        plan = draft["plan"]
        if not isinstance(plan, Mapping):
            raise ValueError("invalid_plan")
        if plan.get("version") != VERSION or plan.get("purpose") != PURPOSE:
            raise ValueError("invalid_contract_version")
        if plan.get("executable") is not False:
            raise ValueError("not_unbound_cpc_plan")
        if plan.get("draft_id") != _hash({k: v for k, v in plan.items() if k != "draft_id"}):
            raise ValueError("draft_hash_mismatch")
        now = _positive_int(now_ms)
        max_age = _positive_int(max_quote_age_ms)
        risk = plan["risk_contract"]
        rebase = plan["public_demo_contract"]
        if rebase["rebase_policy"] != "relative_risk_geometry_v1":
            raise ValueError("unsupported_rebase_policy")
        if risk["margin_type"] != "ISOLATED":
            raise ValueError("unsupported_margin_type")
        signal_validity_seconds = _positive_int(
            risk.get("signal_validity_seconds", risk["intent_ttl_seconds"]))
        expires = (_positive_int(plan["decision_time"]) + 1
                   + signal_validity_seconds * 1000)
        if now < _positive_int(plan["as_of_ms"]) or now >= expires:
            raise ValueError("decision_not_current")
        if quote["symbol"] != plan["symbol"] or rules["symbol"] != plan["symbol"]:
            raise ValueError("symbol_mismatch")
        if quote["execution_environment"] != "binance_futures_demo":
            raise ValueError("demo_only")
        if quote["public_environment"] != "binance_usdm_public":
            raise ValueError("public_quote_environment")
        for field in ("public_observed_at_ms", "demo_observed_at_ms"):
            age = now - _positive_int(quote[field])
            if age < 0 or age > max_age:
                raise ValueError("quote_not_current")
        public = _positive_decimal(quote["public_price"])
        bid = _positive_decimal(quote["best_bid"])
        ask = _positive_decimal(quote["best_ask"])
        if bid > ask:
            raise ValueError("crossed_book")
        side = plan["side"]
        if side not in ("long", "short"):
            raise ValueError("invalid_side")
        anchor = ask if side == "long" else bid
        reference = _positive_decimal(plan["entry_reference"])
        ratio = abs(reference - _positive_decimal(plan["stop"])) / reference
        if ratio <= 0 or _positive_decimal(plan["target_r"]) != 2:
            raise ValueError("invalid_frozen_geometry")
        distance = anchor * ratio
        basis_bp = abs(anchor / public - 1) * 10000
        basis_r = abs(anchor - public) / distance
        if (basis_bp > _positive_decimal(rebase["max_abs_basis_bp"])
                or basis_r > _positive_decimal(rebase["max_basis_r_fraction"])):
            raise ValueError("public_demo_basis_outside_contract")
        tick = _positive_decimal(rules["tick_size"])
        step = _positive_decimal(rules["step_size"])
        def rounded(value: Decimal, mode: str) -> Decimal:
            return (value / tick).to_integral_value(rounding=mode) * tick
        stop = rounded(anchor - distance if side == "long" else anchor + distance,
                       ROUND_CEILING if side == "long" else ROUND_FLOOR)
        actual_distance = abs(anchor - stop)
        if stop <= 0 or actual_distance <= 0:
            raise ValueError("rounded_stop_invalid")
        target = rounded(anchor + 2 * actual_distance if side == "long" else anchor - 2 * actual_distance,
                         ROUND_CEILING if side == "long" else ROUND_FLOOR)
        if target <= 0:
            raise ValueError("rounded_target_invalid")
        quantity = min(_positive_decimal(risk["target_risk_usdt"]) / actual_distance,
                       _positive_decimal(risk["max_notional_usdt"]) / anchor)
        quantity = (quantity / step).to_integral_value(rounding=ROUND_FLOOR) * step
        if quantity < _positive_decimal(rules["min_qty"]) or quantity <= 0:
            raise ValueError("quantity_below_minimum")
        if quantity * anchor < _positive_decimal(rules["min_notional"]):
            raise ValueError("notional_below_minimum")
        if quantity > _positive_decimal(rules["max_qty"]):
            raise ValueError("quantity_above_maximum")
        geometry = {
            "draft_id": plan["draft_id"], "candidate_id": plan["candidate_id"],
            "symbol": plan["symbol"], "side": side,
            "signal_valid_until_ms": expires, "expires_at_ms": expires,
            "entry_anchor": _fmt(anchor), "stop": _fmt(stop),
            "target": _fmt(target), "target_quantity": _fmt(quantity),
            "target_count": 1, "quantity": _fmt(quantity),
            "stop_risk_usdt": _fmt(quantity * actual_distance),
            "notional_usdt": _fmt(quantity * anchor),
            "basis_bp": _fmt(basis_bp), "basis_r_fraction": _fmt(basis_r),
        }
        return {"status": "GEOMETRY_READY", "executable": False, "geometry": geometry,
                "pending": ["cost_acceptance", "portfolio_reservation", "v4_intent_binding", "protection_acceptance"]}
    except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
        return {"status": "REJECTED", "executable": False, "reason": str(exc), "geometry": None}

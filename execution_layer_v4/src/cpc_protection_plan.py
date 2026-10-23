"""Pure exchange-resident CPC stop and single-target request planning."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
from typing import Any

from .cpc_execution_plan import validate_cpc_execution_plan


SCHEMA_VERSION = "CPCProtectionPlanV1"


def _d(value: Any, field: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field}_invalid") from None
    if isinstance(value, bool) or not number.is_finite() or number <= 0:
        raise ValueError(f"{field}_invalid")
    return number


def _fmt(value: Decimal, step: Decimal) -> str:
    places = max(0, -step.normalize().as_tuple().exponent)
    return f"{value:.{places}f}"


def _hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def prepare_cpc_protection_plan(
    *, execution_plan: Mapping[str, Any], position: Mapping[str, Any],
    rules: Mapping[str, Any], mark_price: Any, now_ms: int,
    working_type: str = "MARK_PRICE",
) -> dict[str, Any]:
    try:
        errors = validate_cpc_execution_plan(execution_plan)
        if errors:
            raise ValueError("execution_plan_invalid:" + ",".join(errors))
        if now_ms < execution_plan["prepared_at_ms"]:
            raise ValueError("protection_before_execution_plan")
        # valid_until_ms is an entry TTL.  Once exposure exists, protection
        # remains mandatory for the lifetime of that exposure; expiring the
        # stop/target manager with the entry opportunity can force-close an
        # otherwise correctly protected position.
        symbol = execution_plan["symbol"]
        if not isinstance(position, Mapping) or position.get("symbol") != symbol:
            raise ValueError("position_symbol_mismatch")
        amount_signed = Decimal(str(position.get("positionAmt")))
        if not amount_signed.is_finite() or amount_signed == 0:
            raise ValueError("position_not_open")
        side = execution_plan["side"]
        if (side == "long" and amount_signed <= 0) or (side == "short" and amount_signed >= 0):
            raise ValueError("position_side_mismatch")
        entry = _d(position.get("entryPrice"), "position_entry")
        mark = _d(mark_price, "mark_price")
        stop_raw = _d(execution_plan["protection_spec"]["invalidation_price"], "invalidation_price")
        tick = _d(rules.get("tick_size"), "tick_size")
        step = _d(rules.get("step_size"), "step_size")
        minimum = _d(rules.get("min_qty"), "min_qty")
        quantity = (abs(amount_signed) / step).to_integral_value(rounding=ROUND_FLOOR) * step
        if quantity < minimum:
            raise ValueError("protection_quantity_below_minimum")
        stop = ((stop_raw / tick).to_integral_value(
            rounding=ROUND_CEILING if side == "long" else ROUND_FLOOR) * tick)
        distance = abs(entry - stop)
        if distance <= 0:
            raise ValueError("protection_distance_invalid")
        target_raw = entry + Decimal(2) * distance if side == "long" else entry - Decimal(2) * distance
        target = ((target_raw / tick).to_integral_value(
            rounding=ROUND_CEILING if side == "long" else ROUND_FLOOR) * tick)
        if target <= 0:
            raise ValueError("target_invalid")
        if (side == "long" and (stop >= mark or target <= mark)) or (
                side == "short" and (stop <= mark or target >= mark)):
            raise ValueError("protection_would_immediately_trigger")
        if working_type not in ("MARK_PRICE", "CONTRACT_PRICE"):
            raise ValueError("working_type_invalid")
        exit_side = "SELL" if side == "long" else "BUY"
        suffix = execution_plan["plan_hash"][:18]
        common = {"symbol": symbol, "side": exit_side, "quantity": _fmt(quantity, step),
                  "reduceOnly": True, "workingType": working_type}
        stop_request = {**common, "type": "STOP_MARKET", "stopPrice": _fmt(stop, tick),
                        "newClientOrderId": ("cpcsl_" + suffix)[:36]}
        target_request = {**common, "type": "TAKE_PROFIT_MARKET", "stopPrice": _fmt(target, tick),
                          "newClientOrderId": ("cpctp_" + suffix)[:36]}
        plan = {"schema_version": SCHEMA_VERSION,
                "execution_id": execution_plan["execution_id"],
                "execution_plan_hash": execution_plan["plan_hash"],
                "position_evidence": {"entry_price": _fmt(entry, tick),
                                      "position_quantity": _fmt(quantity, step)},
                "stop_request": stop_request, "target_request": target_request,
                "prepared_at_ms": now_ms}
        plan["protection_plan_hash"] = _hash(plan)
        return {"status": "PROTECTION_PLAN_READY", "plan": plan}
    except (ArithmeticError, KeyError, TypeError, ValueError) as exc:
        return {"status": "REJECTED", "reason": str(exc), "plan": None}

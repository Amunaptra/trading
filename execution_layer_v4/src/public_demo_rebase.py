from __future__ import annotations

import json
import urllib.parse
import urllib.request
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from typing import Any, Callable


PUBLIC_PRICE_URL = "https://fapi.binance.com/fapi/v1/ticker/price"


def dec(value: Any, default: str = "0") -> Decimal:
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def floor_step(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return value
    return (value / step).to_integral_value(rounding=ROUND_FLOOR) * step


def ceil_step(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return value
    return (value / step).to_integral_value(rounding=ROUND_CEILING) * step


def fmt(value: Decimal) -> str:
    return format(value, "f")


def fetch_public_price(symbol: str, timeout: float = 2.0) -> Decimal:
    url = PUBLIC_PRICE_URL + "?" + urllib.parse.urlencode({"symbol": symbol})
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "execution-v4-public-demo-rebase/1.0"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.load(response)
    price = dec(payload.get("price")) if isinstance(payload, dict) else Decimal("0")
    if price <= 0:
        raise ValueError("public_price_invalid")
    return price


def apply_public_demo_rebase(
    settings: dict[str, Any],
    intent: dict[str, Any],
    book: dict[str, Any],
    rules: dict[str, Any],
    *,
    price_fetcher: Callable[[str, float], Decimal] = fetch_public_price,
) -> dict[str, Any]:
    plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
    contract = plan.get("market_data_contract") if isinstance(plan.get("market_data_contract"), dict) else {}
    if not contract or contract.get("execution_rebase_required") is not True:
        return {"ok": True, "active": False, "reason": "rebase_not_required"}

    cfg = ((settings.get("strategy_v4_source") or {}).get("public_demo_rebase") or {})
    if cfg.get("enabled", True) is not True:
        return {"ok": False, "active": False, "reason": "public_demo_rebase_disabled"}
    if str(intent.get("entry_execution_model") or "") != "bounded_marketable_ioc":
        return {"ok": False, "active": False, "reason": "public_demo_rebase_requires_bounded_ioc"}
    if contract.get("rebase_policy") != "relative_risk_geometry_v1":
        return {"ok": False, "active": False, "reason": "unsupported_execution_rebase_policy"}

    side = str(intent.get("side") or plan.get("side") or "").lower()
    symbol = str(intent.get("symbol") or plan.get("symbol") or "").upper()
    best_bid = dec(book.get("best_bid"))
    best_ask = dec(book.get("best_ask"))
    demo_anchor = best_ask if side == "long" else best_bid
    if side not in {"long", "short"} or demo_anchor <= 0:
        return {"ok": False, "active": False, "reason": "demo_anchor_unavailable"}

    timeout = float(cfg.get("public_price_timeout_seconds", 2.0) or 2.0)
    try:
        public_current = dec(price_fetcher(symbol, timeout))
    except Exception as exc:
        return {
            "ok": False,
            "active": False,
            "reason": "public_price_fetch_failed",
            "error": f"{type(exc).__name__}:{exc}"[:240],
        }
    if public_current <= 0:
        return {"ok": False, "active": False, "reason": "public_price_invalid"}

    risk_ratio = dec(contract.get("risk_distance_ratio"))
    tp1_r = dec(contract.get("tp1_r"))
    tp2_r = dec(contract.get("tp2_r"))
    if min(risk_ratio, tp1_r, tp2_r) <= 0 or tp2_r <= tp1_r:
        return {"ok": False, "active": False, "reason": "public_demo_rebase_geometry_invalid"}
    basis_bp = (demo_anchor / public_current - Decimal("1")) * Decimal("10000")
    basis_r_fraction = abs(demo_anchor - public_current) / (demo_anchor * risk_ratio)
    max_abs_basis_bp = dec(cfg.get("max_abs_basis_bp"), "50")
    max_basis_r_fraction = dec(cfg.get("max_basis_r_fraction"), "0.25")
    if abs(basis_bp) > max_abs_basis_bp or basis_r_fraction > max_basis_r_fraction:
        return {
            "ok": False,
            "active": False,
            "reason": "public_demo_basis_outside_contract",
            "public_price": fmt(public_current),
            "demo_anchor": fmt(demo_anchor),
            "basis_bp": fmt(basis_bp),
            "basis_r_fraction": fmt(basis_r_fraction),
            "max_abs_basis_bp": fmt(max_abs_basis_bp),
            "max_basis_r_fraction": fmt(max_basis_r_fraction),
        }

    tick = dec(rules.get("tick_size"))
    step = dec(rules.get("step_size"))
    if min(tick, step) <= 0:
        return {"ok": False, "active": False, "reason": "symbol_rules_unavailable"}
    risk_distance = demo_anchor * risk_ratio
    if side == "long":
        stop = ceil_step(demo_anchor - risk_distance, tick)
        tp1 = floor_step(demo_anchor + risk_distance * tp1_r, tick)
        tp2 = floor_step(demo_anchor + risk_distance * tp2_r, tick)
    else:
        stop = floor_step(demo_anchor + risk_distance, tick)
        tp1 = ceil_step(demo_anchor - risk_distance * tp1_r, tick)
        tp2 = ceil_step(demo_anchor - risk_distance * tp2_r, tick)
    if side == "long" and not stop < demo_anchor < tp1 < tp2:
        return {"ok": False, "active": False, "reason": "rebased_long_geometry_invalid"}
    if side == "short" and not stop > demo_anchor > tp1 > tp2:
        return {"ok": False, "active": False, "reason": "rebased_short_geometry_invalid"}

    orders = intent.get("orders") if isinstance(intent.get("orders"), dict) else {}
    entry_order = orders.get("entry") if isinstance(orders.get("entry"), dict) else {}
    notional = dec(intent.get("effective_notional_usdt") or intent.get("notional_usdt"))
    quantity = floor_step(notional / demo_anchor, step) if notional > 0 else Decimal("0")
    if quantity <= 0:
        return {"ok": False, "active": False, "reason": "rebased_quantity_invalid"}

    source_geometry = {
        key: plan.get(key)
        for key in ("entry", "stop", "initial_stop", "tp1", "tp2")
        if key in plan
    }
    execution_geometry = {
        "entry_anchor": fmt(demo_anchor),
        "stop": fmt(stop),
        "tp1": fmt(tp1),
        "tp2": fmt(tp2),
        "risk_distance_ratio": fmt(risk_ratio),
        "tp1_r": fmt(tp1_r),
        "tp2_r": fmt(tp2_r),
    }
    updated_plan = deepcopy(plan)
    updated_plan.update({
        "entry": float(demo_anchor),
        "stop": float(stop),
        "initial_stop": float(stop),
        "tp1": float(tp1),
        "tp2": float(tp2),
        "public_source_geometry": source_geometry,
        "execution_geometry": execution_geometry,
        "execution_geometry_source": "public_demo_relative_risk_rebase_v1",
    })
    entry_order["quantity"] = fmt(quantity)
    intent["source_plan"] = updated_plan
    intent["orders"] = {**orders, "entry": entry_order}
    proof = {
        "ok": True,
        "active": True,
        "reason": "public_demo_rebase_applied",
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "symbol": symbol,
        "side": side,
        "public_price": fmt(public_current),
        "demo_anchor": fmt(demo_anchor),
        "basis_bp": fmt(basis_bp),
        "basis_r_fraction": fmt(basis_r_fraction),
        "source_geometry": source_geometry,
        "execution_geometry": execution_geometry,
        "quantity": fmt(quantity),
        "source_identity_preserved": True,
    }
    intent["public_demo_rebase"] = proof
    return proof

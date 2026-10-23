"""Pure contemporaneous BBO, depth and cost-in-R measurement."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from typing import Any


LIQUIDITY_COST_VERSION = "CPCSuccessorLiquidityCostV1.0.0"


class LiquidityCostError(ValueError):
    pass


def _number(value: Any, name: str, *, minimum: float = 0.0, positive: bool = False) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise LiquidityCostError(f"{name}_missing") from exc
    if not math.isfinite(result) or result < minimum or (positive and result <= 0):
        raise LiquidityCostError(f"{name}_invalid")
    return result


def _integer(value: Any, name: str, *, positive: bool = False) -> int:
    if isinstance(value, bool):
        raise LiquidityCostError(f"{name}_invalid")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise LiquidityCostError(f"{name}_missing") from exc
    if (positive and result <= 0) or result < 0:
        raise LiquidityCostError(f"{name}_invalid")
    return result


def _identity(row: Mapping[str, Any], *, symbol: str, label: str) -> tuple[str, int, str]:
    if str(row.get("symbol") or "").upper() != symbol:
        raise LiquidityCostError(f"{label}_symbol_mismatch")
    environment = str(row.get("market_environment") or row.get("execution_environment") or "")
    if not environment:
        raise LiquidityCostError(f"{label}_environment_missing")
    observed_at = _integer(row.get("observed_at_ms"), f"{label}_observed_at_ms", positive=True)
    source_ref = str(row.get("source_ref") or "").strip()
    if not source_ref:
        raise LiquidityCostError(f"{label}_source_ref_missing")
    return environment, observed_at, source_ref


def _levels(value: Any, label: str, *, descending: bool) -> list[tuple[float, float]]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or not value:
        raise LiquidityCostError(f"{label}_missing")
    result: list[tuple[float, float]] = []
    for raw in value:
        if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)) or len(raw) < 2:
            raise LiquidityCostError(f"{label}_invalid")
        price = _number(raw[0], f"{label}_price", positive=True)
        quantity = _number(raw[1], f"{label}_quantity", positive=True)
        result.append((price, quantity))
    prices = [row[0] for row in result]
    ordered = sorted(prices, reverse=descending)
    if prices != ordered or len(set(prices)) != len(prices):
        raise LiquidityCostError(f"{label}_not_ordered")
    return result


def _walk(levels: list[tuple[float, float]], notional: float) -> dict[str, float | int]:
    remaining = notional
    quantity = 0.0
    spent = 0.0
    used = 0
    for price, available_quantity in levels:
        level_notional = price * available_quantity
        take_notional = min(remaining, level_notional)
        quantity += take_notional / price
        spent += take_notional
        remaining -= take_notional
        used += 1
        if remaining <= max(1e-9, notional * 1e-12):
            remaining = 0.0
            break
    if remaining > 0:
        raise LiquidityCostError("insufficient_visible_depth")
    return {"vwap": spent / quantity, "quantity": quantity, "levels_used": used}


def _walk_quantity(levels: list[tuple[float, float]], required_quantity: float) -> dict[str, float | int]:
    remaining = required_quantity
    quantity = 0.0
    quote_value = 0.0
    used = 0
    for price, available_quantity in levels:
        take_quantity = min(remaining, available_quantity)
        quantity += take_quantity
        quote_value += take_quantity * price
        remaining -= take_quantity
        used += 1
        if remaining <= max(1e-12, required_quantity * 1e-12):
            remaining = 0.0
            break
    if remaining > 0:
        raise LiquidityCostError("insufficient_visible_depth")
    return {"vwap": quote_value / quantity, "quantity": quantity, "levels_used": used}


def _depth_10bps(levels: list[tuple[float, float]], best: float, *, asks: bool) -> float:
    boundary = best * (1.001 if asks else 0.999)
    return sum(
        price * quantity for price, quantity in levels
        if (price <= boundary if asks else price >= boundary)
    )


def build_liquidity_cost_evidence(
    *,
    symbol: str,
    side: str,
    as_of_ms: int,
    signal_reference: Any,
    risk_distance: Any,
    gross_target_r: Any,
    entry_notional_usdt: Any,
    quote: Mapping[str, Any],
    depth: Mapping[str, Any],
    commission: Mapping[str, Any],
    max_quote_age_ms: int,
    max_depth_age_ms: int,
    max_commission_age_ms: int,
    max_bbo_depth_divergence_bps: Any = 2.0,
) -> dict[str, Any]:
    """Freeze a no-IO cost measurement from timestamped evidence.

    Entry and exit VWAP are both walked against the supplied book. Therefore
    `roundtrip_book_cost_usdt` already includes spread and visible depth impact;
    it must not be combined with a second spread assumption.
    """
    normalized_symbol = str(symbol).strip().upper()
    normalized_side = str(side).strip().lower()
    try:
        if not normalized_symbol.endswith("USDT"):
            raise LiquidityCostError("symbol_invalid")
        if normalized_side not in {"long", "short"}:
            raise LiquidityCostError("side_invalid")
        frozen_at = _integer(as_of_ms, "as_of_ms", positive=True)
        reference = _number(signal_reference, "signal_reference", positive=True)
        risk = _number(risk_distance, "risk_distance", positive=True)
        target_r = _number(gross_target_r, "gross_target_r", positive=True)
        notional = _number(entry_notional_usdt, "entry_notional_usdt", positive=True)
        if not isinstance(quote, Mapping) or not isinstance(depth, Mapping) or not isinstance(commission, Mapping):
            raise LiquidityCostError("evidence_object_missing")

        quote_env, quote_at, quote_ref = _identity(quote, symbol=normalized_symbol, label="quote")
        depth_env, depth_at, depth_ref = _identity(depth, symbol=normalized_symbol, label="depth")
        commission_env, commission_at, commission_ref = _identity(
            commission, symbol=normalized_symbol, label="commission"
        )
        if quote_env != depth_env:
            raise LiquidityCostError("quote_depth_environment_mismatch")
        if commission_env != "binance_futures_demo":
            raise LiquidityCostError("commission_not_demo")
        ages = {
            "quote_age_ms": frozen_at - quote_at,
            "depth_age_ms": frozen_at - depth_at,
            "commission_age_ms": frozen_at - commission_at,
        }
        age_limits = {
            "quote_age_ms": _integer(max_quote_age_ms, "max_quote_age_ms", positive=True),
            "depth_age_ms": _integer(max_depth_age_ms, "max_depth_age_ms", positive=True),
            "commission_age_ms": _integer(max_commission_age_ms, "max_commission_age_ms", positive=True),
        }
        for name, age in ages.items():
            if age < 0:
                raise LiquidityCostError(f"{name.removesuffix('_age_ms')}_observed_in_future")
            if age > age_limits[name]:
                raise LiquidityCostError(f"{name.removesuffix('_age_ms')}_stale")

        bid = _number(quote.get("best_bid", quote.get("bid")), "best_bid", positive=True)
        ask = _number(quote.get("best_ask", quote.get("ask")), "best_ask", positive=True)
        if bid >= ask:
            raise LiquidityCostError("crossed_or_locked_bbo")
        bids = _levels(depth.get("bids"), "bids", descending=True)
        asks = _levels(depth.get("asks"), "asks", descending=False)
        if bids[0][0] >= asks[0][0]:
            raise LiquidityCostError("crossed_or_locked_depth")
        mid = (bid + ask) / 2.0
        divergence = max(abs(bid - bids[0][0]), abs(ask - asks[0][0])) / mid * 10_000.0
        divergence_limit = _number(
            max_bbo_depth_divergence_bps, "max_bbo_depth_divergence_bps", minimum=0
        )
        if divergence > divergence_limit:
            raise LiquidityCostError("bbo_depth_divergence_exceeded")

        entry_levels, exit_levels = (asks, bids) if normalized_side == "long" else (bids, asks)
        entry_best, exit_best = (ask, bid) if normalized_side == "long" else (bid, ask)
        entry_walk = _walk(entry_levels, notional)
        quantity = float(entry_walk["quantity"])
        exit_walk = _walk_quantity(exit_levels, quantity)
        entry_vwap = float(entry_walk["vwap"])
        exit_vwap = float(exit_walk["vwap"])
        roundtrip_book_cost = quantity * (
            entry_vwap - exit_vwap if normalized_side == "long" else exit_vwap - entry_vwap
        )
        roundtrip_book_cost = max(0.0, roundtrip_book_cost)
        taker_rate = _number(commission.get("taker_rate"), "taker_rate", minimum=0)
        roundtrip_fee = notional * taker_rate * 2.0
        total_cost = roundtrip_book_cost + roundtrip_fee
        stop_risk = quantity * risk
        if stop_risk <= 0:
            raise LiquidityCostError("stop_risk_invalid")
        cost_r = total_cost / stop_risk
        spread_bps = (ask - bid) / mid * 10_000.0
        entry_impact_bps = abs(entry_vwap - entry_best) / entry_best * 10_000.0
        exit_impact_bps = abs(exit_vwap - exit_best) / exit_best * 10_000.0
        depth_10bps = min(
            _depth_10bps(entry_levels, entry_best, asks=normalized_side == "long"),
            _depth_10bps(exit_levels, exit_best, asks=normalized_side == "short"),
        )
        net_target_r = target_r - cost_r
        evidence = {
            "schema_version": "CPCSuccessorLiquidityCostEvidenceV1",
            "liquidity_cost_version": LIQUIDITY_COST_VERSION,
            "symbol": normalized_symbol,
            "side": normalized_side,
            "as_of_ms": frozen_at,
            "market_environment": quote_env,
            "signal_reference": reference,
            "entry_notional_usdt": notional,
            "bbo_spread_bps": spread_bps,
            "bbo_depth_divergence_bps": divergence,
            "executable_depth_10bps_usdt": depth_10bps,
            "entry_vwap": entry_vwap,
            "exit_vwap_same_book_estimate": exit_vwap,
            "entry_impact_bps": entry_impact_bps,
            "exit_impact_bps": exit_impact_bps,
            "roundtrip_book_cost_usdt": roundtrip_book_cost,
            "roundtrip_fee_usdt": roundtrip_fee,
            "estimated_total_cost_usdt": total_cost,
            "stop_risk_usdt": stop_risk,
            "estimated_cost_r": cost_r,
            "gross_target_r": target_r,
            "cost_adjusted_target_r": net_target_r,
            "ages_ms": ages,
            "source_refs": {
                "quote": quote_ref,
                "depth": depth_ref,
                "commission": commission_ref,
            },
            "cost_label": "ESTIMATED_FROM_FROZEN_BOOK_NOT_REALIZED",
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
            "eligible_for_execution": False,
        }
        canonical = json.dumps(evidence, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        evidence["evidence_id"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return evidence
    except (LiquidityCostError, TypeError, ValueError, KeyError, ArithmeticError) as exc:
        return {
            "schema_version": "CPCSuccessorLiquidityCostEvidenceV1",
            "liquidity_cost_version": LIQUIDITY_COST_VERSION,
            "symbol": normalized_symbol,
            "side": normalized_side,
            "as_of_ms": as_of_ms,
            "status": "UNAVAILABLE",
            "quality_codes": [str(exc)],
            "runtime_authority": "NONE",
            "execution_authority": "NONE",
            "eligible_for_execution": False,
        }

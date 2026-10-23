"""Pure CPC Portfolio V2 exchange/ownership guard evaluation."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any


VERSION = "CPCPortfolioGuardV1"


def _decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return result if result.is_finite() else None


def _managed_profit_lock_stop(
    row: Mapping[str, Any], owner: Mapping[str, Any], position: Mapping[str, Any],
) -> bool:
    """Recognize the verified V4 fallback stop without weakening ownership."""
    client_id = str(row.get("clientAlgoId") or row.get("clientOrderId") or "")
    amount = _decimal(position.get("positionAmt"))
    quantity = _decimal(row.get("quantity") or row.get("origQty"))
    reduce_only = row.get("reduceOnly") is True or str(row.get("reduceOnly")).lower() == "true"
    expected_side = "SELL" if owner.get("side") == "long" else "BUY"
    return bool(
        client_id.startswith("v4pl_")
        and str(row.get("orderType") or row.get("type") or "").upper() == "STOP_MARKET"
        and str(row.get("side") or "").upper() == expected_side
        and str(row.get("positionSide") or "BOTH").upper() == "BOTH"
        and str(row.get("algoStatus") or row.get("status") or "NEW").upper() == "NEW"
        and reduce_only
        and amount is not None and amount != 0
        and quantity is not None and quantity == abs(amount)
    )


def evaluate_portfolio_guard(
    *, intent_id: str, observed_at_ms: int,
    exchange_positions: Sequence[Mapping[str, Any]],
    exchange_orders: Sequence[Mapping[str, Any]],
    exchange_algos: Sequence[Mapping[str, Any]], account: Mapping[str, Any],
    position_mode: Mapping[str, Any], owned_positions: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Allow only exact, protected CPC-owned existing exposure."""
    reasons: list[str] = []
    if (not isinstance(intent_id, str) or not intent_id
            or type(observed_at_ms) is not int or observed_at_ms <= 0):
        raise ValueError("intent_id_and_observed_at_ms_required")
    owned: dict[str, Mapping[str, Any]] = {}
    expected_algos: dict[str, str] = {}
    for row in owned_positions:
        symbol = str(row.get("symbol") or "").upper()
        side = str(row.get("side") or "").lower()
        ids = row.get("protection_client_ids")
        if (not symbol or symbol in owned or side not in {"long", "short"}
                or not isinstance(row.get("reservation_reference"), str)
                or not row.get("reservation_reference")
                or not isinstance(ids, (list, tuple)) or len(ids) < 2
                or any(not isinstance(value, str) or not value for value in ids)
                or len(set(ids)) != len(ids)):
            reasons.append("owned_position_contract_invalid")
            continue
        owned[symbol] = row
        for client_id in ids:
            if client_id in expected_algos:
                reasons.append("duplicate_owned_protection_id")
            expected_algos[client_id] = symbol
    actual_positions: dict[str, Mapping[str, Any]] = {}
    for row in exchange_positions:
        amount = _decimal(row.get("positionAmt"))
        symbol = str(row.get("symbol") or "").upper()
        if amount is None or not symbol:
            reasons.append("exchange_position_invalid")
        elif amount != 0:
            if symbol in actual_positions:
                reasons.append("duplicate_exchange_position")
            actual_positions[symbol] = row
    for symbol, row in actual_positions.items():
        owner = owned.get(symbol)
        if owner is None:
            reasons.append("foreign_or_unowned_position")
            continue
        amount = _decimal(row.get("positionAmt"))
        if ((owner.get("side") == "long" and amount is not None and amount <= 0)
                or (owner.get("side") == "short" and amount is not None and amount >= 0)):
            reasons.append("owned_position_side_mismatch")
    if set(owned) - set(actual_positions):
        reasons.append("owned_position_missing_on_exchange")
    if exchange_orders:
        reasons.append("account_has_open_standard_order")
    actual_algos: dict[str, str] = {}
    managed_auxiliary_stop_count = 0
    for row in exchange_algos:
        client_id = str(row.get("clientAlgoId") or row.get("clientOrderId") or "")
        symbol = str(row.get("symbol") or "").upper()
        if not client_id or not symbol:
            reasons.append("exchange_algo_invalid")
            continue
        if client_id in actual_algos:
            reasons.append("duplicate_exchange_algo_id")
        actual_algos[client_id] = symbol
        if expected_algos.get(client_id) != symbol:
            owner = owned.get(symbol)
            position = actual_positions.get(symbol)
            if (owner is not None and position is not None
                    and _managed_profit_lock_stop(row, owner, position)):
                managed_auxiliary_stop_count += 1
                continue
            reasons.append("foreign_or_mismatched_algo_order")
    if set(expected_algos) - set(actual_algos):
        reasons.append("owned_position_protection_missing")
    if bool(account.get("multiAssetsMargin")):
        reasons.append("multi_asset_margin_enabled")
    if bool(position_mode.get("dualSidePosition")):
        reasons.append("hedge_mode_enabled")
    reasons = sorted(set(reasons))
    evidence = {
        "schema_version": VERSION, "intent_id": intent_id,
        "environment": "binance_futures_demo", "observed_at_ms": observed_at_ms,
        "owned_position_count": len(owned),
        "exchange_position_count": len(actual_positions),
        "expected_protection_count": len(expected_algos),
        "exchange_algo_count": len(actual_algos),
        "managed_auxiliary_stop_count": managed_auxiliary_stop_count,
        "open_standard_order_count": len(exchange_orders),
        "multi_assets_margin": bool(account.get("multiAssetsMargin")),
        "position_mode": "HEDGE" if position_mode.get("dualSidePosition") else "ONE_WAY",
        "status": "REJECTED" if reasons else "ALLOWED", "reasons": reasons,
    }
    evidence["reference"] = "cpc-portfolio-guard:" + hashlib.sha256(json.dumps(
        evidence, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return evidence

from __future__ import annotations

from decimal import Decimal, ROUND_DOWN
from typing import Any


def as_decimal(value: Any, default: str = "0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    return Decimal(str(value))


def _filter_map(symbol_info: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {f.get("filterType"): f for f in symbol_info.get("filters", []) if isinstance(f, dict)}


def normalize_exchange_symbol(symbol_info: dict[str, Any]) -> dict[str, Any]:
    filters = _filter_map(symbol_info)
    lot = filters.get("LOT_SIZE", {})
    market_lot = filters.get("MARKET_LOT_SIZE", {})
    price = filters.get("PRICE_FILTER", {})
    min_notional = filters.get("MIN_NOTIONAL", {})
    notional = filters.get("NOTIONAL", {})
    return {
        "symbol": symbol_info.get("symbol"),
        "status": symbol_info.get("status"),
        "tradable": symbol_info.get("status") == "TRADING",
        "contract_type": symbol_info.get("contractType"),
        "base_asset": symbol_info.get("baseAsset"),
        "quote_asset": symbol_info.get("quoteAsset"),
        "margin_asset": symbol_info.get("marginAsset"),
        "price_precision": symbol_info.get("pricePrecision"),
        "quantity_precision": symbol_info.get("quantityPrecision"),
        "rules": {
            "tick_size": price.get("tickSize"),
            "min_price": price.get("minPrice"),
            "max_price": price.get("maxPrice"),
            "step_size": lot.get("stepSize"),
            "min_qty": lot.get("minQty"),
            "max_qty": lot.get("maxQty"),
            "market_step_size": market_lot.get("stepSize") or lot.get("stepSize"),
            "market_min_qty": market_lot.get("minQty") or lot.get("minQty"),
            "market_max_qty": market_lot.get("maxQty") or lot.get("maxQty"),
            "min_notional": min_notional.get("notional") or notional.get("minNotional"),
        },
    }


def build_symbol_index(exchange_info: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = exchange_info.get("symbols", []) if isinstance(exchange_info, dict) else []
    return {
        row.get("symbol"): normalize_exchange_symbol(row)
        for row in rows
        if isinstance(row, dict) and row.get("symbol")
    }


def round_down_to_step(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return value
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def format_decimal(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text if "." not in text else text.rstrip("0").rstrip(".")


def validate_symbol(symbol: str, rule: dict[str, Any] | None) -> list[str]:
    reasons: list[str] = []
    if not rule:
        return ["symbol_not_found_in_exchange_info"]
    if not rule.get("tradable"):
        reasons.append(f"symbol_not_tradable_status_{rule.get('status')}")
    if rule.get("contract_type") != "PERPETUAL":
        reasons.append(f"unsupported_contract_type_{rule.get('contract_type')}")
    if rule.get("quote_asset") != "USDT":
        reasons.append(f"unsupported_quote_asset_{rule.get('quote_asset')}")
    if rule.get("margin_asset") != "USDT":
        reasons.append(f"unsupported_margin_asset_{rule.get('margin_asset')}")
    return reasons


def quantity_from_notional(notional_usdt: Decimal, entry_price: Decimal, rule: dict[str, Any]) -> tuple[str, list[str]]:
    reasons: list[str] = []
    rules = rule.get("rules", {})
    step = as_decimal(rules.get("market_step_size") or rules.get("step_size"), "0")
    min_qty = as_decimal(rules.get("market_min_qty") or rules.get("min_qty"), "0")
    max_qty = as_decimal(rules.get("market_max_qty") or rules.get("max_qty"), "0")
    min_notional = as_decimal(rules.get("min_notional"), "0")

    if entry_price <= 0:
        return "0", ["invalid_entry_price"]

    raw_qty = notional_usdt / entry_price
    qty = round_down_to_step(raw_qty, step)
    actual_notional = qty * entry_price

    if qty <= 0:
        reasons.append("rounded_quantity_zero")
    if min_qty and qty < min_qty:
        reasons.append(f"quantity_below_min_qty_{format_decimal(min_qty)}")
    if max_qty and qty > max_qty:
        reasons.append(f"quantity_above_max_qty_{format_decimal(max_qty)}")
    if min_notional and actual_notional < min_notional:
        reasons.append(f"notional_below_min_notional_{format_decimal(min_notional)}")

    return format_decimal(qty), reasons

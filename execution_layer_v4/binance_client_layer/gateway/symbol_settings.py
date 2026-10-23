from __future__ import annotations

from decimal import Decimal
from typing import Any


def normalize_margin_type(value: Any) -> str:
    s = str(value or "").upper()
    if s in ("ISOLATED", "TRUE"):
        return "ISOLATED"
    if s in ("CROSSED", "CROSS", "FALSE"):
        return "CROSS"
    return s or "UNKNOWN"


def find_position_risk_row(position_risk_data: Any, symbol: str) -> dict | None:
    if not isinstance(position_risk_data, list):
        return None
    symbol = symbol.upper()
    for row in position_risk_data:
        if str(row.get("symbol") or "").upper() == symbol:
            return row
    return None


def actual_symbol_settings_from_position_risk(row: dict | None) -> dict:
    if not row:
        return {
            "actual_available": False,
            "actual_leverage": None,
            "actual_margin_type": None,
            "actual_isolated": None,
        }

    leverage = None
    try:
        leverage = int(Decimal(str(row.get("leverage"))))
    except Exception:
        pass

    margin_type = normalize_margin_type(row.get("marginType"))
    isolated = row.get("isolated")

    return {
        "actual_available": True,
        "actual_leverage": leverage,
        "actual_margin_type": margin_type,
        "actual_isolated": isolated,
    }


def compare_symbol_settings(symbol: str, target_margin_type: str, target_leverage: int, row: dict | None) -> dict:
    actual = actual_symbol_settings_from_position_risk(row)
    target_margin_type = normalize_margin_type(target_margin_type)
    target_leverage = int(target_leverage)

    leverage_match = actual["actual_leverage"] == target_leverage
    margin_match = actual["actual_margin_type"] == target_margin_type

    ready = bool(actual["actual_available"] and leverage_match and margin_match)

    return {
        "symbol": symbol.upper(),
        "target_margin_type": target_margin_type,
        "target_leverage": target_leverage,
        **actual,
        "leverage_match": leverage_match,
        "margin_match": margin_match,
        "ready": ready,
        "entry_allowed": ready,
        "block_reason": None if ready else "symbol_settings_not_verified",
    }

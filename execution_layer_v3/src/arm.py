from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from .io_utils import read_json
from .symbol_rules import as_decimal


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def check_arm(path: str | Path, intent: dict[str, Any]) -> tuple[bool, list[str], dict[str, Any]]:
    arm = read_json(path, default={}) or {}
    reasons: list[str] = []
    if not arm.get("allow"):
        reasons.append("arm_allow_not_true")
    if arm.get("symbol") != intent.get("symbol"):
        reasons.append("arm_symbol_mismatch")
    if arm.get("plan_hash") != intent.get("plan_hash"):
        reasons.append("arm_plan_hash_mismatch")

    expires_at = _parse_time(arm.get("expires_at"))
    if not expires_at:
        reasons.append("arm_expires_at_missing_or_invalid")
    elif datetime.now(timezone.utc) > expires_at:
        reasons.append("arm_expired")

    max_notional = as_decimal(arm.get("max_notional_usdt"), "0")
    intent_notional = as_decimal((intent.get("risk") or {}).get("notional_usdt"), "0")
    if max_notional <= Decimal("0"):
        reasons.append("arm_max_notional_missing")
    elif intent_notional > max_notional:
        reasons.append("arm_notional_exceeded")

    return not reasons, reasons, arm

from __future__ import annotations

from decimal import Decimal
from typing import Any


def dec(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None or value == "":
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def strategy_dynamic_margin_selection(
    settings: dict[str, Any],
    plan: dict[str, Any],
    fallback_margin: Decimal,
    risk_multiplier: Decimal = Decimal("1"),
) -> tuple[Decimal, Decimal | None, dict[str, Any]]:
    source_cfg = (
        settings.get("strategy_v4_source")
        if isinstance(settings.get("strategy_v4_source"), dict)
        else {}
    )
    cfg = (
        source_cfg.get("dynamic_margin")
        if isinstance(source_cfg.get("dynamic_margin"), dict)
        else {}
    )
    is_strategy = bool(
        plan.get("_v4_source_channel") == "strategy_v4_source"
        and plan.get("v4_strategy_source") is True
    )
    if not is_strategy or cfg.get("enabled") is not True:
        return fallback_margin, None, {
            "enabled": bool(cfg.get("enabled")),
            "active": False,
            "reason": "not_enabled_strategy_source",
        }

    entry = dec(plan.get("entry"))
    stop = dec(plan.get("stop"))
    risk_pct = (
        abs(entry - stop) / entry * Decimal("100")
        if entry > 0 and stop > 0
        else Decimal("999")
    )
    quality_score_value = dec(plan.get("quality_score"))
    tp2_r = dec(plan.get("tp2_r"))
    strategy_version = str(
        plan.get("strategy_version") or plan.get("strategy_source") or ""
    )
    quality_score_authority = str(plan.get("quality_score_authority") or "")
    expected_quality_authority = (
        f"{strategy_version}_setup_quality_v1" if strategy_version else ""
    )
    strategy_promotion_eligible = bool(
        expected_quality_authority
        and quality_score_authority == expected_quality_authority
    )
    plan_max = dec(plan.get("max_margin_usdt"), str(cfg.get("max_margin_usdt") or "30"))
    config_min = dec(cfg.get("min_margin_usdt"), "20")
    config_max = dec(cfg.get("max_margin_usdt"), "30")
    margin_cap = min(plan_max, config_max) if plan_max > 0 else config_max
    tiers = cfg.get("tiers") if isinstance(cfg.get("tiers"), list) else []
    selected: dict[str, Any] | None = None
    evaluated: list[dict[str, Any]] = []

    for tier in sorted(
        (row for row in tiers if isinstance(row, dict)),
        key=lambda row: dec(row.get("margin_usdt")),
        reverse=True,
    ):
        margin = dec(tier.get("margin_usdt"))
        min_quality = dec(tier.get("min_quality_score"))
        max_risk_pct = dec(tier.get("max_risk_pct"), "999")
        min_tp2_r = dec(tier.get("min_tp2_r"))
        checks = {
            "within_margin_cap": margin > 0 and margin <= margin_cap,
            "quality_score": quality_score_value >= min_quality,
            "risk_pct": risk_pct <= max_risk_pct,
            "tp2_r": tp2_r >= min_tp2_r,
            "no_negative_risk_overlay": risk_multiplier >= Decimal("1"),
            "source_quality_authority": strategy_promotion_eligible
            or str(tier.get("name") or "") == "standard",
        }
        evaluated.append(
            {
                "tier": tier.get("name"),
                "margin_usdt": str(margin),
                "checks": checks,
            }
        )
        if all(checks.values()):
            selected = tier
            break

    if selected is None:
        selected = {
            "name": "standard_fallback",
            "margin_usdt": str(config_min),
            "target_risk_usdt": str(
                ((settings.get("risk") or {}).get("risk_normalized_sizing") or {}).get(
                    "target_risk_usdt",
                    "1.5",
                )
            ),
        }

    selected_margin = min(
        max(config_min, dec(selected.get("margin_usdt"), str(config_min))),
        margin_cap,
    )
    selected_target_risk = dec(selected.get("target_risk_usdt"), "1.5")
    return selected_margin, selected_target_risk, {
        "enabled": True,
        "active": True,
        "version": str(cfg.get("version") or "strategy_dynamic_margin_v1"),
        "tier": str(selected.get("name") or "standard"),
        "margin_usdt": str(selected_margin),
        "target_risk_usdt": str(selected_target_risk),
        "quality_score": str(quality_score_value),
        "quality_score_authority": quality_score_authority or None,
        "promotion_eligible": strategy_promotion_eligible,
        "promotion_suppressed_reason": (
            None
            if strategy_promotion_eligible
            else "strategy_source_quality_not_validated"
        ),
        "risk_pct": str(risk_pct),
        "tp2_r": str(tp2_r),
        "risk_multiplier": str(risk_multiplier),
        "plan_margin_cap_usdt": str(plan_max),
        "config_margin_cap_usdt": str(config_max),
        "max_leverage": int(cfg.get("max_leverage") or 0),
        "evaluated_tiers": evaluated,
    }


def strategy_dynamic_leverage_cap(
    dynamic_margin_sizing: dict[str, Any],
    current_max_leverage: int,
) -> int:
    if not dynamic_margin_sizing.get("active"):
        return current_max_leverage
    configured_cap = int(dynamic_margin_sizing.get("max_leverage") or 0)
    if configured_cap <= 0:
        return current_max_leverage
    return max(1, min(current_max_leverage, configured_cap))

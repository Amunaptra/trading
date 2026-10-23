from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
V4 = ROOT / "execution_layer_v4"
sys.path.insert(0, str(V4 / "src"))
from strategy_dynamic_margin import (
    strategy_dynamic_leverage_cap,
    strategy_dynamic_margin_selection,
)


SETTINGS = {
    "strategy_v4_source": {
        "dynamic_margin": {
            "enabled": True,
            "version": "strategy_dynamic_margin_v1",
            "min_margin_usdt": 20,
            "max_margin_usdt": 30,
            "max_leverage": 10,
            "max_concurrent_slots": 6,
            "tiers": [
                {
                    "name": "exceptional",
                    "margin_usdt": 30,
                    "target_risk_usdt": 2.5,
                    "min_quality_score": 95,
                    "max_risk_pct": 1.5,
                    "min_tp2_r": 4,
                },
                {
                    "name": "strong",
                    "margin_usdt": 25,
                    "target_risk_usdt": 2,
                    "min_quality_score": 90,
                    "max_risk_pct": 2.25,
                    "min_tp2_r": 3,
                },
                {
                    "name": "standard",
                    "margin_usdt": 20,
                    "target_risk_usdt": 1.5,
                    "min_quality_score": 75,
                    "max_risk_pct": 3.5,
                    "min_tp2_r": 2,
                },
            ],
        }
    },
    "risk": {"risk_normalized_sizing": {"target_risk_usdt": "1.5"}},
}


def plan(
    quality: int,
    risk_pct: float,
    tp2_r: float,
    max_margin: float = 30,
    strategy_version: str = "breakout_acceptance_continuation_v1",
    quality_score_authority: str | None = None,
) -> dict:
    entry = 100.0
    return {
        "_v4_source_channel": "strategy_v4_source",
        "v4_strategy_source": True,
        "entry": entry,
        "stop": entry * (1 - risk_pct / 100),
        "quality_score": quality,
        "quality_score_authority": quality_score_authority
        or f"{strategy_version}_setup_quality_v1",
        "strategy_version": strategy_version,
        "tp2_r": tp2_r,
        "max_margin_usdt": max_margin,
    }


def test_standard_margin() -> None:
    margin, target, meta = strategy_dynamic_margin_selection(
        SETTINGS,
        plan(84, 2.4, 2.0),
        Decimal("20"),
    )
    assert margin == Decimal("20")
    assert target == Decimal("1.5")
    assert meta["tier"] == "standard"


def test_strong_margin() -> None:
    margin, target, meta = strategy_dynamic_margin_selection(
        SETTINGS,
        plan(93, 2.0, 3.5),
        Decimal("20"),
    )
    assert margin == Decimal("25")
    assert target == Decimal("2")
    assert meta["tier"] == "strong"


def test_exceptional_margin() -> None:
    margin, target, meta = strategy_dynamic_margin_selection(
        SETTINGS,
        plan(98, 1.0, 5.0),
        Decimal("20"),
    )
    assert margin == Decimal("30")
    assert target == Decimal("2.5")
    assert meta["tier"] == "exceptional"


def test_negative_overlay_prevents_promotion() -> None:
    margin, target, meta = strategy_dynamic_margin_selection(
        SETTINGS,
        plan(98, 1.0, 5.0),
        Decimal("20"),
        Decimal("0.7"),
    )
    assert margin == Decimal("20")
    assert target == Decimal("1.5")
    assert meta["tier"] == "standard_fallback"


def test_plan_margin_cap_is_respected() -> None:
    margin, target, meta = strategy_dynamic_margin_selection(
        SETTINGS,
        plan(98, 1.0, 5.0, max_margin=25),
        Decimal("20"),
    )
    assert margin == Decimal("25")
    assert target == Decimal("2")
    assert meta["tier"] == "strong"


def test_strategy_leverage_cap_is_ten() -> None:
    _, _, meta = strategy_dynamic_margin_selection(
        SETTINGS,
        plan(98, 1.0, 5.0),
        Decimal("20"),
    )
    assert meta["max_leverage"] == 10
    assert strategy_dynamic_leverage_cap(meta, 20) == 10
    assert strategy_dynamic_leverage_cap({"active": False}, 20) == 20


def test_sweep_generic_geometry_score_cannot_promote_margin() -> None:
    margin, target, meta = strategy_dynamic_margin_selection(
        SETTINGS,
        plan(
            100,
            1.0,
            5.0,
            strategy_version="sweep_reclaim_fvg_v2",
            quality_score_authority="generic_geometry_v1",
        ),
        Decimal("20"),
    )
    assert margin == Decimal("20")
    assert target == Decimal("1.5")
    assert meta["tier"] == "standard"
    assert meta["promotion_eligible"] is False
    assert meta["promotion_suppressed_reason"] == (
        "strategy_source_quality_not_validated"
    )


def test_breakout_generic_geometry_score_cannot_promote_margin() -> None:
    margin, target, meta = strategy_dynamic_margin_selection(
        SETTINGS,
        plan(
            100,
            1.0,
            5.0,
            quality_score_authority="generic_geometry_v1",
        ),
        Decimal("20"),
    )
    assert margin == Decimal("20")
    assert target == Decimal("1.5")
    assert meta["tier"] == "standard"
    assert meta["promotion_eligible"] is False


def main() -> None:
    test_standard_margin()
    test_strong_margin()
    test_exceptional_margin()
    test_negative_overlay_prevents_promotion()
    test_plan_margin_cap_is_respected()
    test_strategy_leverage_cap_is_ten()
    test_sweep_generic_geometry_score_cannot_promote_margin()
    test_breakout_generic_geometry_score_cannot_promote_margin()
    print("manual_strategy_dynamic_margin_tests=8_pass")


if __name__ == "__main__":
    main()

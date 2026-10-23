from decimal import Decimal

from execution_layer_v4.profit_lock_mirror_once import strategy_trail_economic_floor


CONFIG = {
    "enabled": True,
    "taker_fee_rate_per_side": "0.0005",
    "exit_adverse_rate": "0.0008",
    "funding_buffer_usdt": "0.10",
    "min_net_lock_usdt": "0.25",
}


def test_long_floor_guarantees_configured_net_after_costs() -> None:
    result = strategy_trail_economic_floor(
        "long", Decimal("31.83"), Decimal("5.028"), Decimal("0.01"), CONFIG
    )
    assert result["active"] is True
    assert Decimal(result["candidate_stop"]) > Decimal("31.83")
    assert Decimal(result["estimated_net_at_stop_usdt"]) >= Decimal("0.25")


def test_short_floor_guarantees_configured_net_after_costs() -> None:
    result = strategy_trail_economic_floor(
        "short", Decimal("0.2725"), Decimal("366.5"), Decimal("0.0001"), CONFIG
    )
    assert result["active"] is True
    assert Decimal(result["candidate_stop"]) < Decimal("0.2725")
    assert Decimal(result["estimated_net_at_stop_usdt"]) >= Decimal("0.25")


def test_disabled_floor_has_no_candidate() -> None:
    result = strategy_trail_economic_floor(
        "long", Decimal("100"), Decimal("1"), Decimal("0.01"), {"enabled": False}
    )
    assert result == {"active": False, "reason": "disabled"}

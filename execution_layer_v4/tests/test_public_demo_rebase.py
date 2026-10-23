from __future__ import annotations

from decimal import Decimal

from execution_layer_v4.src.public_demo_rebase import apply_public_demo_rebase


def intent(side: str = "long") -> dict:
    long = side == "long"
    return {
        "symbol": "TESTUSDT",
        "side": side,
        "entry_execution_model": "bounded_marketable_ioc",
        "notional_usdt": "200",
        "effective_notional_usdt": "200",
        "orders": {"entry": {"type": "LIMIT", "quantity": "2"}},
        "source_plan": {
            "symbol": "TESTUSDT",
            "side": side,
            "entry": 100.0,
            "stop": 98.0 if long else 102.0,
            "tp1": 102.5 if long else 97.5,
            "tp2": 104.0 if long else 96.0,
            "market_data_contract": {
                "execution_rebase_required": True,
                "rebase_policy": "relative_risk_geometry_v1",
                "risk_distance_ratio": 0.02,
                "tp1_r": 1.25,
                "tp2_r": 2.0,
            },
        },
    }


def rules() -> dict:
    return {"tick_size": Decimal("0.01"), "step_size": Decimal("0.001")}


def test_long_rebase_preserves_relative_risk_and_r() -> None:
    item = intent("long")
    proof = apply_public_demo_rebase(
        {}, item, {"best_bid": "100.99", "best_ask": "101"}, rules(),
        price_fetcher=lambda _symbol, _timeout: Decimal("100.9"),
    )
    assert proof["ok"] is True
    assert item["source_plan"]["entry"] == 101.0
    assert item["source_plan"]["stop"] == 98.98
    assert item["source_plan"]["tp1"] == 103.52
    assert item["source_plan"]["tp2"] == 105.04
    assert item["orders"]["entry"]["quantity"] == "1.980"


def test_short_rebase_preserves_relative_risk_and_r() -> None:
    item = intent("short")
    proof = apply_public_demo_rebase(
        {}, item, {"best_bid": "99", "best_ask": "99.01"}, rules(),
        price_fetcher=lambda _symbol, _timeout: Decimal("99.05"),
    )
    assert proof["ok"] is True
    assert item["source_plan"]["entry"] == 99.0
    assert item["source_plan"]["stop"] == 100.98
    assert item["source_plan"]["tp1"] == 96.53
    assert item["source_plan"]["tp2"] == 95.04


def test_basis_outside_contract_fails_without_mutation() -> None:
    item = intent("long")
    original = dict(item["source_plan"])
    proof = apply_public_demo_rebase(
        {}, item, {"best_bid": "100.99", "best_ask": "101"}, rules(),
        price_fetcher=lambda _symbol, _timeout: Decimal("99"),
    )
    assert proof["ok"] is False
    assert proof["reason"] == "public_demo_basis_outside_contract"
    assert item["source_plan"] == original


def test_legacy_plan_is_noop() -> None:
    item = intent("long")
    item["source_plan"].pop("market_data_contract")
    proof = apply_public_demo_rebase({}, item, {}, rules())
    assert proof == {"ok": True, "active": False, "reason": "rebase_not_required"}


if __name__ == "__main__":
    test_long_rebase_preserves_relative_risk_and_r()
    test_short_rebase_preserves_relative_risk_and_r()
    test_basis_outside_contract_fails_without_mutation()
    test_legacy_plan_is_noop()
    print("public_demo_rebase_tests=4_pass")

"""Local, no-network tests for execution_layer_v4/src/cpc_entry_order.py.

Pure module, no BinanceClient/network/execution_telemetry dependency, so no
import skip guard is needed here (unlike the submit_entry_once test file).
"""
from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cpc_entry_order as MODULE  # noqa: E402


def quote(**overrides: object) -> dict:
    q = {
        "symbol": "BTCUSDT",
        "ok": True,
        "best_bid": "99.9",
        "best_ask": "100.1",
        "observed_at_ms": 1_700_000_000_000,
    }
    q.update(overrides)
    return q


def rules(**overrides: object) -> dict:
    r = {
        "symbol": "BTCUSDT",
        "tick_size": "0.1",
        "step_size": "0.01",
        "min_qty": "0.001",
    }
    r.update(overrides)
    return r


NOW_MS = 1_700_000_000_500  # 500ms after the fixture quote's observed_at_ms
MAX_AGE_MS = MODULE.CPC_INITIAL_DEMO_MAX_QUOTE_AGE_MS
MAX_BAND_BP = MODULE.CPC_INITIAL_DEMO_MAX_ADVERSE_BAND_BP


def build(**kwargs: object):
    base = dict(
        symbol="BTCUSDT",
        side="long",
        approved_quantity="0.25",
        quote=quote(),
        rules=rules(),
        now_ms=NOW_MS,
        max_quote_age_ms=MAX_AGE_MS,
        max_adverse_band_bp=MAX_BAND_BP,
    )
    base.update(kwargs)
    return MODULE.build_cpc_entry_order(**base)


class OrderShapeTest(unittest.TestCase):
    def test_long_side_produces_buy_limit_ioc_result(self):
        order, reasons = build(side="long")
        self.assertEqual(reasons, [])
        self.assertIsNotNone(order)
        self.assertEqual(order["symbol"], "BTCUSDT")
        self.assertEqual(order["side"], "BUY")
        self.assertEqual(order["type"], "LIMIT")
        self.assertEqual(order["timeInForce"], "IOC")
        self.assertEqual(order["newOrderRespType"], "RESULT")

    def test_short_side_produces_sell_limit_ioc_result(self):
        order, reasons = build(side="short")
        self.assertEqual(reasons, [])
        self.assertEqual(order["side"], "SELL")
        self.assertEqual(order["type"], "LIMIT")
        self.assertEqual(order["timeInForce"], "IOC")
        self.assertEqual(order["newOrderRespType"], "RESULT")


class PriceBandAndTickRoundingTest(unittest.TestCase):
    def test_buy_price_is_best_ask_plus_band_floored_to_tick(self):
        # best_ask=100.1, band=15bp -> cap=100.1*1.0015=100.25015
        # floor to tick 0.1 -> 100.2
        order, reasons = build(side="long")
        self.assertEqual(reasons, [])
        self.assertEqual(order["price"], "100.2")

    def test_sell_price_is_best_bid_minus_band_ceiled_to_tick(self):
        # best_bid=99.9, band=15bp -> cap=99.9*0.9985=99.75015
        # ceil to tick 0.1 -> 99.8
        order, reasons = build(side="short")
        self.assertEqual(reasons, [])
        self.assertEqual(order["price"], "99.8")

    def test_buy_price_never_exceeds_the_adverse_band_cap(self):
        order, reasons = build(side="long", rules=rules(tick_size="1"))
        self.assertEqual(reasons, [])
        cap = Decimal("100.1") * (Decimal("1") + Decimal("15") / Decimal("10000"))
        self.assertLessEqual(Decimal(order["price"]), cap)

    def test_sell_price_never_exceeds_the_adverse_band_cap(self):
        order, reasons = build(side="short", rules=rules(tick_size="1"))
        self.assertEqual(reasons, [])
        cap = Decimal("99.9") * (Decimal("1") - Decimal("15") / Decimal("10000"))
        self.assertGreaterEqual(Decimal(order["price"]), cap)

    def test_zero_price_after_extreme_rounding_is_rejected(self):
        order, reasons = build(side="long", quote=quote(best_bid="0.000009", best_ask="0.00001"), rules=rules(tick_size="1"))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_price_invalid_after_rounding", reasons)


class QuantityPreservationTest(unittest.TestCase):
    def test_entry_cannot_worsen_already_reserved_stop_risk(self):
        for side, anchor in (("long", "100"), ("short", "100")):
            with self.subTest(side=side):
                order, reasons = build(side=side, approved_entry_anchor=anchor)
                self.assertEqual(reasons, [])
                if side == "long":
                    self.assertLessEqual(Decimal(order["price"]), Decimal(anchor))
                else:
                    self.assertGreaterEqual(Decimal(order["price"]), Decimal(anchor))

    def test_quantity_floors_to_step_and_never_increases(self):
        order, reasons = build(approved_quantity="0.256", rules=rules(step_size="0.01"))
        self.assertEqual(reasons, [])
        self.assertEqual(order["quantity"], "0.25")
        self.assertLessEqual(Decimal(order["quantity"]), Decimal("0.256"))

    def test_exact_multiple_of_step_is_unchanged(self):
        order, reasons = build(approved_quantity="0.25", rules=rules(step_size="0.01"))
        self.assertEqual(order["quantity"], "0.25")

    def test_quantity_below_min_qty_is_rejected(self):
        order, reasons = build(approved_quantity="0.0005", rules=rules(min_qty="0.001", step_size="0.0001"))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_quantity_below_minimum", reasons)

    def test_quantity_above_max_qty_is_rejected(self):
        order, reasons = build(approved_quantity="0.25", rules=rules(max_qty="0.1"))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_quantity_above_maximum", reasons)

    def test_missing_max_qty_rule_does_not_block(self):
        order, reasons = build(approved_quantity="0.25", rules=rules())
        self.assertEqual(reasons, [])
        self.assertIsNotNone(order)

    def test_zero_or_negative_approved_quantity_rejected(self):
        for bad in ("0", "-1", "not-a-number", None):
            with self.subTest(bad=bad):
                order, reasons = build(approved_quantity=bad)
                self.assertIsNone(order)
                self.assertIn("cpc_entry_order_missing_approved_quantity", reasons)


class QuoteValidationTest(unittest.TestCase):
    def test_quote_not_a_mapping_rejected(self):
        order, reasons = build(quote="not-a-mapping")
        self.assertIsNone(order)
        self.assertEqual(reasons, ["cpc_entry_order_quote_not_mapping"])

    def test_quote_not_ok_rejected(self):
        order, reasons = build(quote=quote(ok=False))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_quote_not_ok", reasons)

    def test_missing_best_bid_or_ask_rejected(self):
        order, reasons = build(quote=quote(best_bid=None))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_quote_malformed_book", reasons)
        order, reasons = build(quote=quote(best_ask=None))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_quote_malformed_book", reasons)

    def test_crossed_book_rejected(self):
        order, reasons = build(quote=quote(best_bid="101", best_ask="100"))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_quote_crossed_book", reasons)

    def test_quote_symbol_mismatch_rejected(self):
        order, reasons = build(quote=quote(symbol="ETHUSDT"))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_quote_symbol_mismatch", reasons)

    def test_missing_observed_at_rejected(self):
        order, reasons = build(quote=quote(observed_at_ms=None))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_quote_missing_observed_at", reasons)

    def test_stale_quote_rejected(self):
        stale_quote = quote(observed_at_ms=NOW_MS - MAX_AGE_MS - 1)
        order, reasons = build(quote=stale_quote)
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_quote_stale_or_expired", reasons)

    def test_quote_observed_in_the_future_rejected(self):
        future_quote = quote(observed_at_ms=NOW_MS + 1)
        order, reasons = build(quote=future_quote)
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_quote_stale_or_expired", reasons)

    def test_quote_exactly_at_max_age_is_accepted(self):
        boundary_quote = quote(observed_at_ms=NOW_MS - MAX_AGE_MS)
        order, reasons = build(quote=boundary_quote)
        self.assertEqual(reasons, [])
        self.assertIsNotNone(order)

    def test_never_fabricates_a_quote_when_none_supplied(self):
        order, reasons = build(quote=None)
        self.assertIsNone(order)
        self.assertEqual(reasons, ["cpc_entry_order_quote_not_mapping"])


class RulesValidationTest(unittest.TestCase):
    def test_rules_not_a_mapping_rejected(self):
        order, reasons = build(rules="not-a-mapping")
        self.assertIsNone(order)
        self.assertEqual(reasons, ["cpc_entry_order_rules_not_mapping"])

    def test_rules_symbol_mismatch_rejected(self):
        order, reasons = build(rules=rules(symbol="ETHUSDT"))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_rules_symbol_mismatch", reasons)

    def test_missing_tick_size_rejected(self):
        order, reasons = build(rules=rules(tick_size=None))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_missing_tick_size", reasons)

    def test_missing_step_size_rejected(self):
        order, reasons = build(rules=rules(step_size=None))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_missing_step_size", reasons)

    def test_missing_min_qty_rejected(self):
        order, reasons = build(rules=rules(min_qty=None))
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_missing_min_qty", reasons)

    def test_rules_symbol_is_optional(self):
        r = rules()
        del r["symbol"]
        order, reasons = build(rules=r)
        self.assertEqual(reasons, [])
        self.assertIsNotNone(order)


class SymbolSideAndPolicyInputValidationTest(unittest.TestCase):
    def test_missing_symbol_rejected(self):
        order, reasons = build(symbol="")
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_missing_symbol", reasons)

    def test_invalid_side_rejected(self):
        order, reasons = build(side="up")
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_invalid_side", reasons)

    def test_symbol_is_case_normalized(self):
        order, reasons = build(symbol="btcusdt")
        self.assertEqual(reasons, [])
        self.assertEqual(order["symbol"], "BTCUSDT")

    def test_invalid_now_ms_rejected(self):
        order, reasons = build(now_ms="not-a-number")
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_invalid_now_ms", reasons)

    def test_invalid_adverse_band_rejected(self):
        for bad in ("0", "-1", "not-a-number", None):
            with self.subTest(bad=bad):
                order, reasons = build(max_adverse_band_bp=bad)
                self.assertIsNone(order)
                self.assertIn("cpc_entry_order_invalid_adverse_band", reasons)

    def test_negative_max_quote_age_rejected(self):
        order, reasons = build(max_quote_age_ms=-1)
        self.assertIsNone(order)
        self.assertIn("cpc_entry_order_invalid_max_quote_age", reasons)

    def test_zero_max_quote_age_is_a_valid_explicit_choice(self):
        # Explicit zero tolerance is a legitimate caller policy, not an
        # error -- only negative/malformed values are rejected.
        exact_quote = quote(observed_at_ms=NOW_MS)
        order, reasons = build(quote=exact_quote, max_quote_age_ms=0)
        self.assertEqual(reasons, [])
        self.assertIsNotNone(order)


class InitialDemoPolicyConstantsTest(unittest.TestCase):
    def test_supported_model_name_is_bounded_marketable_ioc(self):
        self.assertEqual(MODULE.CPC_INITIAL_DEMO_ENTRY_EXECUTION_MODEL, "bounded_marketable_ioc")

    def test_max_adverse_band_is_fifteen_basis_points(self):
        self.assertEqual(MODULE.CPC_INITIAL_DEMO_MAX_ADVERSE_BAND_BP, Decimal("15"))


if __name__ == "__main__":
    unittest.main()

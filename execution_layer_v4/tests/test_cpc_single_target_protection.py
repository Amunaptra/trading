"""Local, no-network tests for the bounded CPC single-target protection branch
in protect_position_once.py. These tests exercise pure plan/request-building
functions only; they never construct a real BinanceClient or submit anything.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SPEC = importlib.util.spec_from_file_location("protect_position_once", ROOT / "protect_position_once.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
try:
    SPEC.loader.exec_module(MODULE)
except ModuleNotFoundError:
    MODULE = None


def cpc_intent(side: str, symbol: str = "BTCUSDT", target: str = "40000", stop: str = "38000") -> dict:
    return {
        "symbol": symbol,
        "side": side,
        "engine": "cpc_alpha_program_v1",
        "timeframe": "1h",
        "plan_hash": "abc123def456abc789",
        "source_plan": {
            "schema_version": MODULE.CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION,
            "target_count": 1,
            "side": side,
            "stop": stop,
            "target": target,
        },
    }


def legacy_intent(side: str, symbol: str = "BTCUSDT") -> dict:
    return {
        "symbol": symbol,
        "side": side,
        "engine": "breakout_acceptance_continuation_1h",
        "timeframe": "1h",
        "plan_hash": "leg123def456abc789",
        "source_plan": {
            "side": side,
            "stop": "38000",
            "tp1": "39500",
            "tp2": "41000",
            "partial_tp1_pct": 0.5,
            "partial_tp2_pct": 0.5,
        },
    }


def matched_position(side: str, position_amt: str, symbol: str = "BTCUSDT") -> dict:
    amt = position_amt if side == "long" else f"-{position_amt}"
    return {
        "symbol": symbol,
        "side": side,
        "position": {"positionAmt": amt, "entryPrice": "39000"},
        "protection": {"stop_orders": [], "tp_orders": [], "other_orders": []},
    }


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class CpcSingleTargetSourcePlanDetectionTest(unittest.TestCase):
    def test_recognizes_versioned_single_target_plan(self):
        plan = {"schema_version": MODULE.CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION, "target_count": 1}
        self.assertTrue(MODULE.is_cpc_single_target_source_plan(plan))

    def test_rejects_wrong_schema_version(self):
        plan = {"schema_version": "some_other_v1", "target_count": 1}
        self.assertFalse(MODULE.is_cpc_single_target_source_plan(plan))

    def test_rejects_multi_target_plan(self):
        plan = {"schema_version": MODULE.CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION, "target_count": 2}
        self.assertFalse(MODULE.is_cpc_single_target_source_plan(plan))

    def test_legacy_plan_without_schema_version_is_not_cpc(self):
        plan = {"side": "long", "tp1": "1", "tp2": "2"}
        self.assertFalse(MODULE.is_cpc_single_target_source_plan(plan))

    def test_malformed_target_count_returns_false_instead_of_raising(self):
        for bad_target_count in ("not-a-number", [1], {"count": 1}, "1.0", None):
            plan = {
                "schema_version": MODULE.CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION,
                "target_count": bad_target_count,
            }
            with self.subTest(target_count=bad_target_count):
                self.assertFalse(MODULE.is_cpc_single_target_source_plan(plan))


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class ProtectionPlanBranchTest(unittest.TestCase):
    def test_cpc_plan_has_single_take_profit_and_version_marker(self):
        intent = cpc_intent("long")
        plan = MODULE.protection_plan(intent, settings={})
        self.assertEqual(plan["version"], MODULE.CPC_SINGLE_TARGET_PROTECTION_VERSION)
        self.assertTrue(MODULE.is_cpc_single_target_protection_plan(plan))
        self.assertIn("take_profit", plan)
        self.assertNotIn("take_profit_1", plan)
        self.assertNotIn("take_profit_2", plan)
        self.assertEqual(plan["take_profit"]["stopPrice"], "40000")
        self.assertEqual(plan["stop_loss"]["stopPrice"], "38000")

    def test_cpc_plan_omits_profit_lock_plan(self):
        # No trailing/profit-lock binding for CPC yet — integration gap, not implemented.
        plan = MODULE.protection_plan(cpc_intent("long"), settings={})
        self.assertNotIn("profit_lock_plan", plan)

    def test_legacy_plan_unchanged_shape(self):
        plan = MODULE.protection_plan(legacy_intent("long"), settings={})
        self.assertNotIn("version", plan)
        self.assertFalse(MODULE.is_cpc_single_target_protection_plan(plan))
        self.assertIn("take_profit_1", plan)
        self.assertIn("take_profit_2", plan)
        self.assertIn("profit_lock_plan", plan)
        self.assertNotIn("take_profit", plan)

    def test_short_side_cpc_plan_exit_side_is_buy(self):
        plan = MODULE.protection_plan(cpc_intent("short", target="36000", stop="38000"), settings={})
        self.assertEqual(plan["take_profit"]["side"], "BUY")
        self.assertEqual(plan["stop_loss"]["side"], "BUY")


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class DirectionalRoundingTest(unittest.TestCase):
    def setUp(self):
        self._orig_load_symbol_rules = MODULE.load_symbol_rules
        MODULE.load_symbol_rules = lambda settings: {"BTCUSDT": {"tick_size": MODULE.Decimal("1")}}

    def tearDown(self):
        MODULE.load_symbol_rules = self._orig_load_symbol_rules

    def test_long_rounds_up_preserving_or_improving_geometry(self):
        plan = {
            "symbol": "BTCUSDT",
            "side": "long",
            "stop_loss": {"stopPrice": "37999.4"},
            "take_profit": {"stopPrice": "40000.1"},
        }
        rounded = MODULE.round_cpc_single_target_trigger_prices({}, plan)
        # stop rounds toward entry (less loss than planned, never worse)
        self.assertEqual(rounded["stop_loss"]["stopPrice"], "38000")
        # target rounds away from entry (requires at least the planned reward)
        self.assertEqual(rounded["take_profit"]["stopPrice"], "40001")

    def test_short_rounds_down_preserving_or_improving_geometry(self):
        plan = {
            "symbol": "BTCUSDT",
            "side": "short",
            "stop_loss": {"stopPrice": "38000.6"},
            "take_profit": {"stopPrice": "35999.9"},
        }
        rounded = MODULE.round_cpc_single_target_trigger_prices({}, plan)
        self.assertEqual(rounded["stop_loss"]["stopPrice"], "38000")
        self.assertEqual(rounded["take_profit"]["stopPrice"], "35999")

    def test_legacy_round_trigger_prices_still_floors_unconditionally(self):
        # Preserve existing (pre-CPC) floor-only behavior for the legacy path.
        plan = {
            "symbol": "BTCUSDT",
            "stop_loss": {"stopPrice": "37999.9"},
            "take_profit_1": {"stopPrice": "39500.9"},
            "take_profit_2": {"stopPrice": "41000.9"},
        }
        rounded = MODULE.round_trigger_prices({}, plan)
        self.assertEqual(rounded["stop_loss"]["stopPrice"], "37999")
        self.assertEqual(rounded["take_profit_1"]["stopPrice"], "39500")
        self.assertEqual(rounded["take_profit_2"]["stopPrice"], "41000")


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class CpcSingleTargetQuantityTest(unittest.TestCase):
    def setUp(self):
        self._orig_load_symbol_rules = MODULE.load_symbol_rules
        MODULE.load_symbol_rules = lambda settings: {"BTCUSDT": {"step_size": MODULE.Decimal("0.001")}}

    def tearDown(self):
        MODULE.load_symbol_rules = self._orig_load_symbol_rules

    def test_uses_full_live_quantity(self):
        intent = cpc_intent("long")
        matched = matched_position("long", "1.234")
        qty = MODULE.cpc_single_target_quantity({}, intent, matched)
        self.assertEqual(qty, "1.234")

    def test_partial_fill_uses_reduced_live_quantity_not_planned_size(self):
        # Live position is smaller than any originally intended full size —
        # the single TP must cover exactly what is actually open.
        intent = cpc_intent("long")
        matched = matched_position("long", "0.4005")
        qty = MODULE.cpc_single_target_quantity({}, intent, matched)
        self.assertEqual(qty, "0.4")  # floored to step_size

    def test_short_side_quantity_uses_absolute_value(self):
        intent = cpc_intent("short")
        matched = matched_position("short", "0.777")
        qty = MODULE.cpc_single_target_quantity({}, intent, matched)
        self.assertEqual(qty, "0.777")


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class BuildProtectionRequestsTest(unittest.TestCase):
    def setUp(self):
        self._orig_load_symbol_rules = MODULE.load_symbol_rules
        MODULE.load_symbol_rules = lambda settings: {"BTCUSDT": {"step_size": MODULE.Decimal("0.001"), "min_qty": MODULE.Decimal("0")}}

    def tearDown(self):
        MODULE.load_symbol_rules = self._orig_load_symbol_rules

    def test_cpc_plan_produces_stop_and_single_tp_only(self):
        intent = cpc_intent("long")
        matched = matched_position("long", "1.5")
        plan = MODULE.protection_plan(intent, settings={})
        stop_request = {**plan["stop_loss"], "workingType": "MARK_PRICE", "quantity": "1.5"}
        requests = MODULE.build_protection_requests({}, intent, matched, plan, stop_request)
        names = [name for name, _ in requests]
        self.assertEqual(names, ["stop_loss", "take_profit"])
        tp_request = dict(requests)["take_profit"]
        self.assertEqual(tp_request["quantity"], "1.5")
        self.assertEqual(tp_request["stopPrice"], "40000")

    def test_cpc_plan_with_partial_fill_quantity_covers_live_amount(self):
        intent = cpc_intent("long")
        matched = matched_position("long", "0.4005")
        plan = MODULE.protection_plan(intent, settings={})
        stop_request = {**plan["stop_loss"], "workingType": "MARK_PRICE", "quantity": "0.4005"}
        requests = MODULE.build_protection_requests({}, intent, matched, plan, stop_request)
        tp_request = dict(requests)["take_profit"]
        self.assertEqual(tp_request["quantity"], "0.4")

    def test_legacy_plan_still_produces_two_tp_requests(self):
        intent = legacy_intent("long")
        matched = matched_position("long", "2.0")
        plan = MODULE.protection_plan(intent, settings={})
        stop_request = {**plan["stop_loss"], "workingType": "MARK_PRICE", "quantity": "2.0"}
        requests = MODULE.build_protection_requests({}, intent, matched, plan, stop_request)
        names = [name for name, _ in requests]
        self.assertEqual(names, ["stop_loss", "take_profit_1", "take_profit_2"])
        by_name = dict(requests)
        self.assertEqual(by_name["take_profit_1"]["quantity"], "1")
        self.assertEqual(by_name["take_profit_2"]["quantity"], "1")

    def test_no_fixed_tp_skips_take_profit_for_both_branches(self):
        intent = cpc_intent("long")
        matched = matched_position("long", "1.0")
        plan = MODULE.protection_plan(intent, settings={})
        plan["no_fixed_tp"] = True
        stop_request = {**plan["stop_loss"], "workingType": "MARK_PRICE", "quantity": "1.0"}
        requests = MODULE.build_protection_requests({}, intent, matched, plan, stop_request)
        self.assertEqual([name for name, _ in requests], ["stop_loss"])


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class NormalizeIntentSideRepairTest(unittest.TestCase):
    def test_side_mismatch_nulls_cpc_target_along_with_legacy_tp_fields(self):
        intent = cpc_intent("long")
        matched = matched_position("short", "0.5")  # live side disagrees with intent side
        repaired = MODULE.normalize_intent_to_live_side(intent, matched)
        self.assertEqual(repaired["side"], "short")
        self.assertIsNone(repaired["source_plan"]["target"])
        self.assertIsNone(repaired["source_plan"]["tp"])
        self.assertIsNone(repaired["source_plan"]["tp1"])
        self.assertIsNone(repaired["source_plan"]["tp2"])


if __name__ == "__main__":
    unittest.main()

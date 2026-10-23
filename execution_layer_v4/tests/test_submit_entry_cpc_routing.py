"""Local, no-network tests for the CPC recognition/pre-submit gate wired
into submit_entry_once.py: intent_is_cpc_origin() and cpc_pre_submit_gate().
Never constructs a real BinanceClient or submits anything.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SPEC = importlib.util.spec_from_file_location("submit_entry_once", ROOT / "submit_entry_once.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
try:
    SPEC.loader.exec_module(MODULE)
except ModuleNotFoundError:
    MODULE = None


def cpc_source_plan(**overrides: object) -> dict:
    plan = {
        "schema_version": "cpc_single_target_source_plan_v1",
        "target_count": 1,
        "side": "long",
        "engine": "cpc_alpha_program_v1",
        "stop": "38000",
        "target": "42000",
        "quantity": "0.01",
        "entry_anchor": "40000",
        "draft_id": "draft-1",
        "candidate_id": "cand-1",
        "geometry_hash": "geomhash-1",
        "expires_at_ms": 1_700_000_600_000,
        "cost_acceptance_reference": "cost-ref-1",
        "portfolio_reservation_reference": "port-ref-1",
        "approval_ref": "approval-ref-1",
        "leverage": 2,
        "margin_type": "ISOLATED",
    }
    plan.update(overrides)
    return plan


@unittest.skipIf(MODULE is None, "runtime dependencies unavailable")
class CpcIocOutcomeTests(unittest.TestCase):
    def test_zero_partial_full_use_ioc_semantics_without_legacy_policy(self):
        intent = {"source_plan": cpc_source_plan(entry_execution_model="bounded_marketable_ioc"),
                  "orders": {"entry": {"type": "LIMIT", "timeInForce": "IOC", "quantity": "1"}}}
        self.assertFalse(MODULE.intent_is_bounded_ioc(intent))
        for qty, classification, protection in (
            ("0", "ioc_zero_fill_terminal", False),
            ("0.5", "ioc_partial_fill", True),
            ("1", "ioc_full_fill", True),
        ):
            result = MODULE.classify_ioc_submit_response(intent, {
                "ok": True, "data": {"executedQty": qty, "origQty": "1", "status": "EXPIRED"}})
            self.assertEqual(result["classification"], classification)
            self.assertEqual(result["protection_required"], protection)



def cpc_candidate(**source_plan_overrides: object) -> dict:
    return {
        "symbol": "BTCUSDT",
        "side": "long",
        "engine": "cpc_alpha_program_v1",
        "timeframe": "1h",
        "source_plan": cpc_source_plan(**source_plan_overrides),
    }


def cpc_intent(**source_plan_overrides: object) -> dict:
    return {
        "symbol": "BTCUSDT",
        "side": "long",
        "engine": "cpc_alpha_program_v1",
        "timeframe": "1h",
        "plan_hash": "planhash-1",
        "source_plan": cpc_source_plan(**source_plan_overrides),
    }


def legacy_strategy_intent() -> dict:
    return {
        "symbol": "BTCUSDT",
        "side": "long",
        "engine": "breakout_acceptance_continuation_1h",
        "timeframe": "1h",
        "plan_hash": "leghash-1",
        "source_plan": {
            "strategy": "breakout_acceptance_continuation",
            "strategy_version": "breakout_acceptance_continuation_v1",
            "strategy_source": "breakout_acceptance_continuation_v1",
            "_v4_source_channel": "strategy_v4_source",
            "v4_strategy_source": True,
            "source_layer": "strategy_layer",
            "producer": "strategy_layer/build_v4_queue_once.py",
            "schema_version": "strategy_v4_plan_v1",
            "engine": "breakout_acceptance_continuation_1h",
            "timeframe": "1h",
            "entry_execution_model": "bounded_marketable_ioc",
            "plan_id": "plan-1",
            "execution_identity": "exec-1",
            "event_time_ms": 1_700_000_000_000,
            "side": "long",
            "stop": "38000",
            "tp1": "39500",
            "tp2": "41000",
        },
    }


NOW_BEFORE_EXPIRY = 1_700_000_500_000
NOW_AFTER_EXPIRY = 1_700_000_700_000


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class IntentIsCpcOriginTest(unittest.TestCase):
    def test_recognizes_well_formed_cpc_intent(self):
        self.assertTrue(MODULE.intent_is_cpc_origin(cpc_intent()))

    def test_rejects_legacy_strategy_intent(self):
        self.assertFalse(MODULE.intent_is_cpc_origin(legacy_strategy_intent()))

    def test_rejects_plan_with_wrong_schema_version(self):
        self.assertFalse(MODULE.intent_is_cpc_origin(cpc_intent(schema_version="other_v1")))

    def test_rejects_missing_source_plan(self):
        self.assertFalse(MODULE.intent_is_cpc_origin({"engine": "cpc_alpha_program_v1"}))

    def test_cpc_intent_is_never_also_strategy_origin(self):
        intent = cpc_intent()
        self.assertTrue(MODULE.intent_is_cpc_origin(intent))
        self.assertFalse(MODULE.intent_is_strategy_origin(intent))

    def test_legacy_intent_is_never_also_cpc_origin(self):
        intent = legacy_strategy_intent()
        self.assertTrue(MODULE.intent_is_strategy_origin(intent))
        self.assertFalse(MODULE.intent_is_cpc_origin(intent))


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class CpcPreSubmitGateTest(unittest.TestCase):
    def test_non_cpc_intent_is_never_gated(self):
        self.assertIsNone(MODULE.cpc_pre_submit_gate(legacy_strategy_intent(), NOW_BEFORE_EXPIRY))

    def test_valid_unexpired_cpc_intent_passes(self):
        self.assertIsNone(MODULE.cpc_pre_submit_gate(cpc_intent(), NOW_BEFORE_EXPIRY))

    def test_expired_cpc_intent_is_skipped_with_explicit_reason(self):
        reason = MODULE.cpc_pre_submit_gate(cpc_intent(), NOW_AFTER_EXPIRY)
        self.assertEqual(reason, "cpc_v4_source_plan_expired_at_submit")

    def test_mismatched_cpc_intent_is_skipped_with_explicit_reason(self):
        reason = MODULE.cpc_pre_submit_gate(cpc_intent(target_count=2), NOW_BEFORE_EXPIRY)
        self.assertEqual(reason, "cpc_v4_source_plan_registration_mismatch_at_submit")

    def test_never_silently_passes_a_tampered_intent(self):
        for field in ("approval_ref", "cost_acceptance_reference", "portfolio_reservation_reference"):
            with self.subTest(field=field):
                reason = MODULE.cpc_pre_submit_gate(cpc_intent(**{field: None}), NOW_BEFORE_EXPIRY)
                self.assertEqual(reason, "cpc_v4_source_plan_registration_mismatch_at_submit")


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class BuildCpcIntentSizingPreservationTest(unittest.TestCase):
    """build_intent integration: proves the CPC branch dispatches away from
    the generic settings.risk sizing pipeline and never invents an entry
    order type. Skips only when submit_entry_once.py's own optional runtime
    dependencies (e.g. execution_telemetry) are absent locally; the pure
    sizing contract this delegates to is covered without any skip in
    test_cpc_source_contract.py.
    """

    def setUp(self):
        if MODULE is None:
            return
        self._orig_supported = set(MODULE.CPC_SUPPORTED_ENTRY_EXECUTION_MODELS)

    def tearDown(self):
        if MODULE is None:
            return
        MODULE.CPC_SUPPORTED_ENTRY_EXECUTION_MODELS.clear()
        MODULE.CPC_SUPPORTED_ENTRY_EXECUTION_MODELS.update(self._orig_supported)

    def test_valid_cpc_candidate_still_rejects_on_unresolved_entry_model(self):
        # Sizing is fully valid here; the only reason this must still raise
        # is the deliberately-empty entry-execution-model allowlist. Proves
        # the gate order is sizing-first, policy-second, and that no MARKET/
        # IOC/LIMIT default is fabricated to get past it.
        candidate = cpc_candidate()
        with self.assertRaises(MODULE.CpcIntentRejected) as ctx:
            MODULE.build_cpc_intent({}, candidate)
        self.assertTrue(str(ctx.exception).startswith("cpc_entry_execution_model_unresolved:"))

    def test_build_intent_dispatches_cpc_candidates_without_touching_settings_risk(self):
        # settings has no "risk" key at all; the generic branch would raise
        # trying to read risk.get(...). Reaching the same
        # cpc_entry_execution_model_unresolved rejection proves build_intent()
        # routed to build_cpc_intent() instead of the generic pipeline.
        candidate = cpc_candidate()
        with self.assertRaises(MODULE.CpcIntentRejected) as ctx:
            MODULE.build_intent({}, candidate)
        self.assertTrue(str(ctx.exception).startswith("cpc_entry_execution_model_unresolved:"))

    def test_missing_leverage_rejected_before_entry_model_check(self):
        candidate = cpc_candidate(leverage=None)
        with self.assertRaises(MODULE.CpcIntentRejected) as ctx:
            MODULE.build_cpc_intent({}, candidate)
        self.assertEqual(str(ctx.exception), "cpc_source_plan_registration_mismatch_at_build_intent")

    def test_missing_quantity_rejected_before_entry_model_check(self):
        candidate = cpc_candidate(quantity=None)
        with self.assertRaises(MODULE.CpcIntentRejected) as ctx:
            MODULE.build_cpc_intent({}, candidate)
        self.assertEqual(str(ctx.exception), "cpc_source_plan_registration_mismatch_at_build_intent")

    def test_registration_mismatch_rejected_before_sizing(self):
        candidate = cpc_candidate(schema_version="tampered_v1")
        with self.assertRaises(MODULE.CpcIntentRejected) as ctx:
            MODULE.build_cpc_intent({}, candidate)
        self.assertEqual(str(ctx.exception), "cpc_source_plan_registration_mismatch_at_build_intent")

    def _with_mocked_quote_and_rules(self, fake_book, fake_rules, fn, *args):
        # No real network/BinanceClient call: orderbook_snapshot and
        # load_symbol_rules are monkeypatched module-level names, same
        # technique test_cpc_single_target_protection.py already uses for
        # protect_position_once.load_symbol_rules.
        original_snapshot = MODULE.cpc_demo_orderbook
        original_rules = MODULE.load_symbol_rules
        MODULE.cpc_demo_orderbook = lambda settings, symbol, notional_usdt=None: {"observed_at_ms": MODULE.epoch_ms(), **fake_book}
        MODULE.load_symbol_rules = lambda settings: fake_rules
        try:
            return fn(*args)
        finally:
            MODULE.cpc_demo_orderbook = original_snapshot
            MODULE.load_symbol_rules = original_rules

    def test_approved_leverage_and_quantity_flow_through_verbatim_into_a_real_ioc_order(self):
        # bounded_marketable_ioc is the real, operator-authorized INITIAL
        # DEMO model (CPC_SUPPORTED_ENTRY_EXECUTION_MODELS is no longer
        # empty). Proves the sizing this branch returns is exactly the
        # approved-plan's own numbers, not a settings.risk-derived
        # recomputation, and that a real orders.entry object is built.
        candidate = cpc_candidate(
            entry_execution_model=MODULE.CPC_INITIAL_DEMO_ENTRY_EXECUTION_MODEL,
            quantity="0.25",
            entry_anchor="100",
            stop="90",
            target="120",
            leverage=5,
        )
        fake_book = {"symbol": "BTCUSDT", "ok": True, "best_bid": "99.9", "best_ask": "100.1"}
        fake_rules = {"BTCUSDT": {"tick_size": "0.1", "step_size": "0.01", "min_qty": "0.001"}}
        intent = self._with_mocked_quote_and_rules(
            fake_book, fake_rules, MODULE.build_cpc_intent, {}, candidate,
        )
        self.assertEqual(intent["leverage"], 5)
        self.assertEqual(intent["effective_leverage"], 5)
        self.assertEqual(intent["margin_type"], "ISOLATED")
        self.assertEqual(intent["entry_type"], "LIMIT")
        self.assertEqual(intent["cpc_approved_sizing"]["quantity"], "0.25")
        self.assertEqual(Decimal(intent["notional_usdt"]), Decimal("25"))
        order = intent["orders"]["entry"]
        self.assertEqual(order["side"], "BUY")
        self.assertEqual(order["type"], "LIMIT")
        self.assertEqual(order["timeInForce"], "IOC")
        self.assertEqual(order["newOrderRespType"], "RESULT")
        self.assertEqual(order["quantity"], "0.25")
        self.assertLessEqual(Decimal(order["price"]), Decimal("100.1") * Decimal("1.0015"))
        self.assertIn("newClientOrderId", order)

    def test_malformed_live_quote_rejects_instead_of_falling_back_to_market(self):
        candidate = cpc_candidate(entry_execution_model=MODULE.CPC_INITIAL_DEMO_ENTRY_EXECUTION_MODEL)
        fake_book = {"symbol": "BTCUSDT", "ok": False, "best_bid": None, "best_ask": None}
        fake_rules = {"BTCUSDT": {"tick_size": "0.1", "step_size": "0.01", "min_qty": "0.001"}}
        with self.assertRaises(MODULE.CpcIntentRejected) as ctx:
            self._with_mocked_quote_and_rules(
                fake_book, fake_rules, MODULE.build_cpc_intent, {}, candidate,
            )
        self.assertTrue(str(ctx.exception).startswith("cpc_entry_order_rejected:"))
        self.assertIn("cpc_entry_order_quote_not_ok", str(ctx.exception))

    def test_quantity_step_violation_rejects_instead_of_silently_shrinking_below_minimum(self):
        candidate = cpc_candidate(
            entry_execution_model=MODULE.CPC_INITIAL_DEMO_ENTRY_EXECUTION_MODEL,
            quantity="0.0005",
        )
        fake_book = {"symbol": "BTCUSDT", "ok": True, "best_bid": "99.9", "best_ask": "100.1"}
        fake_rules = {"BTCUSDT": {"tick_size": "0.1", "step_size": "0.0001", "min_qty": "0.001"}}
        with self.assertRaises(MODULE.CpcIntentRejected) as ctx:
            self._with_mocked_quote_and_rules(
                fake_book, fake_rules, MODULE.build_cpc_intent, {}, candidate,
            )
        self.assertIn("cpc_entry_order_quantity_below_minimum", str(ctx.exception))

    def test_legacy_candidate_is_never_dispatched_to_the_cpc_branch(self):
        # Regression: proves build_intent()'s routing guard, without
        # depending on the rest of the (separately tested elsewhere)
        # generic settings.risk pipeline actually completing successfully
        # against a minimal settings fixture.
        sentinel_exc = MODULE.CpcIntentRejected("should_not_be_called_for_legacy_candidates")
        original_build_cpc_intent = MODULE.build_cpc_intent
        MODULE.build_cpc_intent = lambda *_a, **_kw: (_ for _ in ()).throw(sentinel_exc)
        try:
            candidate = {
                "symbol": "ETHUSDT",
                "side": "long",
                "engine": "breakout_acceptance_continuation_1h",
                "source_plan": {"engine": "breakout_acceptance_continuation_1h", "side": "long"},
            }
            try:
                MODULE.build_intent({}, candidate)
            except Exception as exc:  # noqa: BLE001 - deliberately broad; only checking identity
                self.assertIsNot(exc, sentinel_exc)
        finally:
            MODULE.build_cpc_intent = original_build_cpc_intent


if __name__ == "__main__":
    unittest.main()

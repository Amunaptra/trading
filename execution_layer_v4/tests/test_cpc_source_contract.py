"""Local, no-network tests for execution_layer_v4/src/cpc_source_contract.py.

Pure module, no BinanceClient/network dependency, so no import skip guard
is needed here (unlike the submit_entry_once/run_decision_once test files).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cpc_source_contract as MODULE  # noqa: E402

import importlib.util as _importlib_util

_PROTECT_SPEC = _importlib_util.spec_from_file_location("protect_position_once", ROOT / "protect_position_once.py")
_PROTECT_MODULE = _importlib_util.module_from_spec(_PROTECT_SPEC)
assert _PROTECT_SPEC and _PROTECT_SPEC.loader
try:
    _PROTECT_SPEC.loader.exec_module(_PROTECT_MODULE)
except ModuleNotFoundError:
    _PROTECT_MODULE = None


def make_source_plan(**overrides: object) -> dict:
    plan = {
        "schema_version": MODULE.CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION,
        "target_count": 1,
        "side": "long",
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
        "margin_type": MODULE.CPC_MARGIN_TYPE,
    }
    plan.update(overrides)
    return plan


def make_intent(**overrides: object) -> dict:
    source_plan = overrides.pop("source_plan", None) or make_source_plan()
    intent = {
        "adapter_version": "cpc_v4_adapter_v1",
        "symbol": "BTCUSDT",
        "side": "long",
        "engine": MODULE.CPC_V4_ENGINE,
        "timeframe": MODULE.CPC_V4_TIMEFRAME,
        "plan_hash": "planhash-1",
        "candidate_id": "cand-1",
        "draft_id": "draft-1",
        "expires_at_ms": 1_700_000_600_000,
        "source_plan": source_plan,
    }
    intent.update(overrides)
    return intent


NOW_BEFORE_EXPIRY = 1_700_000_500_000
NOW_AFTER_EXPIRY = 1_700_000_700_000


class MatchesCpcV4SourcePlanTest(unittest.TestCase):
    def test_nonfinite_numbers_reject_without_exception(self):
        for value in ("NaN", "sNaN", "Infinity", "-Infinity"):
            with self.subTest(value=value):
                self.assertFalse(MODULE.matches_cpc_v4_source_plan(make_source_plan(quantity=value)))

    def test_corrupt_cpc_cannot_bypass_submit_validation(self):
        for changes in ({"target_count": 2}, {"approval_ref": None}, {"schema_version": "other"}):
            with self.subTest(changes=changes):
                intent = make_intent(source_plan=make_source_plan(engine=MODULE.CPC_V4_ENGINE, **changes))
                self.assertEqual(MODULE.cpc_pre_submit_validation(intent, NOW_BEFORE_EXPIRY),
                                 "cpc_v4_source_plan_registration_mismatch_at_submit")

    def test_missing_cpc_source_cannot_bypass_submit_validation(self):
        self.assertEqual(MODULE.cpc_pre_submit_validation({"engine": MODULE.CPC_V4_ENGINE}, NOW_BEFORE_EXPIRY),
                         "cpc_v4_source_plan_registration_mismatch_at_submit")

    def test_non_cpc_submit_lane_unchanged(self):
        self.assertIsNone(MODULE.cpc_pre_submit_validation({"engine": "legacy"}, NOW_BEFORE_EXPIRY))

    def test_valid_plan_matches(self):
        self.assertTrue(MODULE.matches_cpc_v4_source_plan(make_source_plan()))

    def test_rejects_non_mapping(self):
        self.assertFalse(MODULE.matches_cpc_v4_source_plan(None))
        self.assertFalse(MODULE.matches_cpc_v4_source_plan("plan"))

    def test_rejects_wrong_schema_version(self):
        self.assertFalse(MODULE.matches_cpc_v4_source_plan(make_source_plan(schema_version="other_v1")))

    def test_rejects_multi_target(self):
        self.assertFalse(MODULE.matches_cpc_v4_source_plan(make_source_plan(target_count=2)))

    def test_rejects_missing_identity_field(self):
        for field in MODULE._REQUIRED_SOURCE_PLAN_IDENTITY_FIELDS:
            with self.subTest(field=field):
                plan = make_source_plan(**{field: None})
                self.assertFalse(MODULE.matches_cpc_v4_source_plan(plan))

    def test_rejects_non_positive_numeric_field(self):
        for field in MODULE._REQUIRED_SOURCE_PLAN_NUMERIC_FIELDS:
            with self.subTest(field=field):
                plan = make_source_plan(**{field: "0"})
                self.assertFalse(MODULE.matches_cpc_v4_source_plan(plan))

    def test_rejects_missing_expiry(self):
        self.assertFalse(MODULE.matches_cpc_v4_source_plan(make_source_plan(expires_at_ms=0)))

    def test_rejects_missing_leverage(self):
        self.assertFalse(MODULE.matches_cpc_v4_source_plan(make_source_plan(leverage=None)))

    def test_rejects_non_positive_leverage(self):
        for bad in (0, -1, "not-a-number"):
            with self.subTest(bad=bad):
                self.assertFalse(MODULE.matches_cpc_v4_source_plan(make_source_plan(leverage=bad)))

    def test_rejects_boolean_leverage(self):
        self.assertFalse(MODULE.matches_cpc_v4_source_plan(make_source_plan(leverage=True)))

    def test_rejects_wrong_margin_type(self):
        for bad in ("CROSSED", "", None):
            with self.subTest(bad=bad):
                self.assertFalse(MODULE.matches_cpc_v4_source_plan(make_source_plan(margin_type=bad)))


class MatchesCpcV4IntentTest(unittest.TestCase):
    def test_valid_intent_matches(self):
        self.assertTrue(MODULE.matches_cpc_v4_intent(make_intent()))

    def test_rejects_wrong_engine(self):
        self.assertFalse(MODULE.matches_cpc_v4_intent(make_intent(engine="breakout_acceptance_continuation_1h")))

    def test_rejects_wrong_timeframe(self):
        self.assertFalse(MODULE.matches_cpc_v4_intent(make_intent(timeframe="15m")))

    def test_rejects_wrong_adapter_version(self):
        self.assertFalse(MODULE.matches_cpc_v4_intent(make_intent(adapter_version="some_other_adapter_v1")))

    def test_accepts_current_v2_adapter_version(self):
        self.assertTrue(MODULE.matches_cpc_v4_intent(
            make_intent(adapter_version="cpc_v4_adapter_v2")))

    def test_rejects_unregistered_future_adapter_version(self):
        self.assertFalse(MODULE.matches_cpc_v4_intent(
            make_intent(adapter_version="cpc_v4_adapter_v3")))

    def test_rejects_side_mismatch_between_intent_and_plan(self):
        intent = make_intent(side="short")  # source_plan.side stays "long"
        self.assertFalse(MODULE.matches_cpc_v4_intent(intent))

    def test_rejects_expiry_mismatch_between_intent_and_plan(self):
        intent = make_intent(expires_at_ms=1_700_000_999_000)
        self.assertFalse(MODULE.matches_cpc_v4_intent(intent))

    def test_rejects_draft_id_mismatch(self):
        intent = make_intent(draft_id="other-draft")
        self.assertFalse(MODULE.matches_cpc_v4_intent(intent))

    def test_rejects_embedded_plan_that_fails_its_own_validation(self):
        intent = make_intent(source_plan=make_source_plan(quantity="0"))
        self.assertFalse(MODULE.matches_cpc_v4_intent(intent))

    def test_never_matches_legacy_strategy_shaped_plan(self):
        legacy = {
            "engine": "breakout_acceptance_continuation_1h",
            "timeframe": "1h",
            "_v4_source_channel": "strategy_v4_source",
            "v4_strategy_source": True,
            "source_layer": "strategy_layer",
            "producer": "strategy_layer/build_v4_queue_once.py",
            "schema_version": "strategy_v4_plan_v1",
        }
        self.assertFalse(MODULE.matches_cpc_v4_intent(legacy))


class CpcV4PlanNotExpiredTest(unittest.TestCase):
    def test_not_expired_before_deadline(self):
        self.assertTrue(MODULE.cpc_v4_plan_not_expired(make_intent(), NOW_BEFORE_EXPIRY))

    def test_expired_after_deadline(self):
        self.assertFalse(MODULE.cpc_v4_plan_not_expired(make_intent(), NOW_AFTER_EXPIRY))

    def test_expired_exactly_at_deadline(self):
        intent = make_intent()
        self.assertFalse(MODULE.cpc_v4_plan_not_expired(intent, intent["expires_at_ms"]))

    def test_missing_expiry_is_treated_as_expired_not_unlimited(self):
        self.assertFalse(MODULE.cpc_v4_plan_not_expired({}, NOW_BEFORE_EXPIRY))


class RegisterCpcV4SourcePlanTest(unittest.TestCase):
    def test_valid_unexpired_intent_registers(self):
        flattened, reasons = MODULE.register_cpc_v4_source_plan(make_intent(), NOW_BEFORE_EXPIRY)
        self.assertEqual(reasons, [])
        self.assertIsNotNone(flattened)
        self.assertEqual(flattened["schema_version"], MODULE.CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION)
        self.assertEqual(flattened["target_count"], 1)
        self.assertEqual(flattened["symbol"], "BTCUSDT")
        self.assertEqual(flattened["engine"], MODULE.CPC_V4_ENGINE)
        self.assertEqual(flattened["timeframe"], MODULE.CPC_V4_TIMEFRAME)
        self.assertEqual(flattened["entry"], "40000")
        self.assertEqual(flattened["plan_hash"], "planhash-1")
        self.assertTrue(flattened["cpc_v4_source_registration"])
        self.assertEqual(flattened["leverage"], 2)
        self.assertEqual(flattened["margin_type"], MODULE.CPC_MARGIN_TYPE)

    def test_expired_intent_is_rejected_not_registered(self):
        flattened, reasons = MODULE.register_cpc_v4_source_plan(make_intent(), NOW_AFTER_EXPIRY)
        self.assertIsNone(flattened)
        self.assertIn("cpc_intent_expired", reasons)

    def test_mismatched_intent_is_rejected_with_reason(self):
        flattened, reasons = MODULE.register_cpc_v4_source_plan(make_intent(engine="other_engine"), NOW_BEFORE_EXPIRY)
        self.assertIsNone(flattened)
        self.assertIn("cpc_intent_registration_mismatch", reasons)

    def test_non_mapping_input_is_rejected(self):
        flattened, reasons = MODULE.register_cpc_v4_source_plan(None, NOW_BEFORE_EXPIRY)
        self.assertIsNone(flattened)
        self.assertIn("cpc_intent_not_mapping", reasons)

    @unittest.skipIf(_PROTECT_MODULE is None, "local working copy omits V4 runtime dependencies")
    def test_registered_plan_is_recognized_by_protect_position_once(self):
        flattened, _ = MODULE.register_cpc_v4_source_plan(make_intent(), NOW_BEFORE_EXPIRY)
        self.assertTrue(_PROTECT_MODULE.is_cpc_single_target_source_plan(flattened))
        self.assertEqual(
            MODULE.CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION,
            _PROTECT_MODULE.CPC_SINGLE_TARGET_SOURCE_SCHEMA_VERSION,
        )


class CpcV4ApprovedSizingTest(unittest.TestCase):
    """Pure sizing-contract tests. No submit_entry_once/BinanceClient import,
    so these never skip regardless of local optional-dependency availability.
    """

    def test_valid_plan_returns_verbatim_sizing_no_recomputation(self):
        plan = make_source_plan(quantity="0.25", entry_anchor="100", stop="90", target="120", leverage=5)
        sizing, reasons = MODULE.cpc_v4_approved_sizing(plan)
        self.assertEqual(reasons, [])
        self.assertIsNotNone(sizing)
        self.assertEqual(sizing["quantity"], MODULE.Decimal("0.25"))
        self.assertEqual(sizing["entry"], MODULE.Decimal("100"))
        self.assertEqual(sizing["stop"], MODULE.Decimal("90"))
        self.assertEqual(sizing["target"], MODULE.Decimal("120"))
        self.assertEqual(sizing["leverage"], 5)
        self.assertEqual(sizing["margin_type"], MODULE.CPC_MARGIN_TYPE)
        self.assertEqual(sizing["side"], "long")
        # Pure arithmetic (quantity * entry), never a margin/leverage policy choice.
        self.assertEqual(sizing["notional_usdt"], MODULE.Decimal("25"))

    def test_leverage_is_never_invented_when_missing(self):
        sizing, reasons = MODULE.cpc_v4_approved_sizing(make_source_plan(leverage=None))
        self.assertIsNone(sizing)
        self.assertIn("cpc_sizing_missing_or_invalid_leverage", reasons)

    def test_margin_type_is_never_invented_when_missing(self):
        sizing, reasons = MODULE.cpc_v4_approved_sizing(make_source_plan(margin_type=None))
        self.assertIsNone(sizing)
        self.assertTrue(any(r.startswith("cpc_sizing_unsupported_margin_type:") for r in reasons))

    def test_unsupported_margin_type_is_rejected_not_coerced(self):
        sizing, reasons = MODULE.cpc_v4_approved_sizing(make_source_plan(margin_type="CROSSED"))
        self.assertIsNone(sizing)
        self.assertIn("cpc_sizing_unsupported_margin_type:CROSSED", reasons)

    def test_missing_quantity_is_rejected_with_specific_reason(self):
        sizing, reasons = MODULE.cpc_v4_approved_sizing(make_source_plan(quantity=None))
        self.assertIsNone(sizing)
        self.assertIn("cpc_sizing_missing_or_invalid_quantity", reasons)

    def test_reports_every_missing_field_not_just_the_first(self):
        plan = make_source_plan(quantity=None, leverage=None, margin_type=None)
        sizing, reasons = MODULE.cpc_v4_approved_sizing(plan)
        self.assertIsNone(sizing)
        self.assertIn("cpc_sizing_missing_or_invalid_quantity", reasons)
        self.assertIn("cpc_sizing_missing_or_invalid_leverage", reasons)
        self.assertTrue(any(r.startswith("cpc_sizing_unsupported_margin_type:") for r in reasons))

    def test_non_mapping_input_is_rejected(self):
        sizing, reasons = MODULE.cpc_v4_approved_sizing(None)
        self.assertIsNone(sizing)
        self.assertEqual(reasons, ["cpc_sizing_plan_not_mapping"])

    def test_nonfinite_quantity_rejected_without_exception(self):
        for value in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(value=value):
                sizing, reasons = MODULE.cpc_v4_approved_sizing(make_source_plan(quantity=value))
                self.assertIsNone(sizing)

    def test_boolean_leverage_rejected(self):
        sizing, reasons = MODULE.cpc_v4_approved_sizing(make_source_plan(leverage=True))
        self.assertIsNone(sizing)
        self.assertIn("cpc_sizing_missing_or_invalid_leverage", reasons)


if __name__ == "__main__":
    unittest.main()

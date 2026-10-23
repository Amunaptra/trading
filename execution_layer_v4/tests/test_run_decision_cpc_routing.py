"""Local, no-network tests for the CPC V4 lane wired into run_decision_once.py:
is_cpc_v4_plan(), sanitize_cpc_v4_plans(), and their non-interference with
the existing native/strategy/shadow-mirror lanes.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
SPEC = importlib.util.spec_from_file_location("run_decision_once", ROOT / "run_decision_once.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
try:
    SPEC.loader.exec_module(MODULE)
except ModuleNotFoundError:
    MODULE = None


def cpc_plan(**overrides: object) -> dict:
    plan = {
        "schema_version": "cpc_single_target_source_plan_v1",
        "target_count": 1,
        "symbol": "BTCUSDT",
        "side": "long",
        "engine": "cpc_alpha_program_v1",
        "timeframe": "1h",
        "entry": "40000",
        "entry_anchor": "40000",
        "stop": "38000",
        "target": "42000",
        "quantity": "0.01",
        "plan_hash": "planhash-1",
        "draft_id": "draft-1",
        "candidate_id": "cand-1",
        "geometry_hash": "geomhash-1",
        "expires_at_ms": 1_700_000_600_000,
        "cost_acceptance_reference": "cost-ref-1",
        "portfolio_reservation_reference": "port-ref-1",
        "approval_ref": "approval-ref-1",
        "leverage": 2,
        "margin_type": "ISOLATED",
        "tradeable": True,
    }
    plan.update(overrides)
    return plan


NOW_BEFORE_EXPIRY = 1_700_000_500_000
NOW_AFTER_EXPIRY = 1_700_000_700_000


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class IsCpcV4PlanTest(unittest.TestCase):
    def test_recognizes_cpc_engine(self):
        self.assertTrue(MODULE.is_cpc_v4_plan(cpc_plan()))

    def test_rejects_native_engine(self):
        self.assertFalse(MODULE.is_cpc_v4_plan({"engine": "intraday_long_15m"}))

    def test_rejects_legacy_strategy_engine(self):
        self.assertFalse(MODULE.is_cpc_v4_plan({"engine": "breakout_acceptance_continuation_1h"}))

    def test_never_overlaps_strategy_allowlist(self):
        self.assertNotIn(MODULE.CPC_V4_ENGINE, MODULE.STRATEGY_ALLOWED_ENGINES)
        self.assertNotIn(MODULE.CPC_V4_ENGINE, MODULE.ALLOWED_ENGINES)


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class SanitizeCpcV4PlansTest(unittest.TestCase):
    def test_valid_unexpired_plan_is_kept(self):
        kept, moved, stats = MODULE.sanitize_cpc_v4_plans([cpc_plan()], NOW_BEFORE_EXPIRY)
        self.assertEqual(len(kept), 1)
        self.assertEqual(len(moved), 0)
        self.assertEqual(stats["kept"], 1)
        self.assertIsNone(kept[0]["quality_score"])
        self.assertEqual(kept[0]["quality_score_authority"], "not_scored_cpc_contract_validation_only")
        self.assertEqual(kept[0]["symbol"], "BTCUSDT")

    def test_expired_plan_is_moved_with_explicit_reason(self):
        kept, moved, stats = MODULE.sanitize_cpc_v4_plans([cpc_plan()], NOW_AFTER_EXPIRY)
        self.assertEqual(len(kept), 0)
        self.assertEqual(len(moved), 1)
        self.assertEqual(moved[0]["v4_block_reason"], "cpc_v4_plan_expired")

    def test_registration_mismatched_plan_is_moved_with_explicit_reason(self):
        bad = cpc_plan(schema_version="tampered_v1")
        kept, moved, stats = MODULE.sanitize_cpc_v4_plans([bad], NOW_BEFORE_EXPIRY)
        self.assertEqual(len(kept), 0)
        self.assertEqual(moved[0]["v4_block_reason"], "cpc_v4_plan_registration_mismatch")

    def test_missing_identity_field_is_moved_not_silently_accepted(self):
        bad = cpc_plan(approval_ref=None)
        kept, moved, stats = MODULE.sanitize_cpc_v4_plans([bad], NOW_BEFORE_EXPIRY)
        self.assertEqual(len(kept), 0)
        self.assertEqual(moved[0]["v4_block_reason"], "cpc_v4_plan_registration_mismatch")

    def test_never_fabricates_kept_result_for_empty_input(self):
        kept, moved, stats = MODULE.sanitize_cpc_v4_plans([], NOW_BEFORE_EXPIRY)
        self.assertEqual(kept, [])
        self.assertEqual(moved, [])
        self.assertEqual(stats["kept"], 0)


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class LegacyLanesUnaffectedTest(unittest.TestCase):
    def test_native_plan_still_goes_through_generic_sanitize_with_tp1_tp2(self):
        native_plan = {
            "symbol": "ETHUSDT",
            "side": "long",
            "engine": "intraday_long_15m",
            "timeframe": "15m",
            "entry": "2000",
            "stop": "1980",
            "tp1": "2040",
            "tp2": "2100",
            "risk_level": "low",
        }
        kept, moved, stats = MODULE.sanitize([native_plan])
        self.assertEqual(len(kept), 1)
        self.assertEqual(len(moved), 0)

    def test_cpc_plan_is_rejected_by_generic_sanitize_engine_allowlist(self):
        # CPC's engine is intentionally absent from ALLOWED_ENGINES and
        # STRATEGY_ALLOWED_ENGINES (no disguising as either lane), and CPC
        # plans have no tp1/tp2 for the generic metrics gate either. This
        # proves the generic sanitize() cannot accept a CPC plan by
        # accident, so main() must route CPC through its own lane, which it
        # does via is_cpc_v4_plan()/sanitize_cpc_v4_plans() before initial_tradeable
        # ever reaches sanitize().
        kept, moved, stats = MODULE.sanitize([cpc_plan()])
        self.assertEqual(len(kept), 0)
        self.assertTrue(any(m.get("v4_block_reason", "").startswith("qg_v4_engine_block:") for m in moved))


if __name__ == "__main__":
    unittest.main()

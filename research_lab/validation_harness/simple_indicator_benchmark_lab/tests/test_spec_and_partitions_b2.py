from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from research_lab.validation_harness.simple_indicator_benchmark_lab import run_development_b2
from research_lab.validation_harness.simple_indicator_benchmark_lab.cost_views import (
    LEGACY_BASE_ROUND_TRIP_BPS,
    LEGACY_STRESS_ROUND_TRIP_BPS,
    build_cost_views,
)
from research_lab.validation_harness.simple_indicator_benchmark_lab.engine_b2 import replay_campaign
from research_lab.validation_harness.simple_indicator_benchmark_lab.partitions import (
    PartitionAccessError,
    partition_plan,
    require_development_window,
)
from research_lab.validation_harness.simple_indicator_benchmark_lab.spec_b2 import STRATEGY_ID, build_spec

BASE_TIME = 1_700_000_000_000
BAR_MS = 3_600_000


class CostViewsB2Test(unittest.TestCase):
    def test_single_full_size_campaign_produces_the_required_cost_views(self):
        entry = 100.0
        atr = 2.0
        bars = pd.DataFrame(
            {
                "open_time": [BASE_TIME, BASE_TIME + BAR_MS],
                "close_time": [BASE_TIME + BAR_MS - 1, BASE_TIME + 2 * BAR_MS - 1],
                "open": [entry, entry],
                "high": [entry, 104.5],
                "low": [entry, 99.9],
                "close": [entry, 104.5],
            }
        )
        long_cross = pd.Series([False, False])
        short_cross = pd.Series([False, False])
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]), atr, long_cross, short_cross)
        campaign["symbol"] = "TESTUSDT"
        funding = pd.DataFrame(columns=["timestamp", "funding_rate"])
        views = build_cost_views(campaign, funding, bars)

        self.assertAlmostEqual(views["legacy_26bp_round_trip_net_bps"], views["gross_bps"] - LEGACY_BASE_ROUND_TRIP_BPS, places=9)
        self.assertAlmostEqual(views["legacy_39bp_round_trip_net_bps"], views["gross_bps"] - LEGACY_STRESS_ROUND_TRIP_BPS, places=9)
        self.assertAlmostEqual(views["break_even_round_trip_bps"], views["gross_bps"], places=9)
        self.assertIn("cost_model_v2_base", views)
        self.assertIn("cost_model_v2_stress", views)
        self.assertNotEqual(views["cost_model_v2_base"]["friction_bps"], views["cost_model_v2_stress"]["friction_bps"])


class PartitionFailClosedB2Test(unittest.TestCase):
    def test_development_window_is_accepted(self):
        plan = partition_plan()
        require_development_window(
            plan["development"]["start_inclusive"], plan["development"]["end_exclusive"]
        )  # must not raise

    def test_validation_window_is_rejected_by_default(self):
        plan = partition_plan()
        with self.assertRaises(PartitionAccessError):
            require_development_window(
                plan["validation"]["start_inclusive"], plan["validation"]["end_exclusive"]
            )

    def test_holdout_window_is_rejected_by_default(self):
        plan = partition_plan()
        with self.assertRaises(PartitionAccessError):
            require_development_window(
                plan["holdout"]["start_inclusive"], plan["holdout"]["end_exclusive"]
            )

    def test_runner_source_never_requests_validation_or_holdout(self):
        # B2's Development runner must be structurally incapable of selecting
        # Validation/Holdout: it must never pass allow_validation=True or
        # allow_holdout=True to the shared dataset loaders.
        source = Path(run_development_b2.__file__).read_text(encoding="utf-8")
        self.assertNotIn("allow_validation=True", source)
        self.assertNotIn("allow_holdout=True", source)

    def test_runner_has_no_validation_or_holdout_cli_argument(self):
        source = Path(run_development_b2.__file__).read_text(encoding="utf-8")
        self.assertNotIn("--validation", source)
        self.assertNotIn("--holdout", source)


class SpecSealB2Test(unittest.TestCase):
    def test_spec_hash_is_deterministic(self):
        first = build_spec()["spec_payload_sha256"]
        second = build_spec()["spec_payload_sha256"]
        self.assertEqual(first, second)

    def test_strategy_id_matches_frozen_spec(self):
        self.assertEqual(STRATEGY_ID, "simple_indicator_benchmark_vortex14_ema200_b2_v1")
        self.assertEqual(build_spec()["strategy_id"], STRATEGY_ID)

    def test_spec_declares_no_promotion_authority(self):
        spec = build_spec()
        self.assertEqual(spec["runtime_authority"], "NONE")
        self.assertFalse(spec["promotion_eligible"])
        self.assertFalse(spec["outcomes_observed_before_seal"])

    def test_tampering_changes_the_hash(self):
        spec = build_spec()
        tampered = dict(spec)
        tampered["risk"] = dict(tampered["risk"])
        tampered["risk"]["atr_stop_multiplier"] = 2.0
        tampered.pop("spec_payload_sha256")
        canonical = json.dumps(tampered, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        tampered_hash = hashlib.sha256(canonical).hexdigest()
        self.assertNotEqual(tampered_hash, spec["spec_payload_sha256"])

    def test_sealed_file_round_trips_and_matches_current_code(self):
        spec = build_spec()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spec.json"
            path.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            verified = run_development_b2.verify_spec_seal(path)
            self.assertEqual(verified["spec_payload_sha256"], spec["spec_payload_sha256"])

    def test_sealed_file_with_wrong_hash_is_rejected(self):
        spec = build_spec()
        spec["spec_payload_sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spec.json"
            path.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                run_development_b2.verify_spec_seal(path)

    def test_sealed_file_that_drifted_from_current_code_is_rejected(self):
        spec = build_spec()
        # Recompute a self-consistent hash for a tampered payload, so the
        # on-disk file "claims" to be internally sealed correctly, yet no
        # longer matches spec_b2.build_spec()'s current frozen numbers.
        tampered = dict(spec)
        tampered["risk"] = dict(tampered["risk"])
        tampered["risk"]["atr_target_multiplier"] = 3.0
        tampered.pop("spec_payload_sha256")
        canonical = json.dumps(tampered, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        tampered["spec_payload_sha256"] = hashlib.sha256(canonical).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spec.json"
            path.write_text(json.dumps(tampered, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                run_development_b2.verify_spec_seal(path)

    def test_checked_in_sealed_spec_matches_the_registry_and_current_code(self):
        root = Path(__file__).resolve().parents[4]
        registry = json.loads((root / "docs/arch/simple_indicator_benchmark_lab/spec_registry.json").read_text(encoding="utf-8"))
        entry = next(item for item in registry["strategies"] if item["strategy_id"] == STRATEGY_ID)
        spec_path = root / entry["path"]
        actual_file_sha256 = hashlib.sha256(spec_path.read_bytes()).hexdigest()
        self.assertEqual(actual_file_sha256, entry["file_sha256"])

        sealed = json.loads(spec_path.read_text(encoding="utf-8"))
        self.assertEqual(sealed["spec_payload_sha256"], entry["spec_payload_sha256"])

        verified = run_development_b2.verify_spec_seal(spec_path)  # raises if drifted from spec_b2.build_spec()
        self.assertEqual(verified["spec_payload_sha256"], entry["spec_payload_sha256"])


if __name__ == "__main__":
    unittest.main()

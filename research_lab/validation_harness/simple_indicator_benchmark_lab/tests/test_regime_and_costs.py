from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from research_lab.validation_harness.simple_indicator_benchmark_lab.cost_views import (
    LEGACY_BASE_ROUND_TRIP_BPS,
    LEGACY_STRESS_ROUND_TRIP_BPS,
    build_cost_views,
    prorated_funding_bps,
)
from research_lab.validation_harness.simple_indicator_benchmark_lab.engine import replay_campaign, replay_side_series
from research_lab.validation_harness.simple_indicator_benchmark_lab.partitions import (
    PartitionAccessError,
    partition_plan,
    require_development_window,
)
from research_lab.validation_harness.simple_indicator_benchmark_lab.spec_b1 import build_spec

BASE_TIME = 1_700_000_000_000
BAR_MS = 3_600_000


def make_context_bars(adx: float, closes: list[float], opens=None, highs=None, lows=None) -> pd.DataFrame:
    n = len(closes)
    opens = opens if opens is not None else list(closes)
    highs = highs if highs is not None else list(closes)
    lows = lows if lows is not None else list(closes)
    open_time = [BASE_TIME + i * BAR_MS for i in range(n)]
    return pd.DataFrame({
        "open_time": open_time,
        "close_time": [t + BAR_MS - 1 for t in open_time],
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "core.valid": [True] * n,
        "indicator.adx.1h.14": [adx] * n,
        "context.direction_score.1h.dmi14": [0.5] * n,
        "vol.percentile.1h.24.60d": [0.5] * n,
        "shock.state": [False] * n,
    })


class RegimeEligibilityTest(unittest.TestCase):
    def test_trend_variant_filters_out_ranging_signal_raw_variant_does_not(self):
        entry = 100.0
        bars = make_context_bars(adx=10.0, closes=[entry, entry, entry, entry])  # ADX<20 -> RANGING
        side_series = pd.Series([1, 0, 0, 0], dtype="int8")

        raw = replay_side_series("TESTUSDT", bars, side_series, variant="RAW")
        trend = replay_side_series("TESTUSDT", bars, side_series, variant="TREND")
        self.assertEqual(len(raw), 1)
        self.assertEqual(len(trend), 0)

    def test_trend_variant_accepts_trending_signal(self):
        entry = 100.0
        bars = make_context_bars(adx=30.0, closes=[entry, entry, entry, entry])  # ADX>=25 -> TRENDING
        side_series = pd.Series([1, 0, 0, 0], dtype="int8")

        trend = replay_side_series("TESTUSDT", bars, side_series, variant="TREND")
        self.assertEqual(len(trend), 1)

    def test_market_context_module_is_not_modified_by_this_lab(self):
        # Import path proves this lab consumes the existing, unmodified
        # MarketContextV0 classifier rather than a local reimplementation.
        from research_lab.alpha_program_v1.market_context_v0 import classify_market_context

        bars = make_context_bars(adx=30.0, closes=[100.0])
        context = classify_market_context("TESTUSDT", bars.iloc[0])
        self.assertEqual(context.trendiness_state, "TRENDING")
        self.assertTrue(context.valid)


class PartitionFailClosedTest(unittest.TestCase):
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

    def test_validation_window_only_opens_with_explicit_later_action(self):
        plan = partition_plan()
        require_development_window(
            plan["validation"]["start_inclusive"],
            plan["validation"]["end_exclusive"],
            allow_validation=True,
        )  # must not raise

    def test_reused_partition_boundaries_match_trendv0_precedent(self):
        plan = partition_plan()
        self.assertEqual(plan["development"]["days"], 328)
        self.assertEqual(plan["validation"]["days"], 109)
        self.assertEqual(plan["holdout"]["days"], 109)
        self.assertEqual(plan["development"]["start_inclusive"], "2025-02-01T00:00:00+00:00")
        self.assertEqual(plan["development"]["end_exclusive"], "2025-12-26T00:00:00+00:00")
        self.assertEqual(plan["validation"]["end_exclusive"], "2026-04-14T00:00:00+00:00")


class SpecSealTest(unittest.TestCase):
    def test_spec_hash_is_deterministic(self):
        first = build_spec()["spec_payload_sha256"]
        second = build_spec()["spec_payload_sha256"]
        self.assertEqual(first, second)

    def test_tampering_changes_the_hash(self):
        spec = build_spec()
        tampered = dict(spec)
        tampered["indicator"] = dict(tampered["indicator"])
        tampered["indicator"]["fast_span"] = 22
        tampered.pop("spec_payload_sha256")
        canonical = json.dumps(tampered, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        tampered_hash = hashlib.sha256(canonical).hexdigest()
        self.assertNotEqual(tampered_hash, spec["spec_payload_sha256"])

    def test_sealed_file_round_trips_and_matches_current_code(self):
        from research_lab.validation_harness.simple_indicator_benchmark_lab.run_development import verify_spec_seal

        spec = build_spec()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spec.json"
            path.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            verified = verify_spec_seal(path)
            self.assertEqual(verified["spec_payload_sha256"], spec["spec_payload_sha256"])

    def test_sealed_file_with_wrong_hash_is_rejected(self):
        from research_lab.validation_harness.simple_indicator_benchmark_lab.run_development import verify_spec_seal

        spec = build_spec()
        spec["spec_payload_sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spec.json"
            path.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                verify_spec_seal(path)

    def test_checked_in_sealed_spec_matches_the_registry_and_current_code(self):
        root = Path(__file__).resolve().parents[4]
        registry = json.loads((root / "docs/arch/simple_indicator_benchmark_lab/spec_registry.json").read_text(encoding="utf-8"))
        entry = next(item for item in registry["strategies"] if item["strategy_id"] == "simple_indicator_benchmark_ema_cross_b1_v1")
        spec_path = root / entry["path"]
        actual_file_sha256 = hashlib.sha256(spec_path.read_bytes()).hexdigest()
        self.assertEqual(actual_file_sha256, entry["file_sha256"])

        sealed = json.loads(spec_path.read_text(encoding="utf-8"))
        self.assertEqual(sealed["spec_payload_sha256"], entry["spec_payload_sha256"])

        from research_lab.validation_harness.simple_indicator_benchmark_lab.run_development import verify_spec_seal

        verified = verify_spec_seal(spec_path)  # raises if drifted from spec_b1.build_spec()
        self.assertEqual(verified["spec_payload_sha256"], entry["spec_payload_sha256"])


class CostViewsTest(unittest.TestCase):
    def test_legacy_and_break_even_views_are_flat_comparisons_of_gross(self):
        entry = 100.0
        bars = pd.DataFrame({
            "open_time": [BASE_TIME, BASE_TIME + BAR_MS],
            "close_time": [BASE_TIME + BAR_MS - 1, BASE_TIME + 2 * BAR_MS - 1],
            "open": [entry, entry],
            "high": [entry, 101.5],
            "low": [entry, 99.5],
            "close": [entry, 101.5],
        })
        campaign = replay_campaign(bars, 1, 1, int(bars.iloc[0]["close_time"]))
        campaign["symbol"] = "TESTUSDT"
        funding = pd.DataFrame(columns=["timestamp", "funding_rate"])
        views = build_cost_views(campaign, funding, bars)

        self.assertAlmostEqual(views["legacy_26bp_round_trip_net_bps"], views["gross_bps"] - LEGACY_BASE_ROUND_TRIP_BPS, places=9)
        self.assertAlmostEqual(views["legacy_39bp_round_trip_net_bps"], views["gross_bps"] - LEGACY_STRESS_ROUND_TRIP_BPS, places=9)
        self.assertAlmostEqual(views["break_even_round_trip_bps"], views["gross_bps"], places=9)
        self.assertIn("cost_model_v2_base", views)
        self.assertIn("cost_model_v2_stress", views)
        # BASE and STRESS friction differ (independently constructed, not one scaled from the other).
        self.assertNotEqual(views["cost_model_v2_base"]["friction_bps"], views["cost_model_v2_stress"]["friction_bps"])

    def test_funding_is_prorated_by_open_fraction_after_partial_exit(self):
        entry_time = BASE_TIME
        campaign = {
            "side": "LONG",
            "entry_time": entry_time,
            "entry_price": 100.0,
            "legs": [
                {"exit_reason": "TAKE_PROFIT_1", "price": 100.5, "fraction": 0.6, "exit_time": entry_time + BAR_MS},
                {"exit_reason": "FORCED_END_OF_DATA_CLOSE", "price": 100.2, "fraction": 0.4, "exit_time": entry_time + 3 * BAR_MS},
            ],
        }
        # One funding event before TP1 (full notional open) and one after (only 40% open).
        funding = pd.DataFrame({
            "timestamp": [entry_time + 30 * 60_000, entry_time + BAR_MS + 30 * 60_000],
            "funding_rate": [0.0001, 0.0001],
        })
        bars = pd.DataFrame({
            "open_time": [entry_time, entry_time + BAR_MS, entry_time + 2 * BAR_MS],
            "close_time": [entry_time + BAR_MS - 1, entry_time + 2 * BAR_MS - 1, entry_time + 3 * BAR_MS - 1],
            "open": [100.0, 100.5, 100.2],
            "high": [100.5, 100.6, 100.3],
            "low": [99.9, 100.1, 100.0],
            "close": [100.5, 100.2, 100.2],
        })
        base_bps, stress_bps = prorated_funding_bps(campaign, funding, bars)
        # event1 falls before bar0 closes, so mark falls back to bar0's open (100.0)
        # at open_fraction=1.0 (nothing closed yet).
        # event2 falls after bar0 closes (mark=100.5) at open_fraction=0.4 (TP1 already closed 60%).
        expected = (
            -0.0001 * (100.0 / 100.0) * 1.0 * 10_000.0
            + -0.0001 * (100.5 / 100.0) * 0.4 * 10_000.0
        )
        self.assertAlmostEqual(base_bps, expected, places=6)
        # Both events are adverse (LONG paying positive funding), so stress equals base here.
        self.assertAlmostEqual(stress_bps, base_bps, places=6)


if __name__ == "__main__":
    unittest.main()

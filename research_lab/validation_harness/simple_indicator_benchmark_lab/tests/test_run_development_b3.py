from __future__ import annotations

import inspect
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from research_lab.validation_harness.simple_indicator_benchmark_lab import run_development_b3
from research_lab.validation_harness.simple_indicator_benchmark_lab.spec_b3 import build_spec


class B3RunnerTests(unittest.TestCase):
    def test_runner_has_no_validation_or_holdout_override(self) -> None:
        source = inspect.getsource(run_development_b3)
        self.assertNotIn("allow_validation", source)
        self.assertNotIn("allow_holdout", source)

    def test_sealed_spec_verifies(self) -> None:
        root = Path(__file__).resolve().parents[4]
        path = root / "docs/arch/simple_indicator_benchmark_lab/B3RangeShockReversionSpecV1.json"
        sealed = run_development_b3.verify_spec_seal(path)
        self.assertFalse(sealed["outcomes_observed_before_seal"])
        self.assertEqual("NONE", sealed["runtime_authority"])

    def test_low_sample_is_inconclusive(self) -> None:
        campaign = {
            "symbol": "BTCUSDT",
            "side": "LONG",
            "entry_time": 1_738_368_000_000,
            "cost_views": {
                "gross_bps": 100.0,
                "cost_model_v2_base": {"net_bps": 80.0},
                "cost_model_v2_stress": {"net_bps": 70.0},
                "legacy_26bp_round_trip_net_bps": 74.0,
                "legacy_39bp_round_trip_net_bps": 61.0,
                "break_even_round_trip_bps": 100.0,
            },
        }
        campaigns = [dict(campaign) for _ in range(10)]
        per_symbol = {symbol: {"campaign_count": (10 if symbol == "BTCUSDT" else 0)} for symbol in (
            "ADAUSDT", "AVAXUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT",
            "ETHUSDT", "LINKUSDT", "SOLUSDT", "SUIUSDT", "XRPUSDT",
        )}
        result = run_development_b3.evaluate_primary(campaigns, per_symbol)
        self.assertEqual("B3_RANGE_INCONCLUSIVE_LOW_N", result["decision"])

    def test_empty_integration_report_is_json_safe_and_fail_closed(self) -> None:
        empty = {
            "campaigns": [],
            "event_count": 0,
            "canonical_shock_overlap_event_count": 0,
            "target_reached_before_entry": 0,
            "ignored_overlap": 0,
            "no_next_open": 0,
        }
        with patch.object(run_development_b3, "core_10_symbols", return_value=("BTCUSDT",)), patch.object(
            run_development_b3, "run_variant", return_value=empty
        ):
            report = run_development_b3.build_report(Path("."), build_spec())
        self.assertEqual("B3_RANGE_INCONCLUSIVE_LOW_N", report["primary_evaluation"]["decision"])
        self.assertFalse(report["scope"]["validation_read"])
        self.assertFalse(report["scope"]["holdout_read"])
        json.dumps(report, allow_nan=False)


if __name__ == "__main__":
    unittest.main()

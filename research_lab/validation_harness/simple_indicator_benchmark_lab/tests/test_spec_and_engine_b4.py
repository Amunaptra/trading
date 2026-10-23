from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from research_lab.validation_harness.simple_indicator_benchmark_lab.engine_b4 import (
    compute_b4_event_frame,
    replay_symbol,
)
from research_lab.validation_harness.simple_indicator_benchmark_lab.spec_b3 import build_spec as build_b3_spec
from research_lab.validation_harness.simple_indicator_benchmark_lab.spec_b4 import (
    PARENT_SPEC_PAYLOAD_SHA256,
    build_spec,
)
from research_lab.validation_harness.simple_indicator_benchmark_lab.spec_b4_v2 import (
    COST_MODEL_V1_SHA256,
    EXPECTED_VALIDATION_CAMPAIGNS,
    build_spec as build_v2_spec,
)


def feature_frame(n: int = 220) -> pd.DataFrame:
    step = 3_600_000
    index = np.arange(n)
    returns = np.where(index % 2 == 0, 0.001, -0.001).astype("float64")
    return pd.DataFrame(
        {
            "open_time": index * step,
            "close_time": (index + 1) * step - 1,
            "open": np.full(n, 100.0),
            "high": np.full(n, 100.5),
            "low": np.full(n, 99.5),
            "close": np.full(n, 100.0),
            "ret.log.1h.1": returns,
            "indicator.adx.1h.14": np.full(n, 19.0),
            "vol.atr.1h.14": np.full(n, 2.0),
            "shock.return_z.1h": np.zeros(n),
            "shock.range_ratio.1h": np.zeros(n),
            "shock.state": np.zeros(n, dtype=bool),
            "data.continuous": np.ones(n, dtype=bool),
        }
    )


class B4SpecTests(unittest.TestCase):
    def test_hash_is_deterministic_and_self_consistent(self) -> None:
        spec = build_spec()
        self.assertEqual(spec["spec_payload_sha256"], build_spec()["spec_payload_sha256"])
        payload = dict(spec)
        claimed = payload.pop("spec_payload_sha256")
        canonical = json.dumps(
            payload, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        self.assertEqual(claimed, hashlib.sha256(canonical).hexdigest())

    def test_parent_seal_and_posthoc_origin_are_explicit(self) -> None:
        spec = build_spec()
        self.assertEqual(PARENT_SPEC_PAYLOAD_SHA256, build_b3_spec()["spec_payload_sha256"])
        self.assertEqual("B3_RANGE_DEVELOPMENT_FAIL", spec["parent"]["result"])
        self.assertEqual(
            "POST_HOC_FROM_B3_DEVELOPMENT_SIDE_DECOMPOSITION", spec["hypothesis_origin"]
        )
        self.assertEqual("HYPOTHESIS_GENERATION_ONLY", spec["parent"]["development_evidence_role"])

    def test_only_new_degree_of_freedom_is_long_only(self) -> None:
        spec = build_spec()
        self.assertEqual("direction=LONG_ONLY", spec["inheritance"]["only_new_degree_of_freedom"])
        self.assertEqual("LONG_ONLY", spec["variant"]["side"])
        self.assertEqual(3.0, spec["inheritance"]["frozen_values"]["extreme_threshold"])
        self.assertEqual(20.0, spec["inheritance"]["frozen_values"]["adx14_t_minus_1_max_exclusive"])
        self.assertEqual(1.5, spec["inheritance"]["frozen_values"]["atr14_stop_multiplier"])
        self.assertEqual(12, spec["inheritance"]["frozen_values"]["maximum_held_closed_bars"])

    def test_confirmatory_partitions_are_closed_and_gates_predeclared(self) -> None:
        spec = build_spec()
        self.assertEqual("PROHIBITED", spec["partitions"]["development"]["b4_access"])
        self.assertIn("CLOSED", spec["partitions"]["validation"]["b4_access"])
        self.assertIn("CLOSED", spec["partitions"]["holdout"]["b4_access"])
        self.assertEqual(0.95, spec["validation_gate"]["bootstrap"]["confidence"])
        self.assertEqual(0.95, spec["holdout_gate_frozen_before_validation"]["bootstrap"]["confidence"])
        self.assertEqual(100, spec["validation_gate"]["minimum_completed_campaigns"])
        self.assertTrue(spec["outcome_integrity"]["no_b4_development_pass_or_runner"])

    def test_v2_corrects_to_canonical_protocol_before_outcomes(self) -> None:
        spec = build_v2_spec()
        self.assertEqual("HYP-RSR-LONG-0001-V1", spec["hypothesis_id"])
        self.assertFalse(spec["supersedes"]["v1_validation_read"])
        self.assertEqual(COST_MODEL_V1_SHA256, spec["cost_model"]["contract_sha256"])
        self.assertEqual(150, spec["validation_gate"]["minimum_completed_episodes"])
        self.assertEqual(8, spec["validation_gate"]["minimum_independent_7day_blocks"])
        self.assertIn("daily_net_sharpe_sqrt365", spec["validation_gate"])
        self.assertIn(
            "combined_oos_daily_net_sharpe_sqrt365",
            spec["holdout_gate_frozen_before_validation"],
        )

    def test_v2_capacity_block_does_not_read_validation(self) -> None:
        spec = build_v2_spec()
        capacity = spec["preopen_capacity_assessment"]
        self.assertAlmostEqual(49.18292682926829, EXPECTED_VALIDATION_CAMPAIGNS)
        self.assertEqual("DO_NOT_OPEN_CURRENT_VALIDATION_INCONCLUSIVE_NEAR_CERTAIN", capacity["decision"])
        self.assertFalse(capacity["validation_read"])
        self.assertLess(capacity["poisson_reference_probability_ge_150"], 1e-25)
        self.assertEqual("CLOSED_PREOPEN_CAPACITY_BLOCK", spec["partitions"]["validation"]["b4_access"])

    def test_checked_in_sealed_file_matches_code_when_present(self) -> None:
        root = Path(__file__).resolve().parents[4]
        path = root / "docs/arch/simple_indicator_benchmark_lab/B4LongRangeShockReversionSpecV1.json"
        if not path.exists():
            self.skipTest("sealed B4 artifact has not been generated")
        self.assertEqual(build_spec(), json.loads(path.read_text(encoding="utf-8")))

    def test_next_research_boundary_does_not_create_b5_or_open_partitions(self) -> None:
        root = Path(__file__).resolve().parents[4]
        registry = json.loads(
            (root / "docs/arch/simple_indicator_benchmark_lab/spec_registry.json").read_text(
                encoding="utf-8"
            )
        )
        boundary = registry["next_research_boundary"]
        self.assertEqual("NO_BUILD_CANDIDATE", boundary["status"])
        self.assertFalse(boundary["b5_strategy_created"])
        self.assertFalse(boundary["validation_or_holdout_opened"])
        self.assertTrue(
            (root / boundary["decision_path"]).is_file(),
            boundary["decision_path"],
        )


class B4EngineTests(unittest.TestCase):
    def test_positive_shock_is_not_eligible(self) -> None:
        frame = feature_frame()
        frame.loc[169, "ret.log.1h.1"] = 0.01
        event = compute_b4_event_frame(frame).iloc[169]
        self.assertEqual(-1, event["rsr.side"])
        self.assertFalse(event["b4.long_confirmatory_eligible"])

    def test_negative_shock_is_long_only(self) -> None:
        frame = feature_frame()
        frame.loc[169, "ret.log.1h.1"] = -0.01
        frame.loc[170:, ["open", "high", "low", "close"]] = [99.0, 99.5, 98.5, 99.0]
        event = compute_b4_event_frame(frame).iloc[169]
        self.assertEqual(1, event["rsr.side"])
        self.assertTrue(event["b4.long_confirmatory_eligible"])
        result = replay_symbol("BTCUSDT", frame)
        self.assertTrue(result["campaigns"])
        self.assertTrue(all(c["side"] == "LONG" for c in result["campaigns"]))

    def test_short_event_does_not_occupy_b4_campaign_state(self) -> None:
        frame = feature_frame()
        frame.loc[169, "ret.log.1h.1"] = 0.01
        frame.loc[170, "ret.log.1h.1"] = -0.02
        frame.loc[171:, ["open", "high", "low", "close"]] = [99.0, 99.5, 98.5, 99.0]
        result = replay_symbol("BTCUSDT", frame)
        self.assertEqual(1, result["event_count"])
        self.assertEqual(1, len(result["campaigns"]))
        self.assertEqual(170, result["campaigns"][0]["decision_index"])


if __name__ == "__main__":
    unittest.main()

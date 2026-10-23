from __future__ import annotations

import copy
import unittest

from research_lab.cpc_successor_v1.materializer import materialize_setup_snapshot


def evidence():
    structure = {
        "schema_version": "CPCSuccessorCausalStructureV1", "builder_version": "s1",
        "symbol": "BTCUSDT", "side": "long", "decision_time": 1_000_000,
        "source_1h_close": 999_999, "closed_bar_only": True, "status": "EVIDENCE_READY",
        "regime": {"state": "TRENDING", "direction": "UP", "confidence": 0.8},
        "movement": {"impulse_age_bars": 2, "pre_entry_extension_r": 0.4,
                     "remaining_target_space_r": 2.5, "risk_distance": 2.0},
        "momentum": {"directional_acceleration": 0.2, "decay_ratio": 1.1,
                     "divergence": "NONE"},
        "liquidity_context": {"quote_volume_24h": 5_000_000},
        "runtime_authority": "NONE", "execution_authority": "NONE",
    }
    timing = {
        "schema_version": "CPCSuccessorTimingEvidenceV1", "timing_version": "t1",
        "symbol": "BTCUSDT", "side": "long", "decision_time": 1_000_000,
        "as_of_ms": 1_300_000, "status": "CLOSED_5M_EVIDENCE",
        "retracement_depth_r": 0.3, "recovery_quality": 0.8, "recovery_proven": True,
        "runtime_authority": "NONE", "execution_authority": "NONE",
    }
    market = {
        "schema_version": "CPCSuccessorLiquidityCostEvidenceV1", "evidence_id": "e1",
        "symbol": "BTCUSDT", "side": "long", "as_of_ms": 1_302_000,
        "bbo_spread_bps": 1.0, "executable_depth_10bps_usdt": 100_000,
        "entry_vwap": 100.0, "gross_target_r": 2.0, "estimated_cost_r": 0.1,
        "cost_adjusted_target_r": 1.9,
        "runtime_authority": "NONE", "execution_authority": "NONE",
    }
    return structure, timing, market


class MaterializerTests(unittest.TestCase):
    def test_complete_identity_materializes(self) -> None:
        structure, timing, market = evidence()
        result = materialize_setup_snapshot(
            structure=structure, timing=timing, liquidity_cost=market
        )
        self.assertEqual(result["status"], "MATERIALIZED")
        self.assertEqual(result["snapshot"]["economics"]["net_target_r"], 1.9)
        self.assertFalse(result["snapshot"]["eligible_for_execution"])

    def test_rejected_control_is_frozen_without_becoming_eligible(self):
        structure, timing, market = evidence()
        structure.update(measurement_cohort='REJECTED_CONTROL',
                         selection_rejection_reasons=['regime_confidence_below_bound'])
        result = materialize_setup_snapshot(structure=structure, timing=timing, liquidity_cost=market)
        self.assertEqual(result['snapshot']['measurement_cohort'], 'REJECTED_CONTROL')
        self.assertEqual(result['snapshot']['selection_rejection_reasons'], ['regime_confidence_below_bound'])
        self.assertFalse(result['snapshot']['eligible_for_execution'])

    def test_side_mismatch_fails_closed(self) -> None:
        structure, timing, market = evidence()
        market["side"] = "short"
        result = materialize_setup_snapshot(
            structure=structure, timing=timing, liquidity_cost=market
        )
        self.assertEqual(result["reason_codes"], ["side_identity_mismatch"])

    def test_partial_structure_fails_closed(self) -> None:
        structure, timing, market = evidence()
        structure["status"] = "EVIDENCE_PARTIAL"
        result = materialize_setup_snapshot(
            structure=structure, timing=timing, liquidity_cost=market
        )
        self.assertEqual(result["reason_codes"], ["structure_not_ready"])

    def test_timing_market_skew_fails_closed(self) -> None:
        structure, timing, market = evidence()
        market["as_of_ms"] = timing["as_of_ms"] + 5_001
        result = materialize_setup_snapshot(
            structure=structure, timing=timing, liquidity_cost=market
        )
        self.assertEqual(result["reason_codes"], ["timing_market_asof_skew_exceeded"])

    def test_upstream_authority_fails_closed(self) -> None:
        structure, timing, market = evidence()
        altered = copy.deepcopy(timing)
        altered["execution_authority"] = "DEMO"
        result = materialize_setup_snapshot(
            structure=structure, timing=altered, liquidity_cost=market
        )
        self.assertEqual(result["reason_codes"], ["upstream_authority_invalid"])


if __name__ == "__main__":
    unittest.main()

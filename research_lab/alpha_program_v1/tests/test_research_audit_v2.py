from __future__ import annotations

import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class ResearchAuditV2Test(unittest.TestCase):
    def test_registry_counts_match_records_and_status_contract(self):
        path = ROOT / "docs/arch/alpha_program_v1/mechanism_status_registry_v2.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        actual = Counter(record["status"] for record in payload["mechanisms"])
        declared = payload["counts"]
        nonzero_declared = {key: value for key, value in declared.items() if value}
        self.assertEqual(set(actual), set(nonzero_declared))
        self.assertEqual(dict(actual), nonzero_declared)
        self.assertTrue(set(actual).issubset(set(payload["allowed_statuses"])))
        self.assertEqual(declared["PROMOTION_ELIGIBLE"], 0)
        self.assertEqual(payload["runtime_authority"], "NONE")

    def test_oi_result_is_explicitly_limited_window(self):
        path = ROOT / "docs/arch/alpha_program_v1/mechanism_status_registry_v2.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        oi = next(item for item in payload["mechanisms"] if item["id"] == "directional.oi_positioning_fade")
        self.assertEqual(oi["status"], "FALSIFIED_LOCAL")
        self.assertEqual(oi["qualifier"], "LIMITED_OI_WINDOW")
        self.assertIn("2026-04-16", oi["scope"])

    def test_data_manifest_has_no_runtime_authority(self):
        path = ROOT / "docs/arch/alpha_program_v1/data_provenance_manifest_v2.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(payload["runtime_authority"], "NONE")
        identifiers = {item["dataset_id"] for item in payload["datasets"]}
        self.assertEqual(
            identifiers,
            {
                "core10_um_1h_klines_18m",
                "core10_um_funding_18m",
                "um_open_interest_limited_history",
                "core10_um_15m_klines_development",
                "core10_spot_perp_bbo_depth_forward",
            },
        )
        forward = next(item for item in payload["datasets"] if item["dataset_id"] == "core10_spot_perp_bbo_depth_forward")
        self.assertEqual(forward["status"], "ACCUMULATING_NOT_DEVELOPMENT_READY")
        self.assertEqual(forward["runtime_authority"], "NONE")

    def test_factor_neutral_failure_is_bounded_and_not_promoted(self):
        path = ROOT / "docs/arch/alpha_program_v1/mechanism_status_registry_v2.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        item = next(
            record
            for record in payload["mechanisms"]
            if record["id"] == "relative_value.btc_factor_neutral_residual_convergence"
        )
        self.assertEqual(item["status"], "FALSIFIED_LOCAL")
        self.assertEqual(item["qualifier"], "FAILED_MULTILEG_ECONOMICS")
        self.assertEqual(payload["counts"]["PROMOTION_ELIGIBLE"], 0)

    def test_order_flow_failure_is_bounded_to_frozen_aggregate_formula(self):
        path = ROOT / "docs/arch/alpha_program_v1/mechanism_status_registry_v2.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        item = next(
            record
            for record in payload["mechanisms"]
            if record["id"] == "microstructure.aggressor_order_flow_persistence"
        )
        self.assertEqual(item["status"], "FALSIFIED_LOCAL")
        self.assertEqual(item["qualifier"], "FAILED_GROSS_AND_NET_COARSE_EQUIVALENT")


if __name__ == "__main__":
    unittest.main()

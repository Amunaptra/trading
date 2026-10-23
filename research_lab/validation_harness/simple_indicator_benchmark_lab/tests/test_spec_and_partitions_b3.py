from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from research_lab.validation_harness.simple_indicator_benchmark_lab.spec_b3 import build_spec


class B3SpecTests(unittest.TestCase):
    def test_hash_is_deterministic_and_self_consistent(self) -> None:
        first = build_spec()
        second = build_spec()
        self.assertEqual(first["spec_payload_sha256"], second["spec_payload_sha256"])
        payload = dict(first)
        claimed = payload.pop("spec_payload_sha256")
        canonical = json.dumps(
            payload, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        self.assertEqual(claimed, hashlib.sha256(canonical).hexdigest())

    def test_primary_and_diagnostic_roles_are_frozen(self) -> None:
        spec = build_spec()
        variants = {v["variant_id"]: v for v in spec["variants"]}
        self.assertTrue(variants["RSR_CONTEXT_PRIMARY"]["may_issue_development_decision"])
        self.assertFalse(variants["RSR_RAW_DIAGNOSTIC"]["may_issue_development_decision"])
        self.assertIn("cannot replace primary after outcomes", variants["RSR_RAW_DIAGNOSTIC"]["prohibitions"])

    def test_feature_ownership_and_no_semantic_collision(self) -> None:
        spec = build_spec()
        metric = spec["feature_ownership"]["hypothesis_metric"]
        self.assertEqual("rsr.signed_return_sigma_1h_168", metric["feature_id"])
        self.assertFalse(metric["reusable_shared_feature"])
        self.assertTrue(spec["event_metric"]["not_a_zscore"])
        self.assertFalse(spec["signal"]["canonical_shock_veto"])

    def test_partition_and_outcome_boundaries_are_closed(self) -> None:
        spec = build_spec()
        self.assertFalse(spec["outcomes_observed_before_seal"])
        self.assertEqual("OPEN_FOR_DEVELOPMENT_ONLY", spec["partitions"]["development"]["state"])
        self.assertIn("CLOSED", spec["partitions"]["validation"]["state"])
        self.assertIn("CLOSED", spec["partitions"]["holdout"]["state"])

    def test_sealed_file_matches_build_spec_when_present(self) -> None:
        root = Path(__file__).resolve().parents[4]
        sealed_path = root / "docs/arch/simple_indicator_benchmark_lab/B3RangeShockReversionSpecV1.json"
        if not sealed_path.exists():
            self.skipTest("sealed B3 artifact has not been generated")
        self.assertEqual(build_spec(), json.loads(sealed_path.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()

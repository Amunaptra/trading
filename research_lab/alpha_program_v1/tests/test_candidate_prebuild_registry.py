from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class CandidatePrebuildRegistryTest(unittest.TestCase):
    def test_all_three_preoutcome_specs_match_sealed_hashes(self):
        registry_path = ROOT / "docs/arch/alpha_program_v1/candidate_prebuild_registry.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        self.assertEqual(registry["candidate_count"], 3)
        self.assertEqual(registry["family_trial_count"], 3)
        self.assertFalse(registry["outcomes_observed_before_seal"])
        self.assertEqual(registry["runtime_authority"], "NONE")
        for candidate in registry["candidates"]:
            path = ROOT / candidate["path"]
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(candidate["sha256"], actual, candidate["candidate_id"])
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["candidate_id"], candidate["candidate_id"])
            self.assertEqual(payload["runtime_authority"], "NONE")

    def test_only_factor_neutral_has_one_time_development_authority(self):
        path = ROOT / "docs/arch/alpha_program_v1/candidate_prebuild_registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        authorized = [
            item["candidate_id"]
            for item in registry["candidates"]
            if item["development_authority"] == "AUTHORIZED_ONCE_DEVELOPMENT_ONLY"
        ]
        self.assertEqual(authorized, ["HYP-FACTOR-NEUTRAL-RESIDUAL-0006-V0"])

    def test_factor_neutral_outcome_registry_matches_immutable_artifact(self):
        path = ROOT / "docs/arch/alpha_program_v1/candidate_outcome_registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(registry["runtime_authority"], "NONE")
        result = next(
            item
            for item in registry["candidates"]
            if item["candidate_id"] == "HYP-FACTOR-NEUTRAL-RESIDUAL-0006-V0"
        )
        artifact = ROOT / result["result_path"]
        self.assertEqual(hashlib.sha256(artifact.read_bytes()).hexdigest(), result["result_file_sha256"])
        payload = json.loads(artifact.read_text(encoding="utf-8"))
        claimed = payload.pop("report_payload_sha256")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(hashlib.sha256(canonical).hexdigest(), claimed)
        self.assertEqual(claimed, result["result_payload_sha256"])
        self.assertFalse(payload["scope"]["validation_read"])
        self.assertFalse(payload["scope"]["holdout_read"])
        self.assertEqual(payload["verdict"], "FALSIFIED_LOCAL_RELATIVE_VALUE")

    def test_order_flow_coarse_result_blocks_unnecessary_aggtrades_backfill(self):
        path = ROOT / "docs/arch/alpha_program_v1/candidate_outcome_registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        result = next(
            item
            for item in registry["candidates"]
            if item["candidate_id"] == "HYP-ORDER-FLOW-PERSISTENCE-0004-V0"
        )
        self.assertEqual(result["status"], "REJECT_PREBUILD_ECONOMICS_NO_AGGTRADES_BACKFILL")
        artifact = ROOT / result["result_path"]
        self.assertEqual(hashlib.sha256(artifact.read_bytes()).hexdigest(), result["result_file_sha256"])
        payload = json.loads(artifact.read_text(encoding="utf-8"))
        claimed = payload.pop("report_payload_sha256")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(hashlib.sha256(canonical).hexdigest(), claimed)
        self.assertEqual(claimed, result["result_payload_sha256"])
        self.assertFalse(payload["scope"]["validation_read"])
        self.assertFalse(payload["scope"]["holdout_read"])
        self.assertEqual(payload["verdict"], "REJECT_COARSE_PROXY_PREBUILD_ECONOMICS")

    def test_basis_prebuild_rejection_and_prior_data_audit_are_both_immutable(self):
        path = ROOT / "docs/arch/alpha_program_v1/candidate_outcome_registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        result = next(
            item
            for item in registry["candidates"]
            if item["candidate_id"] == "HYP-PERP-BASIS-CONVERGENCE-0005-V0"
        )
        self.assertEqual(result["status"], "REJECT_PREBUILD_ECONOMICS_NO_ENTRY_ELIGIBLE")
        self.assertEqual(result["outcome_runs"], 0)
        self.assertFalse(result["validation_read"])
        self.assertFalse(result["holdout_read"])

        outcome = ROOT / result["result_path"]
        self.assertEqual(hashlib.sha256(outcome.read_bytes()).hexdigest(),
                         result["result_file_sha256"])
        outcome_payload = json.loads(outcome.read_text(encoding="utf-8"))
        claimed_outcome = outcome_payload.pop("payload_sha256")
        canonical_outcome = json.dumps(
            outcome_payload, sort_keys=True, separators=(",", ":")
        ).encode()
        self.assertEqual(hashlib.sha256(canonical_outcome).hexdigest(), claimed_outcome)
        self.assertEqual(claimed_outcome, result["result_payload_sha256"])
        self.assertEqual(outcome_payload["decision"], result["status"])
        self.assertEqual(outcome_payload["sample_gate"]["qualifying_raw_observations"], 0)
        self.assertFalse(outcome_payload["outcomes_read"])

        # The earlier readiness audit remains immutable historical evidence;
        # the later forward-capture economics gate supersedes only candidate
        # status, not the audit record itself.
        audit = ROOT / result["data_audit_path"]
        self.assertEqual(hashlib.sha256(audit.read_bytes()).hexdigest(),
                         result["data_audit_file_sha256"])
        payload = json.loads(audit.read_text(encoding="utf-8"))
        claimed = payload.pop("manifest_payload_sha256")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(hashlib.sha256(canonical).hexdigest(), claimed)
        self.assertEqual(claimed, result["data_audit_payload_sha256"])
        self.assertEqual(payload["readiness"]["classification"], "BLOCKED_DATA_NOT_READY")
        self.assertFalse(payload["readiness"]["development_authorized"])


if __name__ == "__main__":
    unittest.main()

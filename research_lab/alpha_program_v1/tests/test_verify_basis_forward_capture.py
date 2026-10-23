from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.basis_forward_capture import HashChainJsonlWriter
from research_lab.alpha_program_v1.verify_basis_forward_capture import verify_capture_root


def record(close_ms: int) -> dict:
    return {
        "schema_version": "BasisForwardObservationV1",
        "runtime_authority": "NONE",
        "captured_at_ms": close_ms + 1_000,
        "observation_close_ms": close_ms,
        "symbols_expected": 1,
        "symbols_eligible": 1,
        "symbols_ineligible": 0,
        "observations": [{"symbol": "BTCUSDT", "eligible": True, "reason_codes": []}],
    }


class VerifyBasisForwardCaptureTest(unittest.TestCase):
    def test_valid_chain_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            writer = HashChainJsonlWriter(root)
            writer.append(record(1_700_000_000_000))
            writer.append(record(1_700_000_300_000))
            result = verify_capture_root(root)
            self.assertTrue(result["verified"])
            self.assertEqual(result["records"], 2)
            self.assertEqual(result["eligible_observations"], 2)

    def test_tampered_payload_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            writer = HashChainJsonlWriter(root)
            path, _ = writer.append(record(1_700_000_000_000))
            payload = json.loads(path.read_text())
            payload["symbols_eligible"] = 0
            path.write_text(json.dumps(payload) + "\n")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                verify_capture_root(root)


if __name__ == "__main__":
    unittest.main()

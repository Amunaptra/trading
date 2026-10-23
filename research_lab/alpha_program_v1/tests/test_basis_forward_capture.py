from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.basis_forward_capture import (
    CAPTURE_SETTLE_MS,
    BUCKET_MS,
    HashChainJsonlWriter,
    evaluate_symbol,
    next_capture_ms,
    normalize_bbo,
    normalize_depth,
)


def bbo(venue: str, received: int) -> dict:
    return normalize_bbo(
        venue,
        "BTCUSDT",
        {"b": "100", "B": "2", "a": "101", "A": "3", "u": 9, "E": received - 5},
        received,
    )


def depth(venue: str, received: int) -> dict:
    return normalize_depth(
        venue,
        "BTCUSDT",
        {"b": [["100", "2"], ["99", "4"]], "a": [["101", "3"], ["102", "5"]], "u": 10},
        received,
    )


class BasisForwardCaptureTest(unittest.TestCase):
    def test_next_capture_is_next_closed_boundary_plus_settle(self):
        now = 17 * BUCKET_MS + 12_345
        self.assertEqual(next_capture_ms(now), 18 * BUCKET_MS + CAPTURE_SETTLE_MS)

    def test_complete_fresh_state_is_eligible(self):
        now = 1_000_000
        latest = {
            "spot": {"BTCUSDT": {"bbo": bbo("spot", now - 100), "depth": depth("spot", now - 100)}},
            "perpetual": {
                "BTCUSDT": {"bbo": bbo("perpetual", now - 150), "depth": depth("perpetual", now - 150)}
            },
        }
        result = evaluate_symbol("BTCUSDT", latest, {"spot": now - 50, "perpetual": now - 60}, now)
        self.assertTrue(result["eligible"])
        self.assertEqual(result["reason_codes"], [])

    def test_missing_and_stale_components_fail_closed(self):
        now = 1_000_000
        latest = {"spot": {}, "perpetual": {}}
        result = evaluate_symbol("BTCUSDT", latest, {"spot": None, "perpetual": now - 10_000}, now)
        self.assertFalse(result["eligible"])
        self.assertIn("SPOT_BBO_MISSING", result["reason_codes"])
        self.assertIn("PERPETUAL_CONNECTION_STALE", result["reason_codes"])

    def test_cross_venue_depth_skew_above_freshness_limit_fails(self):
        now = 1_000_000
        latest = {
            "spot": {"BTCUSDT": {"bbo": bbo("spot", now), "depth": depth("spot", now)}},
            "perpetual": {
                "BTCUSDT": {"bbo": bbo("perpetual", now), "depth": depth("perpetual", now - 3_001)}
            },
        }
        result = evaluate_symbol("BTCUSDT", latest, {"spot": now, "perpetual": now}, now)
        self.assertFalse(result["eligible"])
        self.assertIn("CROSS_VENUE_DEPTH_SKEW", result["reason_codes"])

    def test_depth_order_and_crossed_book_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "descending"):
            normalize_depth(
                "spot",
                "BTCUSDT",
                {"b": [["99", "1"], ["100", "1"]], "a": [["101", "1"], ["102", "1"]]},
                1,
            )
        with self.assertRaisesRegex(ValueError, "crossed"):
            normalize_bbo("spot", "BTCUSDT", {"b": "101", "B": "1", "a": "100", "A": "1"}, 1)

    def test_writer_chains_records_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            writer = HashChainJsonlWriter(root)
            path, first_hash = writer.append({"captured_at_ms": 1_700_000_000_000, "value": 1})
            _, second_hash = writer.append({"captured_at_ms": 1_700_000_300_000, "value": 2})
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertIsNone(rows[0]["previous_record_sha256"])
            self.assertEqual(rows[1]["previous_record_sha256"], first_hash)
            self.assertNotEqual(first_hash, second_hash)
            restarted = HashChainJsonlWriter(root)
            self.assertEqual(restarted.previous_record_sha256, second_hash)
            payload = dict(rows[1])
            claimed = payload.pop("record_sha256")
            canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
            self.assertEqual(hashlib.sha256(canonical).hexdigest(), claimed)


if __name__ == "__main__":
    unittest.main()

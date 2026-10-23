from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.hyperliquid_canonical_partition_audit import (
    DISPUTED_HEIGHTS,
    EXPECTED_SCHEMA_SIGNATURE,
    OFFICIAL_HEIGHTS,
    PRIMARY_FILES,
    WINDOW_END,
    WINDOW_START,
    MirrorContractError,
    _validated_official_header,
    block_envelope_identity,
    build_report,
    classify_window,
    decide_gate,
    read_window,
    select_audit_files,
)


def _spec(name: str, family: str, low: int, high: int, size: int = 1) -> dict:
    return {
        "file": name,
        "family": family,
        "bytes": size,
        "min_block_number": low,
        "max_block_number": high,
        "schema_signature": EXPECTED_SCHEMA_SIGNATURE,
    }


def _official(height: int, txs: int = 0) -> dict:
    return {
        "requested_height": height,
        "returned_height": height,
        "block_time_ms": height * 10,
        "block_hash": f"0x{height:x}",
        "num_txs": txs,
    }


class HyperliquidCanonicalPartitionAuditTest(unittest.TestCase):
    def test_block_identity_is_exact_and_order_sensitive(self):
        left = block_envelope_identity(
            block_number=1,
            block_time="2025-01-01T00:00:00.000000001",
            events=json.dumps([["a", {"px": "1.0"}], ["b", {"px": "2"}]]),
        )
        same = block_envelope_identity(
            block_number=1,
            block_time="2025-01-01T00:00:00.000000001",
            events=json.dumps([["a", {"px": "1.0"}], ["b", {"px": "2"}]]),
        )
        reordered = block_envelope_identity(
            block_number=1,
            block_time="2025-01-01T00:00:00.000000001",
            events=json.dumps([["b", {"px": "2"}], ["a", {"px": "1.0"}]]),
        )
        formatting = block_envelope_identity(
            block_number=1,
            block_time="2025-01-01T00:00:00.000000001",
            events=json.dumps([["a", {"px": "1"}], ["b", {"px": "2"}]]),
        )
        self.assertEqual(left["identity_sha256"], same["identity_sha256"])
        self.assertNotEqual(left["identity_sha256"], reordered["identity_sha256"])
        self.assertNotEqual(left["identity_sha256"], formatting["identity_sha256"])

    def test_metadata_selection_includes_every_covering_file_and_boundaries(self):
        entries = [
            _spec(PRIMARY_FILES[0], "hourly", 676713900, 676713998),
            _spec(PRIMARY_FILES[1], "hourly", 676714001, 676714100),
            _spec("fills.parquet", "fills_batch", 1, 999999999),
            _spec("u1.parquet", "universal", DISPUTED_HEIGHTS[0], DISPUTED_HEIGHTS[0]),
            _spec("later.parquet", "batch_upto", 700000000, 800000000),
        ]
        selected = select_audit_files({"entries": entries})
        self.assertEqual(
            {row["file"] for row in selected},
            {PRIMARY_FILES[0], PRIMARY_FILES[1], "fills.parquet", "u1.parquet"},
        )

    def test_metadata_schema_mismatch_fails_closed(self):
        entries = [
            _spec(PRIMARY_FILES[0], "hourly", 1, 676713998),
            _spec(PRIMARY_FILES[1], "hourly", 676714001, 999999999),
            {**_spec("bad.parquet", "universal", 1, 999999999), "schema_signature": "bad"},
        ]
        with self.assertRaisesRegex(MirrorContractError, "metadata_schema_mismatch"):
            select_audit_files({"entries": entries})

    def test_classification_distinguishes_exact_missing_and_raw_mismatch(self):
        specs = [
            _spec(PRIMARY_FILES[0], "hourly", 1, 10),
            _spec("supp.parquet", "fills_batch", 1, 10),
        ]
        a = {"identity_version": "v", "identity_sha256": "a", "block_number": 1, "block_time_ns": 10, "event_count": 0}
        b = {**a, "identity_sha256": "b", "block_number": 2}
        rows = {
            PRIMARY_FILES[0]: [a, {**a, "block_number": 2}],
            "supp.parquet": [a, b],
        }
        result = classify_window(specs, rows, window_start=1, window_end=3)
        self.assertEqual([row["status"] for row in result], [
            "EXACT_DUPLICATE",
            "RAW_IDENTITY_MISMATCH_REVIEW_REQUIRED",
            "MISSING_IN_ALL_METADATA_COVERING_FILES",
        ])

    def test_official_header_keeps_only_minimal_fields(self):
        result = _validated_official_header(
            10,
            {
                "type": "blockDetails",
                "blockDetails": {
                    "height": 10,
                    "blockTime": 20,
                    "hash": "0xabc",
                    "numTxs": 2,
                    "txs": [{"secret": "not-persisted"}],
                },
            },
        )
        self.assertEqual(set(result), {"requested_height", "returned_height", "block_time_ms", "block_hash", "num_txs"})

    def test_nonempty_official_missing_block_blocks_source(self):
        window = [
            {"block_number": height, "status": "MISSING_IN_ALL_METADATA_COVERING_FILES", "copies": []}
            for height in range(676713995, 676714004)
        ]
        headers = [_official(height, 988 if height == DISPUTED_HEIGHTS[0] else 1) for height in OFFICIAL_HEIGHTS]
        self.assertEqual(decide_gate(window, headers), "BLOCKED_SOURCE_INCOMPLETE")

    def test_raw_mismatch_blocks_before_completeness(self):
        window = [
            {"block_number": height, "status": "SUPPLEMENT_ONLY", "copies": [{"block_time_ns": height * 10_000_000}]}
            for height in range(676713995, 676714004)
        ]
        window[0]["status"] = "RAW_IDENTITY_MISMATCH_REVIEW_REQUIRED"
        self.assertEqual(decide_gate(window, [_official(height) for height in OFFICIAL_HEIGHTS]), "RAW_IDENTITY_MISMATCH_REVIEW_REQUIRED")

    def test_repaired_boundary_can_pass_only_with_neighbor_time_parity(self):
        window = [
            {
                "block_number": height,
                "status": "SUPPLEMENT_ONLY" if height in DISPUTED_HEIGHTS else "EXACT_DUPLICATE",
                "copies": [{"block_time_ns": height * 10_000_000}],
            }
            for height in range(676713995, 676714004)
        ]
        headers = [_official(height) for height in OFFICIAL_HEIGHTS]
        self.assertEqual(decide_gate(window, headers), "BOUNDARY_COMPLETENESS_PASS")
        headers[-1] = {**headers[-1], "block_time_ms": headers[-1]["block_time_ms"] + 1}
        self.assertEqual(decide_gate(window, headers), "OFFICIAL_NEIGHBOR_TIME_MISMATCH")

    def test_predicate_reader_returns_only_requested_window(self):
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            self.skipTest("pyarrow is not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            name = PRIMARY_FILES[0]
            path = root / name
            table = pa.table(
                {
                    "local_time": ["2025-01-01T00:00:00"] * 3,
                    "block_time": ["2025-01-01T00:00:00"] * 3,
                    "block_number": [WINDOW_START - 1, WINDOW_START, WINDOW_END + 1],
                    "events": ["[]", "[]", "[]"],
                    "_src": ["x", "x", "x"],
                }
            )
            pq.write_table(table, path)
            rows = read_window(root, [_spec(name, "hourly", 1, 999999999, path.stat().st_size)])
            self.assertEqual([row["block_number"] for row in rows[name]], [WINDOW_START])


if __name__ == "__main__":
    unittest.main()

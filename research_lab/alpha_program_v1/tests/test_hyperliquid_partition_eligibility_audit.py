from __future__ import annotations

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from research_lab.alpha_program_v1.hyperliquid_partition_eligibility_audit import (
    EXPECTED_SCHEMA_SIGNATURE,
    KNOWN_MISSING_HEIGHTS,
    KNOWN_QUARANTINE_FILE,
    MirrorContractError,
    build_manifest,
    candidate_exclusion_interval,
    classify_boundaries,
    scan_hourly_files,
    select_hourly_files,
)


def _spec(name: str, low: int, high: int, rows: int = 2) -> dict:
    return {
        "file": name,
        "family": "hourly",
        "bytes": 1,
        "rows": rows,
        "min_block_number": low,
        "max_block_number": high,
        "schema_signature": EXPECTED_SCHEMA_SIGNATURE,
        "hourly_partition_status": "PASS_METADATA_PARTITION",
    }


def _observation(name: str, low: int, high: int, rows: int = 2) -> dict:
    return {
        "file": name,
        "partition_start_utc": "2025-07-27T00:00:00Z",
        "compressed_bytes": 1,
        "rows": rows,
        "first_block": low,
        "last_block": high,
        "first_block_time": "2025-07-27T00:00:00",
        "last_block_time": "2025-07-27T00:00:01",
        "source_values": [f"{int(name[-10:-8])}.lz4"],
        "content_contract_pass": True,
        "errors": [],
    }


class HyperliquidPartitionEligibilityAuditTest(unittest.TestCase):
    def setUp(self):
        self.left = "node_fills_by_block_hourly_20250727_10.parquet"
        self.right = "node_fills_by_block_hourly_20250727_12.parquet"
        self.specs = [
            _spec(self.left, 100, 101),
            _spec(KNOWN_QUARANTINE_FILE, 102, 676_713_998),
            _spec(self.right, 676_714_001, 676_714_002),
        ]

    def test_candidate_exclusion_expands_in_correct_directions(self):
        result = candidate_exclusion_interval(
            lookback=timedelta(minutes=30), outcome_horizon=timedelta(hours=2)
        )
        self.assertEqual(result["start_inclusive"], "2025-07-27T09:00:00Z")
        self.assertEqual(result["end_exclusive"], "2025-07-27T12:30:00Z")

    def test_selection_is_chronological_and_requires_known_partition(self):
        selected = select_hourly_files({"entries": list(reversed(self.specs))})
        self.assertEqual([row["file"] for row in selected], [self.left, KNOWN_QUARANTINE_FILE, self.right])
        with self.assertRaisesRegex(MirrorContractError, "known_quarantine_partition_missing"):
            select_hourly_files({"entries": [self.specs[0], self.specs[2]]})

    def test_exact_known_gap_is_named(self):
        observations = [
            _observation(self.left, 100, 101),
            _observation(KNOWN_QUARANTINE_FILE, 102, 676_713_998),
            _observation(self.right, 676_714_001, 676_714_002),
        ]
        boundaries = classify_boundaries(observations)
        self.assertEqual(boundaries[0]["status"], "CONTIGUOUS")
        self.assertEqual(boundaries[1]["status"], "KNOWN_QUARANTINED_GAP")
        self.assertEqual(tuple(boundaries[1]["missing_heights"]), KNOWN_MISSING_HEIGHTS)

    def test_manifest_keeps_global_false_and_only_known_partition_ineligible(self):
        observations = [
            _observation(self.left, 100, 101),
            _observation(KNOWN_QUARANTINE_FILE, 102, 676_713_998),
            _observation(self.right, 676_714_001, 676_714_002),
        ]
        report = build_manifest(metadata_report={"entries": self.specs}, observations=observations)
        self.assertFalse(report["global_canonical"])
        self.assertEqual(report["summary"]["eligible_partition_count"], 2)
        self.assertEqual(report["summary"]["quarantined_partition_count"], 1)
        self.assertEqual(report["summary"]["decision"], "ELIGIBLE_PARTITIONS_AVAILABLE_WITH_KNOWN_GAP_QUARANTINED")
        eligibility = {row["file"]: row["canonical_eligible"] for row in report["partitions"]}
        self.assertFalse(eligibility[KNOWN_QUARANTINE_FILE])
        self.assertTrue(eligibility[self.left])
        self.assertTrue(eligibility[self.right])

    def test_unknown_gap_fails_adjacent_partitions_closed(self):
        observations = [
            _observation(self.left, 100, 101),
            _observation(KNOWN_QUARANTINE_FILE, 104, 676_713_998),
            _observation(self.right, 676_714_001, 676_714_002),
        ]
        report = build_manifest(metadata_report={"entries": self.specs}, observations=observations)
        self.assertEqual(report["summary"]["decision"], "PARTITION_ELIGIBILITY_FAILED_CLOSED")
        self.assertEqual(report["summary"]["unexpected_boundary_count"], 1)

    def test_streaming_scan_validates_schema_order_metadata_and_source(self):
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            self.skipTest("pyarrow not installed")
        name = KNOWN_QUARANTINE_FILE
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            table = pa.table(
                {
                    "local_time": ["2025-07-27T11:00:00", "2025-07-27T11:00:01"],
                    "block_time": ["2025-07-27T11:00:00", "2025-07-27T11:00:01"],
                    "block_number": pa.array([10, 11], type=pa.int64()),
                    "events": ["[]", "[]"],
                    "_src": ["11.lz4", "11.lz4"],
                }
            )
            pq.write_table(table, root / name)
            spec = _spec(name, 10, 11)
            observation = scan_hourly_files(root, [spec], batch_size=1)[0]
            self.assertTrue(observation["content_contract_pass"])
            self.assertEqual(observation["source_values"], ["11.lz4"])


if __name__ == "__main__":
    unittest.main()

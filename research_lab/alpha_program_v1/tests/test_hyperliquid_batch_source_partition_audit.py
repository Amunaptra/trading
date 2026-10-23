from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from research_lab.alpha_program_v1.hyperliquid_batch_source_partition_audit import (
    IDENTITY_VERSION,
    MIN_REQUIRED_RUN_HOURS,
    MirrorContractError,
    build_manifest,
    parse_source_hour,
    source_partition_identity,
)


def _observation(hour: int, file_name: str, digest: str = "same") -> dict:
    start = datetime(2025, 7, 1, tzinfo=timezone.utc) + timedelta(hours=hour)
    return {
        "identity_version": IDENTITY_VERSION,
        "source": f"node_fills_by_block/hourly/{start:%Y%m%d}/{start.hour}.lz4",
        "partition_start_utc": start.isoformat().replace("+00:00", "Z"),
        "file": file_name,
        "rows": 2,
        "first_block": hour * 2,
        "last_block": hour * 2 + 1,
        "first_block_time_ns": int(start.timestamp()) * 1_000_000_000,
        "last_block_time_ns": int(start.timestamp()) * 1_000_000_000 + 1,
        "raw_identity_sha256": digest,
        "content_contract_pass": True,
    }


class HyperliquidBatchSourcePartitionAuditTest(unittest.TestCase):
    def test_source_key_is_row_level_hour_and_strict(self):
        key, start = parse_source_hour("node_fills_by_block/hourly/20250728/2.lz4")
        self.assertEqual(key, "node_fills_by_block/hourly/20250728/2.lz4")
        self.assertEqual(start.hour, 2)
        with self.assertRaisesRegex(MirrorContractError, "source_partition_hour_invalid"):
            parse_source_hour("node_fills_by_block/hourly/20250728/24.lz4")

    def test_equivalent_replicas_select_lexicographic_owner(self):
        report = build_manifest(
            metadata_report={},
            observations=[_observation(0, "z.parquet"), _observation(0, "a.parquet")],
        )
        partition = report["partitions"][0]
        self.assertTrue(partition["eligible"])
        self.assertEqual(partition["logical_owner"], "a.parquet")

    def test_identity_mismatch_fails_partition_closed(self):
        report = build_manifest(
            metadata_report={},
            observations=[
                _observation(0, "a.parquet", "one"),
                _observation(0, "b.parquet", "two"),
            ],
        )
        self.assertFalse(report["partitions"][0]["eligible"])
        self.assertEqual(report["summary"]["conflicting_source_partition_count"], 1)
        self.assertEqual(report["summary"]["decision"], "SOURCE_PARTITION_MANIFEST_BLOCKED")

    def test_invalid_physical_occurrence_quarantines_only_its_source(self):
        invalid = _observation(1, "bad.parquet")
        invalid.pop("raw_identity_sha256")
        invalid.pop("first_block")
        invalid.pop("last_block")
        invalid["content_contract_pass"] = False
        invalid["error"] = "source_partition_duplicate_block"
        report = build_manifest(
            metadata_report={}, observations=[_observation(0, "good.parquet"), invalid]
        )
        self.assertTrue(report["partitions"][0]["eligible"])
        self.assertFalse(report["partitions"][1]["eligible"])
        self.assertEqual(report["partitions"][1]["status"], "SOURCE_PARTITION_CONTENT_INVALID")

    def test_744_consecutive_hours_pass_fill_prerequisite_only(self):
        report = build_manifest(
            metadata_report={},
            observations=[_observation(hour, f"f{hour}.parquet") for hour in range(MIN_REQUIRED_RUN_HOURS)],
        )
        self.assertTrue(report["summary"]["fill_prerequisite_31d_pass"])
        self.assertFalse(report["summary"]["oi_prerequisite_pass"])
        self.assertFalse(report["summary"]["event_study_ready"])

    def test_gap_splits_runs(self):
        report = build_manifest(
            metadata_report={},
            observations=[_observation(0, "a.parquet"), _observation(2, "b.parquet")],
        )
        self.assertEqual(len(report["verified_runs"]), 2)
        self.assertEqual(report["summary"]["longest_verified_run_hours"], 1)

    def test_conflict_outside_clean_31_day_run_does_not_poison_run(self):
        observations = [
            _observation(hour, f"f{hour}.parquet")
            for hour in range(MIN_REQUIRED_RUN_HOURS)
        ]
        observations.extend(
            [
                _observation(1_000, "conflict-a.parquet", "one"),
                _observation(1_000, "conflict-b.parquet", "two"),
            ]
        )
        report = build_manifest(metadata_report={}, observations=observations)
        self.assertEqual(report["summary"]["conflicting_source_partition_count"], 1)
        self.assertTrue(report["summary"]["fill_prerequisite_31d_pass"])

    def test_arrow_identity_is_order_independent_after_block_sort(self):
        try:
            import pyarrow as pa
        except ImportError:
            self.skipTest("pyarrow not installed")
        source = "node_fills_by_block/hourly/20250728/2.lz4"
        values = {
            "block_time": pa.array(
                [
                    datetime(2025, 7, 28, 2, 0, 1),
                    datetime(2025, 7, 28, 2, 0, 0),
                ],
                type=pa.timestamp("ns"),
            ),
            "block_number": pa.array([11, 10], type=pa.int64()),
            "events": ["[]", "[]"],
        }
        left = source_partition_identity(pa.table(values), source=source, file_name="a.parquet")
        right = source_partition_identity(
            pa.table(
                {
                    "block_time": pa.array(
                        [
                            datetime(2025, 7, 28, 2, 0, 0),
                            datetime(2025, 7, 28, 2, 0, 1),
                        ],
                        type=pa.timestamp("ns"),
                    ),
                    "block_number": pa.array([10, 11], type=pa.int64()),
                    "events": ["[]", "[]"],
                }
            ),
            source=source,
            file_name="b.parquet",
        )
        self.assertEqual(left["raw_identity_sha256"], right["raw_identity_sha256"])


if __name__ == "__main__":
    unittest.main()

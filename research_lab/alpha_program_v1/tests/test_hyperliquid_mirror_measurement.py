from __future__ import annotations

import json
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
from pathlib import Path

from research_lab.alpha_program_v1.hyperliquid_mirror_measurement import (
    AUTHORITY,
    MirrorContractError,
    _interval_summary,
    classify_file,
    classify_liquidation_fill,
    profile_archive,
    scan_explicit_files,
    timestamp_ns,
)


class HyperliquidMirrorMeasurementTest(unittest.TestCase):
    def test_file_families_are_explicit(self):
        self.assertEqual(classify_file("node_fills_by_block_hourly_20250727_8.parquet"), "hourly")
        self.assertEqual(classify_file("batch_upto_20251010_20.x.parquet"), "batch_upto")
        self.assertEqual(classify_file("fills_batch_1_123.parquet"), "fills_batch")
        self.assertEqual(classify_file("universal_data_123_1.parquet"), "universal")
        self.assertEqual(classify_file("checkpoint.json"), "unknown")

    def test_timestamp_normalization_is_nanosecond_exact_and_rejects_ambiguous_text(self):
        self.assertEqual(
            timestamp_ns("2025-07-27T08:49:59.370823486"),
            1_753_606_199_370_823_486,
        )
        self.assertEqual(
            timestamp_ns(datetime(2025, 7, 27, 8, 49, 59, 370823, tzinfo=timezone.utc)),
            1_753_606_199_370_823_000,
        )
        with self.assertRaises(MirrorContractError):
            timestamp_ns("07/27/2025 08:49:59")

    def test_real_arrow_timestamp_ns_preserves_sub_microsecond_precision(self):
        try:
            import pyarrow as pa
        except ImportError:
            self.skipTest("pyarrow is not installed")
        expected = 1_753_606_199_370_823_486
        value = pa.scalar(expected, type=pa.timestamp("ns")).as_py()
        self.assertEqual(timestamp_ns(value), expected)

    def test_close_direction_without_tag_is_not_liquidation(self):
        result = classify_liquidation_fill(
            block_number=1,
            envelope_block_time_ns=2,
            raw_event=["0xabc", {"dir": "Close Long", "coin": "BTC"}],
        )
        self.assertEqual(result["status"], "NOT_LIQUIDATION_INSUFFICIENT_EVIDENCE")

    def test_valid_liquidation_requires_exact_nested_contract(self):
        fill = {
            "coin": "BTC",
            "px": "100000.0",
            "sz": "0.1",
            "side": "A",
            "time": 1_753_606_199_370,
            "hash": "0x1",
            "oid": 2,
            "tid": 3,
            "liquidation": {
                "liquidatedUser": "0xdead",
                "markPx": "99999.0",
                "method": "market",
            },
        }
        result = classify_liquidation_fill(
            block_number=10,
            envelope_block_time_ns=20,
            raw_event=["0xdead", fill],
        )
        self.assertEqual(result["status"], "SCHEMA_VALID_LIQUIDATION_LIQUIDATED_LEG")
        self.assertEqual(result["event"]["authority"], AUTHORITY)
        self.assertFalse(result["event"]["canonical"])
        self.assertIsNone(result["event"]["liquidated_position_side"])

    def test_tagged_counterparty_leg_is_not_emitted_as_second_event(self):
        result = classify_liquidation_fill(
            block_number=10,
            envelope_block_time_ns=20,
            raw_event=[
                "0xcounterparty",
                {
                    "coin": "BTC",
                    "px": "1",
                    "sz": "1",
                    "side": "B",
                    "time": 1,
                    "tid": 2,
                    "liquidation": {
                        "liquidatedUser": "0xliquidated",
                        "markPx": "1",
                        "method": "market",
                    },
                },
            ],
        )
        self.assertEqual(result["status"], "SCHEMA_VALID_LIQUIDATION_COUNTERPARTY_LEG")

    def test_leg_matching_ignores_incidental_address_whitespace(self):
        result = classify_liquidation_fill(
            block_number=10,
            envelope_block_time_ns=20,
            raw_event=[
                " 0xLiquidated ",
                {
                    "coin": "BTC",
                    "px": "1",
                    "sz": "1",
                    "side": "A",
                    "time": 1,
                    "tid": 2,
                    "liquidation": {
                        "liquidatedUser": "0xliquidated",
                        "markPx": "1",
                        "method": "market",
                    },
                },
            ],
        )
        self.assertEqual(result["status"], "SCHEMA_VALID_LIQUIDATION_LIQUIDATED_LEG")

    def test_invalid_liquidation_is_rejected_not_coerced(self):
        result = classify_liquidation_fill(
            block_number=10,
            envelope_block_time_ns=20,
            raw_event=[
                "0xabc",
                {
                    "coin": "BTC",
                    "px": "1",
                    "sz": "1",
                    "side": "A",
                    "time": 1,
                    "tid": 2,
                    "liquidation": {
                        "liquidatedUser": "0xdead",
                        "markPx": "1",
                        "method": "unknown",
                    },
                },
            ],
        )
        self.assertEqual(result["status"], "SCHEMA_INVALID_LIQUIDATION_CANDIDATE")
        self.assertIn("liquidation_method_invalid", result["reasons"])

    def test_interval_summary_reports_exact_overlap_and_gap(self):
        summary = _interval_summary(
            [
                {"file": "a", "min_block_number": 1, "max_block_number": 3},
                {"file": "b", "min_block_number": 3, "max_block_number": 5},
                {"file": "c", "min_block_number": 8, "max_block_number": 9},
            ]
        )
        self.assertEqual(summary["overlapping_file_starts"], 1)
        self.assertEqual(summary["gap_count"], 1)
        self.assertEqual(summary["missing_block_count"], 2)

    def test_bounded_scan_reads_only_explicit_files(self):
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            self.skipTest("pyarrow is not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "node_fills_by_block_hourly_20250727_8.parquet"
            event = [
                "0xdead",
                {
                    "coin": "BTC",
                    "px": "1",
                    "sz": "1",
                    "side": "B",
                    "time": 1,
                    "tid": 2,
                    "liquidation": {
                        "liquidatedUser": "0xdead",
                        "markPx": "1",
                        "method": "backstop",
                    },
                },
            ]
            table = pa.table(
                {
                    "local_time": ["2025-07-27T08:50:00"],
                    "block_time": ["2025-07-27T08:49:59.9"],
                    "block_number": [1],
                    "events": [json.dumps([event])],
                    "_src": ["8.lz4"],
                }
            )
            pq.write_table(table, path)
            result = scan_explicit_files(root, [path], max_compressed_bytes=path.stat().st_size)
            self.assertEqual(
                result["status_counts"],
                {"SCHEMA_VALID_LIQUIDATION_LIQUIDATED_LEG": 1},
            )
            with self.assertRaises(MirrorContractError):
                scan_explicit_files(root, [path], max_files=0)
            with self.assertRaisesRegex(MirrorContractError, "duplicate_explicit_file"):
                scan_explicit_files(root, [path, path])

    def test_metadata_profile_keeps_authority_and_excludes_non_data_artifacts(self):
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            self.skipTest("pyarrow is not installed")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            parquet_root = root / "data" / "data"
            parquet_root.mkdir(parents=True)
            (root / "data" / "state").mkdir()
            (root / "data" / ".cache").mkdir()
            (root / "data" / ".gitattributes").write_text("x")
            (root / "data" / "state" / "checkpoint_0.json").write_text("{}")
            (root / "data" / ".cache" / "download.json").write_text("{}")
            (root / "import_contract.json").write_text(
                json.dumps(
                    {
                        "source_commit": "754fe22c46b1e061d3594c75815c9e672001964a",
                        "verification": "RSYNC_CHECKSUM_DRY_RUN_NO_DIFFERENCES",
                        "runtime_authority": "NONE",
                        "evidence_dir": "/evidence",
                    }
                )
            )
            table = pa.table(
                {
                    "local_time": ["2025-07-27T08:50:00"],
                    "block_time": ["2025-07-27T08:49:59.9"],
                    "block_number": [1],
                    "events": ["[]"],
                    "_src": ["8.lz4"],
                }
            )
            path = parquet_root / "node_fills_by_block_hourly_20250727_8.parquet"
            pq.write_table(table, path)
            result = profile_archive(root)
            self.assertEqual(result["authority"], AUTHORITY)
            self.assertFalse(result["canonical"])
            self.assertEqual(result["source_import_provenance"], "VERIFIED_MIRROR_IMPORT")
            self.assertEqual(
                [row["path"] for row in result["non_data_artifacts"]],
                [".cache/download.json", ".gitattributes", "state/checkpoint_0.json"],
            )
            self.assertEqual(
                result["non_data_artifacts"][0]["classification"],
                "DOWNLOAD_CACHE_EXCLUDED",
            )

    def test_scan_cli_rejects_paths_instead_of_basenames(self):
        from research_lab.alpha_program_v1.hyperliquid_mirror_measurement import main

        with patch(
            "sys.argv",
            [
                "tool",
                "--root",
                ".",
                "--report",
                "report.json",
                "--scan-file",
                "../outside.parquet",
            ],
        ):
            with self.assertRaises(MirrorContractError):
                main()

    def test_scan_cli_defaults_to_four_files(self):
        from research_lab.alpha_program_v1.hyperliquid_mirror_measurement import main

        names = [f"file_{index}.parquet" for index in range(5)]
        argv = ["tool", "--root", ".", "--report", "report.json"]
        for name in names:
            argv.extend(["--scan-file", name])
        with patch("sys.argv", argv), patch(
            "research_lab.alpha_program_v1.hyperliquid_mirror_measurement.scan_explicit_files"
        ) as scan:
            scan.side_effect = MirrorContractError("explicit_file_count_out_of_bounds:5")
            with self.assertRaisesRegex(MirrorContractError, "explicit_file_count_out_of_bounds:5"):
                main()
            self.assertEqual(scan.call_args.kwargs["max_files"], 4)


if __name__ == "__main__":
    unittest.main()

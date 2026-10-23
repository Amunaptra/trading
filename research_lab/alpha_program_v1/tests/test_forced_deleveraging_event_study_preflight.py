from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from research_lab.alpha_program_v1.forced_deleveraging_event_study_preflight import (
    build_preflight,
    eligible_hourly_runs,
)


def _partition(start: datetime, eligible: bool = True) -> dict:
    return {
        "partition_start_utc": start.isoformat().replace("+00:00", "Z"),
        "canonical_eligible": eligible,
    }


def _manifest(hours: int, *, quarantine_hour: int | None = None) -> dict:
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return {
        "schema_version": "HyperliquidPartitionEligibilityManifestV1",
        "payload_sha256": "partition-hash",
        "partitions": [
            _partition(start + timedelta(hours=index), index != quarantine_hour)
            for index in range(hours)
        ],
    }


class ForcedDeleveragingEventStudyPreflightTest(unittest.TestCase):
    def test_31_day_run_has_usable_candidate_interval(self):
        report = build_preflight(
            partition_manifest=_manifest(31 * 24 + 1),
            oi_manifest={
                "venue": "Hyperliquid",
                "max_cadence_minutes": 5,
                "complete": True,
                "point_in_time": True,
                "payload_sha256": "oi-hash",
            },
        )
        self.assertEqual(report["decision"], "READY_FOR_EVENT_CONSTRUCTION_BEFORE_OUTCOME_READ")
        self.assertEqual(report["blockers"], [])
        self.assertFalse(report["outcome_access_authorized"])

    def test_quarantine_splits_runs_and_prevents_crossing(self):
        runs = eligible_hourly_runs(_manifest(40 * 24, quarantine_hour=20 * 24))
        self.assertEqual(len(runs), 2)
        self.assertFalse(any(run["has_usable_candidate_interval"] for run in runs))

    def test_current_short_coverage_and_missing_oi_fail_closed(self):
        report = build_preflight(partition_manifest=_manifest(10 * 24))
        self.assertEqual(report["decision"], "BLOCKED_PRE_OUTCOME_DATA_READINESS")
        self.assertIn("NO_UNINTERRUPTED_VERIFIED_31_DAY_FILL_RUN", report["blockers"])
        self.assertIn("MISSING_HYPERLIQUID_POINT_IN_TIME_OI", report["blockers"])
        self.assertEqual(
            report["expanded_known_gap_candidate_exclusion"],
            {
                "start_inclusive": "2025-07-26T11:00:00Z",
                "end_exclusive": "2025-08-26T12:00:00Z",
            },
        )

    def test_binance_oi_is_rejected_for_venue_mismatch(self):
        report = build_preflight(
            partition_manifest=_manifest(32 * 24),
            oi_manifest={
                "venue": "Binance",
                "max_cadence_minutes": 5,
                "complete": True,
                "point_in_time": True,
            },
        )
        self.assertIn("HYPERLIQUID_OI_CONTRACT_FAILED", report["blockers"])

    def test_batch_source_manifest_is_accepted_without_global_canonical_claim(self):
        start = datetime(2025, 8, 23, 9, tzinfo=timezone.utc)
        manifest = {
            "schema_version": "HyperliquidBatchSourcePartitionManifestV1",
            "global_canonical": False,
            "payload_sha256": "batch-hash",
            "partitions": [
                {
                    "partition_start_utc": (start + timedelta(hours=index))
                    .isoformat()
                    .replace("+00:00", "Z"),
                    "eligible": True,
                }
                for index in range(1_146)
            ],
        }
        report = build_preflight(partition_manifest=manifest)
        self.assertEqual(report["fill_coverage"]["status"], "PASS")
        self.assertNotIn("NO_UNINTERRUPTED_VERIFIED_31_DAY_FILL_RUN", report["blockers"])
        self.assertIn("MISSING_HYPERLIQUID_POINT_IN_TIME_OI", report["blockers"])


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest

from research_lab.alpha_program_v1.liquidation_source_access_audit import (
    SourceSpec,
    evaluate_inventory,
    list_requester_pays_objects,
    run_audit,
    sanitize_aws_error,
    source_specs,
    summarize_objects,
)


class NoCredentialsError(Exception):
    pass


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def list_objects_v2(self, **request):
        self.requests.append(request)
        return self.responses.pop(0)


class LiquidationSourceAccessAuditTest(unittest.TestCase):
    def test_date_maps_to_bounded_official_and_reservoir_prefixes(self):
        official, reservoir = source_specs("2025-10-10")
        self.assertEqual(official.prefix, "node_fills_by_block/hourly/20251010/")
        self.assertEqual(
            reservoir.prefix,
            "by_dex/hyperliquid/fills/perp/liquidations/date=2025-10-10/",
        )

    def test_paginated_inventory_uses_requester_pays_and_continuation(self):
        client = FakeClient(
            [
                {
                    "Contents": [{"Key": "p/0", "Size": 1}],
                    "IsTruncated": True,
                    "NextContinuationToken": "next",
                },
                {"Contents": [{"Key": "p/1", "Size": 2}], "IsTruncated": False},
            ]
        )
        spec = SourceSpec("x", "bucket", "region", "p/")
        rows = list_requester_pays_objects(client, spec)
        self.assertEqual(sum(row["Size"] for row in rows), 3)
        self.assertEqual(client.requests[0]["RequestPayer"], "requester")
        self.assertEqual(client.requests[1]["ContinuationToken"], "next")

    def test_summary_reports_exact_bytes_and_zero_download(self):
        spec = SourceSpec("x", "bucket", "region", "p/")
        result = summarize_objects(
            spec,
            [{"Key": "p/1", "Size": 1024**3, "ETag": '"abc"'}],
            egress_usd_per_gib=0.09,
        )
        self.assertEqual(result["object_count"], 1)
        self.assertEqual(result["total_gib"], 1.0)
        self.assertEqual(result["estimated_egress_usd"], 0.09)
        self.assertEqual(result["downloaded_bytes"], 0)

    def test_missing_credentials_fail_closed_without_secret_text(self):
        result = run_audit(
            sample_date="2025-10-10",
            profile="liquidation-research",
            egress_usd_per_gib=0.09,
            client_factory=lambda _profile, _region: (_ for _ in ()).throw(
                NoCredentialsError("secret-value-must-not-appear")
            ),
        )
        self.assertEqual(
            result["decision"]["classification"],
            "MEASUREMENT_BUILD_REQUIRED_AWS_ACCESS_BLOCK",
        )
        self.assertFalse(result["decision"]["bounded_sample_authorized"])
        self.assertEqual(result["invariants"]["objects_downloaded"], 0)
        self.assertNotIn("secret-value-must-not-appear", str(result))

    def test_nonempty_inventories_only_unlock_bounded_review_not_download(self):
        def factory(_profile, region):
            size = 100 if region == "us-east-1" else 10
            return FakeClient([{"Contents": [{"Key": "k", "Size": size}], "IsTruncated": False}])

        result = run_audit(
            sample_date="2025-10-10",
            profile="liquidation-research",
            egress_usd_per_gib=0.09,
            client_factory=factory,
        )
        self.assertEqual(result["decision"]["classification"], "READY_FOR_BOUNDED_SAMPLE_REVIEW_ONLY")
        self.assertFalse(result["decision"]["bounded_sample_authorized"])
        self.assertFalse(result["invariants"]["full_download_authorized"])

    def test_error_classifier_does_not_expose_exception_message(self):
        sanitized = sanitize_aws_error(NoCredentialsError("top-secret"))
        self.assertEqual(sanitized["classification"], "AWS_AUTH_OR_PERMISSION_BLOCK")
        self.assertNotIn("top-secret", str(sanitized))

    def test_access_block_precedes_missing_source(self):
        decision = evaluate_inventory(
            [{"status": "SOURCE_OBJECT_MISSING"}, {"status": "ACCESS_BLOCK"}]
        )
        self.assertEqual(decision["classification"], "MEASUREMENT_BUILD_REQUIRED_AWS_ACCESS_BLOCK")


if __name__ == "__main__":
    unittest.main()

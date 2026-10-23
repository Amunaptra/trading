from __future__ import annotations

import unittest
from unittest.mock import patch

from research_lab.alpha_program_v1.audit_basis_data_readiness import (
    evaluate_readiness,
    parse_s3_listing,
    summarize_component,
)


LISTING = b'''<?xml version="1.0" encoding="UTF-8"?>
<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
  <IsTruncated>false</IsTruncated>
  <Contents><Key>data/example.zip</Key><Size>123</Size></Contents>
  <CommonPrefixes><Prefix>data/category/</Prefix></CommonPrefixes>
</ListBucketResult>'''


class BasisDataReadinessAuditTest(unittest.TestCase):
    def test_s3_listing_parser_preserves_keys_sizes_and_prefixes(self):
        result = parse_s3_listing(LISTING)
        self.assertEqual(result["contents"], [{"key": "data/example.zip", "bytes": 123}])
        self.assertEqual(result["prefixes"], ["data/category/"])
        self.assertFalse(result["is_truncated"])

    def test_missing_executable_inputs_fail_closed_without_outcome_run(self):
        complete = {"complete": True}
        components = {
            "perpetual_mark": complete,
            "index_price": complete,
            "premium_index": complete,
            "spot_price": complete,
            "funding_schedule": complete,
            "perpetual_book_ticker": {"complete": False},
        }
        result = evaluate_readiness(components, set(), {"data/futures/um/monthly/bookTicker/"})
        self.assertEqual(result["classification"], "BLOCKED_DATA_NOT_READY")
        self.assertFalse(result["development_authorized"])
        self.assertEqual(result["outcome_runs"], 0)
        self.assertIn("spot_executable_bid_ask", result["hard_blockers"])
        self.assertIn("perpetual_depth", result["hard_blockers"])

    @patch("research_lab.alpha_program_v1.audit_basis_data_readiness.s3_list")
    def test_component_summary_sorts_mapping_rows_by_key(self, mocked_list):
        mocked_list.return_value = {
            "contents": [
                {"key": "z.zip", "bytes": 2},
                {"key": "a.zip", "bytes": 1},
            ]
        }
        result = summarize_component("bookTicker", ["BTCUSDT"], ["2025-02"])
        self.assertEqual(result["latest_available_key_sample"], ["a.zip", "z.zip"])

    def test_all_frozen_inputs_authorize_development(self):
        complete = {"complete": True}
        components = {
            "perpetual_mark": complete,
            "index_price": complete,
            "premium_index": complete,
            "spot_price": complete,
            "funding_schedule": complete,
            "perpetual_book_ticker": complete,
        }
        result = evaluate_readiness(
            components,
            {"data/spot/monthly/bookTicker/", "data/spot/monthly/bookDepth/"},
            {"data/futures/um/monthly/bookDepth/"},
        )
        self.assertTrue(result["development_authorized"])
        self.assertEqual(result["classification"], "READY_FOR_DEVELOPMENT")


if __name__ == "__main__":
    unittest.main()

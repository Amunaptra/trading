from __future__ import annotations

import hashlib
import io
import unittest
import zipfile
from unittest.mock import patch
from urllib.error import URLError

from research_lab.alpha_program_v1.acquire_official_funding import (
    audit_funding_zip,
    month_range,
    parse_checksum,
    _request,
)


def funding_zip(rows: list[str]) -> bytes:
    payload = "calc_time,funding_interval_hours,last_funding_rate\n" + "\n".join(rows) + "\n"
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("BTCUSDT-fundingRate-2025-02.csv", payload)
    return target.getvalue()


class OfficialFundingAcquisitionTest(unittest.TestCase):
    def test_month_range_crosses_year_boundary(self):
        self.assertEqual(month_range("2025-11", "2026-02"), ["2025-11", "2025-12", "2026-01", "2026-02"])

    def test_official_checksum_record(self):
        digest = hashlib.sha256(b"payload").hexdigest()
        self.assertEqual(parse_checksum(f"{digest}  x.zip\n".encode(), "x.zip"), digest)

    def test_zip_audit_accepts_dynamic_interval(self):
        audit = audit_funding_zip(
            funding_zip(["1738368000000,8,0.0001", "1738396800000,4,-0.0002"]),
            "BTCUSDT",
            "2025-02",
        )
        self.assertEqual(audit.row_count, 2)
        self.assertEqual(audit.interval_hours, (4, 8))

    def test_zip_audit_rejects_duplicate_timestamp(self):
        with self.assertRaisesRegex(ValueError, "strictly ordered and unique"):
            audit_funding_zip(
                funding_zip(["1738368000000,8,0.0001", "1738368000000,8,0.0002"]),
                "BTCUSDT",
                "2025-02",
            )

    def test_request_retries_transient_dns_failure(self):
        class Response:
            status = 200
            headers = {"Content-Length": "2"}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b"ok"

        with patch(
            "research_lab.alpha_program_v1.acquire_official_funding.urllib.request.urlopen",
            side_effect=[URLError("temporary dns"), Response()],
        ), patch("research_lab.alpha_program_v1.acquire_official_funding.time.sleep"):
            status, payload, headers = _request("https://example.invalid", attempts=2)
        self.assertEqual((status, payload), (200, b"ok"))
        self.assertEqual(headers["x-attempts"], "2")


if __name__ == "__main__":
    unittest.main()

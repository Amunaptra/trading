from __future__ import annotations

import io
import unittest
import zipfile
from datetime import datetime, timedelta, timezone

from research_lab.alpha_program_v1.acquire_official_klines import EXPECTED_HEADER
from research_lab.alpha_program_v1.audit_official_15m_klines import audit_15m_zip


def month_zip(*, gap: bool = False, bad_flow: bool = False) -> bytes:
    start = datetime(2025, 2, 1, tzinfo=timezone.utc)
    rows = [",".join(EXPECTED_HEADER)]
    for index in range(28 * 24 * 4):
        if gap and index == 100:
            continue
        open_time = int((start + timedelta(minutes=15 * index)).timestamp() * 1000)
        taker_quote = 1200 if bad_flow and index == 50 else 500
        rows.append(f"{open_time},100,102,99,101,10,{open_time + 899999},1000,4,5,{taker_quote},0")
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("BTCUSDT-15m-2025-02.csv", "\n".join(rows) + "\n")
    return target.getvalue()


class Official15mAuditTest(unittest.TestCase):
    def test_complete_month_and_flow_schema_pass(self):
        result = audit_15m_zip(month_zip(), "BTCUSDT", "2025-02")
        self.assertEqual(result["row_count"], 28 * 24 * 4)
        self.assertIn("taker_buy_quote_volume", result["flow_proxy_fields"])

    def test_gap_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "incomplete 15m"):
            audit_15m_zip(month_zip(gap=True), "BTCUSDT", "2025-02")

    def test_taker_buy_quote_cannot_exceed_total_quote(self):
        with self.assertRaisesRegex(ValueError, "flow proxy"):
            audit_15m_zip(month_zip(bad_flow=True), "BTCUSDT", "2025-02")


if __name__ == "__main__":
    unittest.main()

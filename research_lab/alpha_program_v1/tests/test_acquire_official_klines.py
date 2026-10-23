from __future__ import annotations

import io
import unittest
import zipfile
from datetime import datetime, timedelta, timezone

from research_lab.alpha_program_v1.acquire_official_klines import EXPECTED_HEADER, audit_kline_zip


def month_zip(*, gap: bool = False) -> bytes:
    start = datetime(2026, 2, 1, tzinfo=timezone.utc)
    rows = [",".join(EXPECTED_HEADER)]
    for index in range(28 * 24):
        if gap and index == 100:
            continue
        open_time = int((start + timedelta(hours=index)).timestamp() * 1000)
        rows.append(f"{open_time},100,102,99,101,10,{open_time + 3599999},1010,4,5,505,0")
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("BTCUSDT-1h-2026-02.csv", "\n".join(rows) + "\n")
    return target.getvalue()


class OfficialKlineAcquisitionTest(unittest.TestCase):
    def test_complete_calendar_month_passes(self):
        result = audit_kline_zip(month_zip(), "BTCUSDT", "1h", "2026-02")
        self.assertEqual(result["row_count"], 672)

    def test_missing_hour_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "incomplete calendar month"):
            audit_kline_zip(month_zip(gap=True), "BTCUSDT", "1h", "2026-02")


if __name__ == "__main__":
    unittest.main()

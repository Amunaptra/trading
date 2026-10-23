from __future__ import annotations

import unittest

from research_lab.cpc_successor_v1.run_historical_timing_probe import _atr14, _parse_decision


class HistoricalTimingProbeTests(unittest.TestCase):
    def test_exact_hour_becomes_previous_millisecond(self) -> None:
        self.assertEqual(_parse_decision("2026-01-15T01:00:00Z"), 1768438799999)

    def test_non_hour_boundary_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "exact UTC hour"):
            _parse_decision("2026-01-15T01:05:00Z")

    def test_atr_uses_only_last_fourteen_closed_hours(self) -> None:
        rows = []
        for index in range(15):
            rows.append({"high": 101.0 + index, "low": 99.0 + index, "close": 100.0 + index})
        self.assertAlmostEqual(_atr14(rows), 2.0)


if __name__ == "__main__":
    unittest.main()

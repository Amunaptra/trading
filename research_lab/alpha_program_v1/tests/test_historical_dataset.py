from __future__ import annotations

import unittest

import numpy as np

from research_lab.alpha_program_v1.historical_dataset import derive_closed_4h
from research_lab.alpha_program_v1.tests.test_feature_engine import bars


class HistoricalDatasetTest(unittest.TestCase):
    def test_derive_4h_uses_exact_four_closed_hours(self):
        one = bars(8, 3_600_000)
        one["quote_volume"] = np.arange(8, dtype=float) + 1
        one["symbol"] = "BTCUSDT"
        four = derive_closed_4h(one)
        self.assertEqual(len(four), 2)
        self.assertEqual(int(four.iloc[0]["open_time"]), 0)
        self.assertEqual(int(four.iloc[0]["close_time"]), 14_400_000 - 1)
        self.assertAlmostEqual(float(four.iloc[0]["quote_volume"]), 10.0)
        self.assertEqual(float(four.iloc[0]["open"]), float(one.iloc[0]["open"]))
        self.assertEqual(float(four.iloc[0]["close"]), float(one.iloc[3]["close"]))

    def test_incomplete_4h_group_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "incomplete groups"):
            derive_closed_4h(bars(7, 3_600_000))


if __name__ == "__main__":
    unittest.main()

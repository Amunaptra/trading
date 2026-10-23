from __future__ import annotations

import unittest

from research_lab.alpha_program_v1.development_replay import Trial, _episode_pnl, trials


class DevelopmentReplayTest(unittest.TestCase):
    def test_trial_matrix_is_exactly_twelve_and_primary_exists(self):
        matrix = trials()
        self.assertEqual(len(matrix), 12)
        self.assertEqual(len({item.trial_id for item in matrix}), 12)
        self.assertIn(Trial("H1_T0.40_ATR2.5", (24, 72, 168), 0.40, 2.5), matrix)

    def test_round_trip_cost_is_about_26_bps_when_price_is_flat(self):
        pnl = _episode_pnl("LONG", 100.0, 100.0, 0.0, stress=False)
        self.assertAlmostEqual(pnl, -26.0, delta=0.02)

    def test_stress_is_strictly_more_adverse(self):
        base = _episode_pnl("SHORT", 100.0, 100.0, 0.0, stress=False)
        stress = _episode_pnl("SHORT", 100.0, 100.0, 0.0, stress=True)
        self.assertLess(stress, base)


if __name__ == "__main__":
    unittest.main()

import unittest

from research_lab.alpha_program_v1.range_reversion_v0 import PRIMARY_TRIAL_ID, trials
from research_lab.alpha_program_v1.range_reversion_replay import classify_development_status


class RangeReversionV0Test(unittest.TestCase):
    def test_exact_eight_trial_ledger(self):
        matrix = trials()
        self.assertEqual(8, len(matrix))
        self.assertEqual(8, len({trial.trial_id for trial in matrix}))
        self.assertIn(PRIMARY_TRIAL_ID, {trial.trial_id for trial in matrix})

    def test_positive_but_tiny_sample_fails_capacity_gate(self):
        reports = [{"metrics": {
            "episode_count": 16,
            "net_base_expectancy_bps": 27.0,
            "net_stress_expectancy_bps": 14.0,
        }}]
        self.assertEqual(
            "RETIRED_DEVELOPMENT_CAPACITY_GATE_FAIL",
            classify_development_status(reports),
        )


if __name__ == "__main__":
    unittest.main()

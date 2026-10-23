import unittest
from tools.observe_successor_close_rollover import close_evidence


class CloseEvidenceTests(unittest.TestCase):
    def source(self, close=299999, missing=None, latency=4000):
        return dict(close_processing=dict(current_close_time=close),
                    missing_current_closed_symbols=missing or [],
                    inactive_symbols={'OLD': 'removed'},
                    latest_results={'A': dict(close_time=close, close_to_evaluation_ms=latency)},
                    generated_at_ms=304000, connected=True, subscription_acknowledged=True)

    def test_before_deadline_missing_not_hidden(self):
        row = close_evidence({'symbols': ['A', 'B', 'OLD']}, self.source(missing=['B', 'OLD']), 305000)
        self.assertEqual(row['missing_symbols'], ['B'])
        self.assertFalse(row['all_closes_observed'])
        self.assertFalse(row['deadline_elapsed'])

    def test_late_remains_visible_after_arrival(self):
        row = close_evidence({'symbols': ['A']}, self.source(latency=15001), 320000)
        self.assertTrue(row['all_closes_observed'])
        self.assertEqual(row['late_evaluations'], {'A': 15001})

    def test_old_cohort_cannot_claim_complete(self):
        row = close_evidence({'symbols': ['A']}, self.source(), 600001)
        self.assertFalse(row['source_cohort_matches'])
        self.assertIsNone(row['missing_symbols'])
        self.assertFalse(row['all_closes_observed'])


if __name__ == '__main__':
    unittest.main()

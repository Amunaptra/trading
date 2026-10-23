import unittest
from tools.extract_successor_holdout_evidence import choose_pattern


class PatternTests(unittest.TestCase):
    def test_future_recapture_and_other_source_excluded(self):
        signal=dict(source_evidence_id='a',close_time=100,prepared_at_ms=120)
        events=[dict(source_evidence_id='a',signal_close_time=100,as_of_ms=130),
            dict(source_evidence_id='b',signal_close_time=100,as_of_ms=105),
            dict(source_evidence_id='a',signal_close_time=100,as_of_ms=110)]
        self.assertEqual(110,choose_pattern(events,signal)['as_of_ms'])

    def test_missing_exact_source_not_fallback(self):
        self.assertIsNone(choose_pattern([],dict(source_evidence_id='a',close_time=100,prepared_at_ms=120)))

if __name__=='__main__':unittest.main()

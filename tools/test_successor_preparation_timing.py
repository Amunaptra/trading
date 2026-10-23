import unittest
from tools.analyze_successor_capacity_timing import preparation_timing


class PreparationTimingTests(unittest.TestCase):
    def test_offsets_and_repeated_stages_preserved_no_quote_payload(self):
        attempt={'preparation_trace':{'started_at_ms':5027,'quote':{'secret':'private'},
            'stages':[{'stage':'demo_quote','duration_ms':0},
                      {'stage':'demo_quote','duration_ms':688,'private':'secret'}]}}
        result=preparation_timing(attempt,0)
        self.assertEqual(result['preparation_started_after_close_ms'],5027)
        self.assertEqual([s['duration_ms'] for s in result['preparation_stages']],[0,688])
        self.assertNotIn('private',str(result))

    def test_missing_trace_not_relabelled_zero_latency(self):
        result=preparation_timing({},123)
        self.assertIsNone(result['preparation_started_after_close_ms'])
        self.assertEqual(result['preparation_stages'],[])


if __name__ == '__main__':unittest.main()

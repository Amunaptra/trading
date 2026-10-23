import copy
import json
from pathlib import Path
import unittest
from tools.analyze_successor_post_clock_sources_20261017 import analyze

PACK = Path(__file__).resolve().parents[1]/'data_lake/research/successor_post_clock_epoch_20261017_v1'


class SourcePredicateTest(unittest.TestCase):
    def setUp(self):
        self.epoch = json.loads((PACK/'capture_v1.json').read_text())
        self.sources = json.loads((PACK/'original_sources_v1.json').read_text())

    def test_complete_population_reproduces_without_claiming_edge(self):
        result = analyze(self.epoch, self.sources)
        self.assertEqual(result['count'], 8)
        self.assertEqual(result['outcomes'], {'stop':4,'profit_lock':2,'tp1':2})
        self.assertTrue(result['all_original_predicates_reproduced'])
        self.assertFalse(result['economic_cure_established'])
        self.assertEqual(sum(r['route']=='CLOSED_5M_RETEST_RECLAIM' for r in result['rows']),1)
        excluded = [r for r in result['rows'] if not r['evaluation_eligible']]
        self.assertEqual(excluded[0]['symbol'],'DUSKUSDT')
        self.assertEqual(str(excluded[0]['net']),'2.38447279')

    def test_duplicate_owner_refused(self):
        self.sources['owners'][1] = copy.deepcopy(self.sources['owners'][0])
        with self.assertRaisesRegex(ValueError,'duplicate_source_owner'):
            analyze(self.epoch,self.sources)

    def test_source_record_tamper_refused(self):
        self.sources['owners'][0]['source']['event']['recorded_at_ms'] += 1
        with self.assertRaisesRegex(ValueError,'source_record_checksum'):
            analyze(self.epoch,self.sources)

    def test_canonical_label_drift_refused(self):
        self.sources['owners'][0]['canonical']['outcome'] = 'tp1'
        with self.assertRaisesRegex(ValueError,'canonical_owner_drift'):
            analyze(self.epoch,self.sources)

    def test_source_plan_stop_drift_refused(self):
        self.epoch['owners'][0]['owner']['signal_plan']['stop_price'] = '0.07'
        with self.assertRaisesRegex(ValueError,'source_financial_geometry:stop_price'):
            analyze(self.epoch,self.sources)


if __name__ == '__main__': unittest.main()

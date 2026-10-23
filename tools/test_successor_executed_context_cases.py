from copy import deepcopy
import gzip
import json
import os
from pathlib import Path
import unittest
from tools.probe_successor_original_context_readiness import executed_cases


class ExecutedContextTests(unittest.TestCase):
    def fixture(self):
        base=Path(os.environ.get('SUCCESSOR_FOLLOWUP_FIXTURES',str(Path(__file__).resolve().parents[1]/'research_lab/reports')))
        return json.loads(gzip.decompress((base/'successor_cost_followup_sources_20261016_v2.json.gz').read_bytes()))

    def test_all_sixty_three_outcomes_preserved_and_original_clocks(self):
        source=self.fixture();original=deepcopy(source);cases=executed_cases(source)
        self.assertEqual(source,original);self.assertEqual(len(cases),63)
        self.assertEqual(sum(r['outcome']=='stop' for r in cases),28)
        self.assertEqual(sum(r['outcome']=='tp1' for r in cases),12)
        for r in cases:
            self.assertEqual(r['expected_native']['decision_time'],r['decision_time'])
            self.assertLessEqual(r['evaluated_at_ms'],r['recorded_at_ms'])

    def test_missing_winner_and_duplicate_rejected(self):
        source=self.fixture();source['rows'].pop()
        with self.assertRaises(ValueError):executed_cases(source)
        source=self.fixture();source['rows'][1]=deepcopy(source['rows'][0])
        with self.assertRaises(ValueError):executed_cases(source)

    def test_event_and_archive_tamper_rejected(self):
        for mode in ('event','archive'):
            source=self.fixture()
            if mode=='event':source['rows'][0]['original_pattern_event']['symbol']='OTHERUSDT'
            else:source['rows'][0]['original_pattern_event']['aggressor_flow_evidence']['raw_sha256']='0'*64
            with self.assertRaises(ValueError):executed_cases(source)


if __name__=='__main__':unittest.main()

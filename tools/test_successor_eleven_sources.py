from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.analyze_successor_eleven_sources import analyze,measure,canonical

class ElevenSourceTests(TestCase):
    def fixture(self):
        path=Path(os.environ.get('SUCCESSOR_ELEVEN_SOURCE_FIXTURE',str(Path(__file__).resolve().parents[1]/
            'research_lab/reports/successor_eleven_sources_20261013_v1.json')))
        raw=path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),'6be0aba413e3b8a3ba02476c97d690e74e09246705ffd2aee0c10b9e87b343fb')
        return json.loads(raw)

    def test_all_losses_and_winner_controls_preserved_without_threshold(self):
        source=self.fixture();before=deepcopy(source);result=analyze(source)
        self.assertEqual(source,before)
        self.assertEqual([g['count'] for g in result['groups']],[6,4,1])
        self.assertEqual([g['net'] for g in result['groups']],['-7.94237604','3.38434546','1.02671630'])
        self.assertFalse(result['threshold_search']);self.assertFalse(result['causality_of_losses_proved'])
        self.assertTrue(all(r['unknown_history_before_retained_prefix'] for r in result['rows']))

    def test_missing_and_duplicate_sources_rejected(self):
        source=self.fixture();source['matched']=10
        with self.assertRaises(ValueError):analyze(source)
        source=self.fixture();source['rows'][1]=deepcopy(source['rows'][0])
        with self.assertRaisesRegex(ValueError,'duplicate_candidate'):analyze(source)

    def test_event_corruption_rejected_before_features(self):
        row=self.fixture()['rows'][0];row['original_pattern_event']['symbol']='OTHERUSDT'
        with self.assertRaisesRegex(ValueError,'event_checksum'):measure(row)

    def test_native_record_mismatch_not_silently_repaired(self):
        row=self.fixture()['rows'][0];row['original_native_result']['stop_price']=0
        with self.assertRaisesRegex(ValueError,'native_event_mismatch'):measure(row)

    def test_source_after_fill_rejected_even_with_valid_event_checksum(self):
        row=self.fixture()['rows'][0];row['original_pattern_event']['recorded_at_ms']=10**15
        row['record_sha256']=hashlib.sha256(canonical(row['original_pattern_event'])).hexdigest()
        with self.assertRaisesRegex(ValueError,'future_source'):measure(row)

    def test_current_results_do_not_support_blanket_old_leg_veto(self):
        rows=analyze(self.fixture())['rows']
        rvn=next(r for r in rows if r['symbol']=='RVNUSDT')
        stx=next(r for r in rows if r['symbol']=='STXUSDT')
        self.assertEqual((rvn['outcome'],rvn['origin']['bars_since_first_cross']),('stop',7))
        self.assertEqual((stx['outcome'],stx['origin']['bars_since_first_cross']),('profit_lock',6))
        self.assertEqual(sum(r['outcome']=='stop' and r['origin'].get('bars_since_first_cross')==0 for r in rows),2)

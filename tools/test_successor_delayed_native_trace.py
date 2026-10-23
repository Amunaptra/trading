from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.analyze_successor_delayed_native_trace import analyze,canonical

class DelayedTraceTests(TestCase):
    def fixture(self):
        path=Path(os.environ.get('SUCCESSOR_NATIVE_TRACE_FIXTURE',str(Path(__file__).resolve().parents[1]/
            'research_lab/reports/successor_delayed_native_trace_20261013_v1.json')))
        raw=path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),'8cd177ccc4c9107b73a432a53fd8b3004d0d5655389fe1b8cec991e9b385e6bc')
        return json.loads(raw)

    def test_actual_discarded_bounds_and_winning_control_without_input_mutation(self):
        source=self.fixture();before=deepcopy(source);result=analyze(source)
        self.assertEqual(source,before);self.assertEqual(result['trace_decisions'],34)
        rvn=next(r for r in result['rows'] if r['symbol']=='RVNUSDT')
        movr=next(r for r in result['rows'] if r['symbol']=='MOVRUSDT' and r['context_transitions'])
        stx=next(r for r in result['rows'] if r['symbol']=='STXUSDT')
        self.assertEqual(rvn['corrected_reference_evidence']['known_reference_distance_r'],'0.0625')
        self.assertAlmostEqual(float(movr['corrected_reference_evidence']['known_reference_distance_r']),.0042/.019)
        self.assertFalse(stx['context_transitions'][0]['old_boundary_ahead_of_actual_entry'])
        self.assertFalse(result['economic_cure'])
        self.assertTrue(all(not r['earlier_admission_or_profitability_proved'] for r in result['rows']))

    def test_missing_duplicate_and_wrong_population_not_silently_filled(self):
        source=self.fixture();source['rows'].pop()
        with self.assertRaises(ValueError):analyze(source)
        source=self.fixture();source['rows'].append(deepcopy(source['rows'][0]))
        with self.assertRaisesRegex(ValueError,'duplicate_trace'):analyze(source)
        source=self.fixture();source['missing']=[{}]
        with self.assertRaisesRegex(ValueError,'complete_trace'):analyze(source)

    def test_event_corruption_rejected(self):
        source=self.fixture();source['rows'][0]['event']['symbol']='OTHERUSDT'
        with self.assertRaisesRegex(ValueError,'event_hash'):analyze(source)

    def test_valid_event_hash_cannot_hide_wrong_base_price(self):
        source=self.fixture();item=source['rows'][0]
        item['event']['results']['long']['frozen_breakout_level']=999
        item['record_sha256']=hashlib.sha256(canonical(item['event'])).hexdigest()
        with self.assertRaisesRegex(ValueError,'level_identity'):analyze(source)

    def test_archive_checksum_rejected_even_when_event_hash_updated(self):
        source=self.fixture();item=source['rows'][0]
        item['event']['aggressor_flow_evidence']['raw_sha256']='0'*64
        item['record_sha256']=hashlib.sha256(canonical(item['event'])).hexdigest()
        with self.assertRaisesRegex(ValueError,'archive_hash'):analyze(source)

    def test_measurement_contract_never_asserts_complete_room_or_new_veto(self):
        result=analyze(self.fixture())
        for row in result['rows']:
            evidence=row['corrected_reference_evidence']
            self.assertFalse(evidence['coverage_complete'])
            self.assertFalse(evidence['admission_rule_changed'])
            self.assertFalse(evidence['eligible_for_execution'])

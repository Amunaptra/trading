from copy import deepcopy
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.analyze_successor_joint_sources import analyze
from tools.capture_successor_joint_sources import targets,positive_locator_ranges


class JointSourceTests(TestCase):
    def test_positive_locator_ranges_are_bounded_merged_and_not_monotonicity_proof(self):
        h=dict(committed_bytes=1000,first_recorded_ms=100,last_recorded_ms=200)
        self.assertEqual(positive_locator_ranges(h,[100,150,151,200],100),[(0,100),(400,610),(900,1000)])
        h['last_recorded_ms']=50
        self.assertEqual(positive_locator_ranges(h,[1,999],100),[(400,600)])
    def fixture(self):
        default=Path(__file__).resolve().parents[1]/'research_lab/reports/successor_eleven_sources_20261013_v1.json'
        return json.loads(Path(os.environ.get('SUCCESSOR_ELEVEN_SOURCE_FIXTURE',str(default))).read_bytes())

    def test_existing_measurements_preserve_all_outcomes_and_cash(self):
        source=self.fixture();old=deepcopy(source);out=analyze(source,11)
        self.assertEqual(source,old);self.assertEqual(out['groups']['ALL']['count'],11)
        self.assertEqual(out['groups']['ALL']['outcomes'],{'stop':6,'profit_lock':4,'tp1':1})
        self.assertEqual(out['groups']['ALL']['net'],'-3.53131428')
        self.assertFalse(out['causality_of_losses_proved']);self.assertFalse(out['threshold_search'])

    def test_incomplete_or_duplicate_population_rejected(self):
        source=self.fixture();source['matched']=10
        with self.assertRaises(ValueError):analyze(source,11)
        source=self.fixture();source['rows'][1]=deepcopy(source['rows'][0])
        with self.assertRaisesRegex(ValueError,'duplicate'):analyze(source,11)

    def test_checksum_corruption_not_repaired(self):
        source=self.fixture();source['rows'][0]['original_pattern_event']['symbol']='FAKE'
        with self.assertRaisesRegex(ValueError,'checksum'):analyze(source,11)

    def test_locator_targets_preserve_winners_and_reject_duplicates(self):
        rows=self.fixture()['rows'];snapshot=dict(new_rows=[r['cash'] for r in rows],
            new_owners={r['candidate']:dict(intent=dict(successor_signal_plan=r['signal'])) for r in rows})
        review=dict(actual_new_count=len(rows),rows=[dict(candidate=r['candidate'],symbol=r['cash']['symbol'],
            side=r['cash']['side'],outcome=r['cash']['outcome'],net=r['cash']['net_pnl_usdt']) for r in rows])
        self.assertEqual(len(targets([review],snapshot)),11)
        with self.assertRaisesRegex(ValueError,'duplicate'):targets([review,review],snapshot)

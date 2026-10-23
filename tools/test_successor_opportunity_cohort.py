from copy import deepcopy
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.analyze_successor_opportunity_cohort import analyze


class OpportunityTests(TestCase):
    def fixture(self):
        default=Path(__file__).resolve().parents[1]/'research_lab/reports/successor_opportunity_cohort_20261014_v1.json'
        return json.loads(Path(os.environ.get('SUCCESSOR_OPPORTUNITY_FIXTURE',str(default))).read_bytes())

    def test_complete_entries_and_separate_actual_economics(self):
        source=self.fixture();before=deepcopy(source);out=analyze(source)
        self.assertEqual(before,source);self.assertEqual(out['groups']['ALL']['count'],111)
        self.assertEqual(out['groups']['ALL']['actual_closed_count'],44)
        self.assertEqual(out['groups']['ALL']['actual_closed_net'],'-12.88298012')
        self.assertEqual(out['groups']['ALL']['source_path_statuses'],dict(PUBLIC_STOP_LEVEL_FIRST=70,
            PUBLIC_TARGET_LEVEL_FIRST=33,CENSORED_AT_RETAINED_PREFIX_END=8))
        self.assertFalse(out['source_price_diagnostic_is_actual_execution'])
        self.assertFalse(out['full_outcome_independent_birth_cohort'])

    def test_duplicate_candidate_and_wrong_denominator_rejected(self):
        source=self.fixture();source['rows'].append(deepcopy(source['rows'][0]))
        with self.assertRaisesRegex(ValueError,'duplicate'):analyze(source)
        source=self.fixture();source['expected_pattern_pairs']+=1
        with self.assertRaisesRegex(ValueError,'denominator'):analyze(source)

    def test_censored_and_missing_source_not_dropped(self):
        source=self.fixture();source['rows'][0]['source_receipt_present']=False
        out=analyze(source);self.assertEqual(out['groups']['ALL']['count'],111)
        self.assertEqual(out['rows'][0]['source_price_diagnostic']['status'],'SOURCE_RECEIPT_NOT_IN_PINNED_PREFIX')

    def test_public_gap_not_last_writer_or_interpolated(self):
        source=self.fixture();row=source['rows'][0];row['public_bars']=[b for b in row['public_bars'] if b['close_time']!=row['close_time']+300000]
        out=analyze(source)
        self.assertEqual(out['rows'][0]['source_price_diagnostic']['status'],'PUBLIC_PREFIX_GAP_UNKNOWN_FIRST_CONTACT')

    def test_unowned_or_dirty_cash_rejected(self):
        source=self.fixture();source['owners']=[]
        with self.assertRaisesRegex(ValueError,'unowned'):analyze(source)
        source=self.fixture();source['canonical_cash'][0]['evaluation_eligible']=False
        with self.assertRaisesRegex(ValueError,'clean_closed'):analyze(source)

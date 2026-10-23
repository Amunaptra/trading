from copy import deepcopy
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.analyze_successor_post_reload_cohort import analyze


class PostReloadCohortTests(TestCase):
    def fixture(self):
        root=Path(os.environ.get('SUCCESSOR_POST_RELOAD_FIXTURES',str(Path(__file__).resolve().parents[1]/'research_lab/reports')))
        return tuple(json.loads((root/n).read_bytes()) for n in (
            'successor_post_reload_opportunity_cohort_20261015_v1.json',
            'successor_post_reload_entry_prefixes_20261015_v1.json'))

    def test_entire_population_keeps_unexecuted_cash_unknown(self):
        source,prefix=self.fixture();before=deepcopy((source,prefix));out=analyze(source,prefix)
        self.assertEqual(before,(source,prefix));self.assertEqual(out['groups']['ALL']['count'],17)
        self.assertEqual(out['groups']['ALL']['actual_closed_count'],6)
        self.assertEqual(out['groups']['ALL']['actual_closed_net'],'-4.85131305')
        self.assertEqual(sum(r['actual_cash'] is None for r in out['rows']),11)
        self.assertFalse(out['unexecuted_cash_invented']);self.assertFalse(out['threshold_search'])

    def test_missing_or_duplicate_prefix_rejected(self):
        source,prefix=self.fixture();prefix['rows'].pop()
        with self.assertRaisesRegex(ValueError,'whole_native'):analyze(source,prefix)
        source,prefix=self.fixture();prefix['rows'].append(deepcopy(prefix['rows'][0]))
        with self.assertRaisesRegex(ValueError,'whole_native'):analyze(source,prefix)

    def test_future_receipt_not_backdated(self):
        source,prefix=self.fixture();prefix['rows'][0]['receipts'][0]['received_at_ms']=10**15
        with self.assertRaisesRegex(ValueError,'causal_prefix'):analyze(source,prefix)

    def test_foreign_symbol_and_partial_denominator_rejected(self):
        source,prefix=self.fixture();prefix['rows'][0]['symbol']='OTHER'
        with self.assertRaisesRegex(ValueError,'identity'):analyze(source,prefix)
        source,prefix=self.fixture();source['expected_pattern_pairs']-=1
        with self.assertRaisesRegex(ValueError,'denominator'):analyze(source,prefix)

    def test_full_first_hour_keeps_censored_and_unclosed_separate(self):
        root=Path(os.environ.get('SUCCESSOR_POST_RELOAD_FIXTURES',str(Path(__file__).resolve().parents[1]/'research_lab/reports')))
        source=json.loads((root/'successor_first_reload_hour_cohort_20261015_v1.json').read_bytes())
        prefixes=json.loads((root/'successor_first_reload_hour_prefixes_20261015_v1.json').read_bytes())
        out=analyze(source,prefixes)
        self.assertEqual(out['groups']['ALL']['count'],33)
        self.assertEqual(out['groups']['ALL']['actual_closed_count'],7)
        self.assertEqual(out['groups']['ALL']['actual_closed_net'],'-3.51654585')
        self.assertEqual(out['groups']['ALL']['public_paths'],dict(PUBLIC_STOP_LEVEL_FIRST=24,CENSORED_AT_RETAINED_PREFIX_END=9))
        self.assertEqual(sum(r['selection_stage']=='RESERVED_NO_CANONICAL_CLOSURE' for r in out['rows']),1)
        self.assertFalse(out['full_outcome_independent_birth_cohort'])

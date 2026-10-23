from copy import deepcopy
from decimal import Decimal as D
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.analyze_successor_stop_anchor_pair import analyze


class StopAnchorTests(TestCase):
    def fixture(self):
        root=Path(os.environ.get('SUCCESSOR_STOP_ANCHOR_FIXTURES',str(Path(__file__).resolve().parents[1]/'research_lab/reports')))
        return [json.loads((root/n).read_bytes()) for n in ('successor_opportunity_cohort_20261014_v1.json','successor_entry_stop_prefixes_20261014_v1.json')]

    def test_all_sources_and_original_geometry_preserved(self):
        source,prefix=self.fixture();before=deepcopy((source,prefix));out=analyze(source,prefix)
        self.assertEqual(before,(source,prefix));self.assertEqual(out['source_count'],111)
        self.assertEqual(out['groups']['ALL']['measurable_owner_stops'],95)
        self.assertEqual(out['groups']['NO_ACTIVE_OWNER_IN_RETAINED_PREFIX']['count'],16)
        self.assertEqual(out['groups']['ALL']['native_paths'],dict(PUBLIC_STOP_LEVEL_FIRST=70,
            PUBLIC_TARGET_LEVEL_FIRST=33,CENSORED_AT_RETAINED_PREFIX_END=8))
        root=Path(os.environ.get('SUCCESSOR_STOP_ANCHOR_FIXTURES',str(Path(__file__).resolve().parents[1]/'research_lab/reports')))
        previous=json.loads((root/'successor_opportunity_analysis_20261014_local_v2.json').read_bytes())
        expected={r['candidate']:r['source_price_diagnostic'] for r in previous['rows']}
        for r in out['rows']:
            old=expected[r['candidate']]
            self.assertEqual((r['native_path']['status'],r['native_path'].get('first_hit_bar_close')),
                             (old['status'],old.get('first_hit_bar_close')))
        self.assertTrue(out['original_entries_unchanged']);self.assertFalse(out['capital_allocation_changed'])
        self.assertFalse(out['economic_cure'])

    def test_fixed_target_has_variable_r_not_fake_2r(self):
        out=analyze(*self.fixture())
        for r in out['rows']:
            if 'fixed_original_target_path' not in r:continue
            sign=D(1 if r['side']=='long' else -1);entry=D(r['entry_reference']);stop=D(r['owner_stop_evidence']['price'])
            expected=sign*(D(r['original_target'])-entry)/(sign*(entry-stop))
            self.assertEqual(D(r['fixed_original_target_path']['trigger_reward_r']),expected)
            self.assertEqual(D(r['recomputed_2r_target']),entry+sign*2*sign*(entry-stop))
        self.assertTrue(any(D(r['fixed_original_target_path']['trigger_reward_r'])!=2 for r in out['rows'] if 'fixed_original_target_path' in r))

    def test_equal_stops_equal_fixed_target_paths(self):
        out=analyze(*self.fixture());equal=[r for r in out['rows'] if r.get('owner_stop_relation')=='SAME']
        self.assertEqual(len(equal),3)
        self.assertTrue(all(r['native_path']==r['fixed_original_target_path'] for r in equal))

    def test_future_prices_do_not_change_anchor_or_owner_identity(self):
        source,prefix=self.fixture();old=analyze(source,prefix);last=max(r['close_time'] for r in source['rows'])
        for r in source['rows']:
            for b in r['public_bars']:
                if b['close_time']>last:
                    b['high']=str(D(str(b['high']))*2);b['low']=str(D(str(b['low']))/2)
        new=analyze(source,prefix)
        def anchor(r):return {k:r.get(k) for k in ('candidate','native_stop','owner_stop_evidence','owner_origin_quality','stop_distance_multiplier','continuous_price_revision')}
        self.assertEqual([anchor(r) for r in old['rows']],[anchor(r) for r in new['rows']])

    def test_original_stop_change_or_price_conflict_rejected(self):
        source,prefix=self.fixture();source['rows'][0]['native']['stop_price']=0
        with self.assertRaisesRegex(ValueError,'parity'):analyze(source,prefix)
        source,prefix=self.fixture();prefix['rows'][0]['receipts'][-1]['close']='999999'
        with self.assertRaisesRegex(ValueError,'conflict'):analyze(source,prefix)

    def test_missing_or_late_prefix_not_guessed(self):
        source,prefix=self.fixture();prefix['rows'].pop()
        with self.assertRaisesRegex(ValueError,'whole_source'):analyze(source,prefix)
        source,prefix=self.fixture();prefix['rows'][0]['receipts'][0]['received_at_ms']=10**15
        with self.assertRaisesRegex(ValueError,'late_original'):analyze(source,prefix)

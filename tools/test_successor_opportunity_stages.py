from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.analyze_successor_opportunity_stages import analyze,canonical


class StageTests(TestCase):
    def fixture(self):
        root=Path(os.environ.get('SUCCESSOR_STAGE_FIXTURES',str(Path(__file__).resolve().parents[1]/'research_lab/reports')))
        names=('successor_opportunity_cohort_20261014_v1.json','successor_opportunity_stages_20261014_v1.json',
            'successor_opportunity_analysis_20261014_local_v2.json')
        return [json.loads((root/n).read_bytes()) for n in names]

    def test_all_42_nonattempts_have_explicit_market_results(self):
        data=self.fixture();old=deepcopy(data);out=analyze(*data)
        self.assertEqual(data,old);self.assertEqual(out['groups']['ALL']['count'],111)
        self.assertEqual(out['groups']['MARKET_JOB_UNAVAILABLE']['count'],14)
        self.assertEqual(out['groups']['MARKET_JOB_UNAVAILABLE']['exchange_codes'],{'-1021':7,'-1121':3})
        self.assertEqual(out['groups']['MARKET_JOIN_UNAVAILABLE']['count'],4)
        self.assertEqual(out['groups']['MARKET_JOIN_WAIT_MARKET_GEOMETRY']['count'],24)
        self.assertNotIn('PUBLISHED_NO_ATTEMPT',out['groups'])

    def test_missing_job_remains_unknown_not_rejected(self):
        cohort,stages,paths=self.fixture();missing=next(r for r in paths['rows'] if r['selection_stage']=='NO_ATTEMPT_LEDGER')
        stages['rows']=[r for r in stages['rows'] if not(r['event']['kind']=='MARKET_JOB_QUEUED'
            and (r['event']['symbol'],r['event']['close_time'])==(missing['symbol'],missing['close_time']))]
        out=analyze(cohort,stages,paths)
        self.assertEqual(next(r for r in out['rows'] if r['candidate']==missing['candidate'])['attribution'],'NO_QUEUED_JOB_IN_PINNED_STAGES')

    def test_corrupt_checksum_not_accepted(self):
        cohort,stages,paths=self.fixture();stages['rows'][0]['event']['recorded_at_ms']+=1
        with self.assertRaisesRegex(ValueError,'checksum'):analyze(cohort,stages,paths)

    def test_publication_before_finish_is_valid_original_ttl_remains(self):
        out=analyze(*self.fixture());published=[r for r in out['rows'] if r['first_published_at_ms'] is not None]
        self.assertEqual(len(published),69)
        self.assertTrue(any(r['first_published_at_ms']<r['market_finished_at_ms'] for r in published))
        self.assertTrue(all(0<r['original_deadline_headroom_ms']<15000 for r in published))

    def test_extended_publication_deadline_not_assumed_safe(self):
        cohort,stages,paths=self.fixture();ids={r['candidate']:r for r in cohort['rows']}
        item=next(r for r in stages['rows'] if r['event']['kind']=='SIGNAL_PLAN_PUBLICATION' and any(cid in ids for cid in r['event']['plan_ids']))
        e=item['event'];cid=next(cid for cid in e['plan_ids'] if cid in ids);e['published_at_ms']=ids[cid]['close_time']+15000
        item['pointer']['record_sha256']=hashlib.sha256(canonical(e)).hexdigest()
        with self.assertRaisesRegex(ValueError,'deadline'):analyze(cohort,stages,paths)

    def test_changed_candidate_denominator_not_accepted(self):
        cohort,stages,paths=self.fixture();paths['rows'].pop()
        with self.assertRaisesRegex(ValueError,'whole_candidate'):analyze(cohort,stages,paths)

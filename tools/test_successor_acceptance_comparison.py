from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools import compare_successor_hourly_acceptance as comparison
from tools.analyze_successor_hourly_auction_cohort import collect
from tools.test_successor_hourly_failed_auction import bar, VALUES
from research_lab.cpc_successor_v1 import hourly_auction_acceptance_v2 as model


class ComparisonTests(unittest.TestCase):
    def fixture(self):
        bars=[bar(i) for i in range(14)]+[bar(14,112,114,111)]
        bars += [bar(15+i,c+20,h+20,l+20) for i,(c,h,l) in enumerate(VALUES)]
        bars += [bar(29,109,112,108),bar(30,125,127,107)]
        a=collect('TESTUSDT',bars);b=collect('TESTUSDT',bars,owner_model=model)
        for d in (a,b):
            d['paths']={p['observation_id']:dict(state='HORIZON_MARK',gross_bp='0') for p in d['observations']}
            d['summary']=dict(groups={})
        return a,b

    def run_pair(self,mutate=None):
        a,b=self.fixture()
        if mutate:mutate(a,b)
        with tempfile.TemporaryDirectory() as tmp:
            roots=[Path(tmp)/'old',Path(tmp)/'new']
            for root,source in zip(roots,(a,b)):
                root.mkdir();results=[]
                for symbol in comparison.SYMBOLS:
                    target=root/(symbol+'.json');target.write_text(json.dumps(source))
                    results.append(dict(symbol=symbol,sha256=comparison.sha(target)))
                manifest=dict(all_symbols_complete=True,hourly_rows=87600,results=results,
                    runtime_authority='NONE',economic_validation=False,download_sha256='SHARED_TEST_ARCHIVE',
                    observer_model=model.VERSION,summary={})
                (root/'manifest.json').write_text(json.dumps(manifest))
            with patch.object(comparison,'BASELINE',comparison.sha(roots[0]/'manifest.json')):
                return comparison.compare(*roots)

    def test_all_candidate_facts_survive_owner_change(self):
        out=self.run_pair()
        self.assertTrue(out['full_candidate_denominator_preserved'])
        self.assertEqual(len(out['rows']),10)
        self.assertTrue(all(sum(r['exterior_replacements'].values())>0 for r in out['rows']))
        self.assertFalse(out['unseen_validation']);self.assertFalse(out['economic_cure'])

    def test_changed_candidate_is_not_ownership_revision(self):
        def mutate(a,b):b['records'][0]['lower']-=1
        with self.assertRaisesRegex(ValueError,'candidate_formation_changed'):
            self.run_pair(mutate)

    def test_shared_observation_financial_geometry_cannot_change(self):
        def mutate(a,b):
            # Add an identical identity to isolate pair-validation, not source discovery.
            original=deepcopy(a['observations'][0]);b['observations'].append(original)
            b['paths'][original['observation_id']]=deepcopy(a['paths'][original['observation_id']])
            original['target_price']='999'
        with self.assertRaisesRegex(ValueError,'shared_observation_or_path_changed'):
            self.run_pair(mutate)


if __name__=='__main__':unittest.main()

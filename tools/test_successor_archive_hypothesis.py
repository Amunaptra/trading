import copy
import json
import unittest
from tools.analyze_successor_archive_hypothesis import verify_sources,analyze
from tools.continue_successor_formation_archive import continue_archive
from tools.test_successor_formation_cohort import initial,fixture,CONTRACTS,module


def case():
    cohort,seed=initial();source=fixture();rows=copy.deepcopy(source['histories']['TESTUSDT'][9:])
    base=rows[-1]
    for i in (1,2):
        row=copy.deepcopy(base)
        for key in ('open_time','close_time','received_at_ms','event_time_ms','volume_observed_at_ms'):
            if key in row:row[key]+=i*module.FIVE
        rows.append(row)
    archive=dict(histories={'TESTUSDT':rows},contracts=CONTRACTS,
        proof=dict(captured_head=dict(head_sha256='c'*64)))
    after,bundles=continue_archive(cohort,seed,archive,'b'*64)
    return cohort,seed,archive,after,[raw for _,raw,_ in bundles]


class ArchiveHypothesisTests(unittest.TestCase):
    def test_json_persisted_cohort_matches_tuple_backed_checkpoint_canonically(self):
        from tools.extract_successor_formation_archive import canonical
        cohort,seed,archive,after,bundles=case()
        persisted=json.loads(canonical(after))
        values=verify_sources(cohort,seed,archive,'b'*64,persisted,bundles)
        self.assertEqual(analyze(persisted,[seed]+values)['comparables'],1)

    def test_complete_chain_uses_archive_bars_to_uncensor_original_event(self):
        cohort,seed,archive,after,bundles=case()
        values=verify_sources(cohort,seed,archive,'b'*64,after,bundles)
        self.assertEqual(analyze(cohort,[seed])['comparables'],0)
        result=analyze(after,[seed]+values)
        self.assertEqual(result['comparables'],1);self.assertEqual(result['rows'][0]['horizon_bars'],3)
        self.assertEqual(result['rows'][0]['entry_sha256'],next(iter(cohort['events'].values()))['entry_sha256'])
        self.assertFalse(result['economic_validation'])

    def test_missing_or_corrupt_bundle_cannot_silently_use_incomplete_sources(self):
        cohort,seed,archive,after,bundles=case()
        with self.assertRaisesRegex(ValueError,'bundle_count'):verify_sources(cohort,seed,archive,'b'*64,after,[])
        with self.assertRaisesRegex(ValueError,'exact_reconstruction'):
            verify_sources(cohort,seed,archive,'b'*64,after,[bundles[0]+b' '])

    def test_resealed_future_path_cannot_bypass_archive_reconstruction(self):
        cohort,seed,archive,after,bundles=case()
        body={k:v for k,v in copy.deepcopy(after).items() if k!='cohort_sha256'}
        next(iter(body['events'].values()))['followup']['mfe_range_width']=999
        forged=module.finish(body)
        with self.assertRaisesRegex(ValueError,'cohort_not_exact'):verify_sources(cohort,seed,archive,'b'*64,forged,bundles)

    def test_wrong_archive_binding_cannot_relabel_same_market_bars(self):
        cohort,seed,archive,after,bundles=case()
        with self.assertRaisesRegex(ValueError,'cohort_not_exact'):verify_sources(cohort,seed,archive,'d'*64,after,bundles)

if __name__=='__main__':unittest.main()

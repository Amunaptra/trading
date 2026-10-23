import copy
import unittest
from tools.continue_successor_formation_archive import continue_archive,validate_archive
from tools.test_successor_formation_cohort import initial,CONTRACTS
from tools.test_successor_unselected_formation import fixture
from tools.test_successor_event_range import stream
from tools.extract_successor_formation_archive import canonical,digest


class ContinuationTests(unittest.TestCase):
    def test_new_setup_after_hours_still_has_features_with_native_48_bar_bound(self):
        cohort,seed=initial();source=fixture();base=source['histories']['TESTUSDT'][-1]
        rows=copy.deepcopy(source['histories']['TESTUSDT'][9:])
        prices=[dict(open_time=i*300000,close_time=(i+1)*300000-1,
            open=100,high=102,low=99,close=100) for i in range(11,90)]+stream(shift=90)
        for bar in prices:
            end=bar['close_time']
            rows.append(dict(base,**bar,received_at_ms=end+100,event_time_ms=end+1,volume_observed_at_ms=end+100))
        archive=dict(histories={'TESTUSDT':rows},contracts=CONTRACTS,
            proof=dict(captured_head=dict(head_sha256='c'*64)))
        after,_=continue_archive(cohort,seed,archive,'b'*64)
        new=[e for key,e in after['events'].items() if key not in cohort['events']]
        self.assertEqual(len(new),1)
        self.assertIsNotNone(new[0]['entry']['features'])
        self.assertIsNone(new[0]['entry']['feature_error'])
        self.assertLessEqual(new[0]['entry']['features']['prior_bars'],48)

    def test_multi_hour_archive_keeps_original_owner_through_cache_pruning(self):
        cohort,seed=initial();last=seed['histories']['TESTUSDT'][-1];rows=[]
        for i in range(1,131):
            row=copy.deepcopy(last)
            for key in ('open_time','close_time','received_at_ms','event_time_ms','volume_observed_at_ms'):
                if key in row:row[key]+=i*300000
            rows.append(row)
        archive=dict(histories={'TESTUSDT':rows},contracts=CONTRACTS,
            proof=dict(captured_head=dict(head_sha256='c'*64)))
        after,bundles=continue_archive(cohort,seed,archive,'b'*64)
        self.assertEqual(len(bundles),11)
        self.assertLessEqual(max(len(b[2]['histories']['TESTUSDT']) for b in bundles),48)
        key=next(iter(cohort['events']))
        self.assertEqual(after['events'][key]['entry'],cohort['events'][key]['entry'])
        self.assertEqual(after['events'][key]['followup']['observed_followup_bars'],130)

    def test_adjacent_archive_preserves_seals_and_bundle_bounds(self):
        cohort,seed=initial();source=fixture()
        archive=dict(histories={'TESTUSDT':source['histories']['TESTUSDT'][9:]},contracts=CONTRACTS,
            proof=dict(captured_head=dict(head_sha256='c'*64)))
        after,bundles=continue_archive(cohort,seed,archive,'b'*64)
        self.assertEqual(after['unavailable'],[]);self.assertEqual(len(bundles),1)
        self.assertEqual(len(bundles[0][2]['histories']['TESTUSDT']),11)
        key=next(iter(cohort['events']))
        self.assertEqual(after['events'][key]['entry_sha256'],cohort['events'][key]['entry_sha256'])
        self.assertEqual(after['events'][key]['followup']['observed_followup_bars'],2)
        self.assertEqual(bundles[0][0],digest(bundles[0][1]))

    def test_gap_does_not_publish_partial_continuation(self):
        cohort,seed=initial();before=copy.deepcopy(cohort);source=fixture()
        archive=dict(histories={'TESTUSDT':source['histories']['TESTUSDT'][10:]},contracts=CONTRACTS,
            proof=dict(captured_head=dict(head_sha256='c'*64)))
        with self.assertRaisesRegex(ValueError,'continuation_unavailable'):continue_archive(cohort,seed,archive,'b'*64)
        self.assertEqual(cohort,before)

    def test_wrong_seed_provenance_rejected(self):
        cohort,_=initial()
        archive=dict(schema_version='SuccessorFormationCommittedArchiveV1',contracts=CONTRACTS,
            runtime_authority='NONE',execution_authority='NONE',proof=dict(terminal_head_verified=True),unavailable=[])
        archive['archive_sha256']=digest(canonical(archive));archive['seed_file_sha256']='a'*64
        validate_archive(archive,cohort,'a'*64)
        with self.assertRaisesRegex(ValueError,'provenance'):validate_archive(archive,cohort,'b'*64)

if __name__=='__main__':unittest.main()

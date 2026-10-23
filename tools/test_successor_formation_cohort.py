import copy
import importlib
import unittest
from tools.test_successor_geometry_owner_chain import name
from tools.test_successor_unselected_formation import fixture
from tools.analyze_successor_unselected_formation import analyze
module=importlib.import_module(name+'.formation_cohort_v3')
CONTRACTS={'test':'explicit'}


def initial():
    source=fixture();source['histories']['TESTUSDT']=source['histories']['TESTUSDT'][:9]
    source['saved_at_ms']=source['histories']['TESTUSDT'][-1]['received_at_ms']
    cohort=module.bootstrap(analyze(source,include_state=True),source_sha='a'*64,contracts=CONTRACTS)
    return cohort,source


class FormationCohortTests(unittest.TestCase):
    def test_implementation_change_cannot_relabel_existing_cohort(self):
        cohort,_=initial();body={k:v for k,v in copy.deepcopy(cohort).items() if k!='cohort_sha256'}
        body['implementations']['cohort']='0'*64
        with self.assertRaisesRegex(ValueError,'implementation_drift'):module.validate(module.finish(body))

    def test_entry_seal_preserved_only_forward_extended_and_repeat_idempotent(self):
        cohort,_=initial();before=copy.deepcopy(cohort);next_=fixture()
        after=module.advance(cohort,next_,source_sha='b'*64,contracts=CONTRACTS)
        self.assertEqual(cohort,before);self.assertEqual(len(after['events']),1)
        key=next(iter(cohort['events']));self.assertEqual(cohort['events'][key]['entry'],after['events'][key]['entry'])
        self.assertEqual(cohort['events'][key]['entry_sha256'],after['events'][key]['entry_sha256'])
        self.assertEqual(after['events'][key]['followup']['observed_followup_bars'],2)
        self.assertEqual(after['last_new_events'],0)
        self.assertIs(module.advance(after,next_,source_sha='b'*64,contracts=CONTRACTS),after)

    def test_missing_old_volume_not_upgraded_after_late_observation(self):
        source=fixture();source['histories']['TESTUSDT']=source['histories']['TESTUSDT'][:9]
        source['histories']['TESTUSDT'][2].pop('volume')
        source['saved_at_ms']=source['histories']['TESTUSDT'][-1]['received_at_ms']
        cohort=module.bootstrap(analyze(source,include_state=True),source_sha='a'*64,contracts=CONTRACTS)
        after=module.advance(cohort,fixture(),source_sha='b'*64,contracts=CONTRACTS)
        entry=next(iter(after['events'].values()))['entry']
        self.assertIsNone(entry['features']['signal_volume_over_formation'])
        self.assertEqual(entry,next(iter(cohort['events'].values()))['entry'])

    def test_overlap_conflict_rolls_back_symbol_no_partial_followup(self):
        cohort,_=initial();source=fixture();source['histories']['TESTUSDT'][8]['close']=105.6
        after=module.advance(cohort,source,source_sha='b'*64,contracts=CONTRACTS)
        self.assertEqual(after['owners'],cohort['owners']);self.assertEqual(after['events'],cohort['events'])
        self.assertIn('price_conflict',after['unavailable'][0]['reason'])

    def test_missing_new_bar_does_not_restart_from_new_window(self):
        cohort,_=initial();source=fixture();source['histories']['TESTUSDT']=source['histories']['TESTUSDT'][10:]
        after=module.advance(cohort,source,source_sha='b'*64,contracts=CONTRACTS)
        self.assertEqual(after['events'],cohort['events']);self.assertEqual(after['owners'],cohort['owners'])
        self.assertEqual(after['last_new_events'],0);self.assertEqual(len(after['unavailable']),1)

    def test_pruned_overlap_or_adjacent_new_only_history_does_not_need_reseed(self):
        for start in (6,9):
            cohort,_=initial();source=fixture();source['histories']['TESTUSDT']=source['histories']['TESTUSDT'][start:]
            after=module.advance(cohort,source,source_sha='b'*64,contracts=CONTRACTS)
            self.assertEqual(after['unavailable'],[]);self.assertEqual(len(after['events']),1)
            self.assertEqual(next(iter(after['events'].values()))['followup']['observed_followup_bars'],2)

    def test_distinct_child_breakout_added_once_with_parent_entry_preserved(self):
        cohort,_=initial();source=fixture();rows=source['histories']['TESTUSDT'][:9]
        prices=[(105.5,107,105,106),(106,107.5,105,106),(106,110,105,107),
            (107,108,105,106),(106,108,104,106),(106,108,103,106),
            (106,108,104,106),(106,108,105,106),(106,112,105,111)]
        for i,(o,h,l,c) in enumerate(prices,9):
            end=(i+1)*module.FIVE-1
            rows.append(dict(rows[-1],open_time=i*module.FIVE,close_time=end,open=o,high=h,low=l,close=c,
                received_at_ms=end+100,event_time_ms=end+1,volume_observed_at_ms=end+100))
        source['histories']['TESTUSDT']=rows;source['saved_at_ms']=rows[-1]['received_at_ms']
        after=module.advance(cohort,source,source_sha='b'*64,contracts=CONTRACTS)
        self.assertEqual(after['unavailable'],[]);self.assertEqual(after['last_new_events'],1)
        self.assertEqual(len(after['events']),2)
        oldkey=next(iter(cohort['events']));self.assertEqual(after['events'][oldkey]['entry'],cohort['events'][oldkey]['entry'])
        child=next(e for k,e in after['events'].items() if k!=oldkey)
        self.assertEqual(child['entry']['entry_owner']['state']['active']['parent_setup_id'],
            cohort['events'][oldkey]['entry']['entry_owner']['state']['active']['setup_id'])

    def test_contract_clock_membership_change_not_silent(self):
        cohort,source=initial()
        with self.assertRaisesRegex(ValueError,'contract_drift'):module.advance(cohort,fixture(),source_sha='b'*64,contracts={})
        with self.assertRaisesRegex(ValueError,'rewind'):module.advance(cohort,source,source_sha='b'*64,contracts=CONTRACTS)
        source=fixture();source['histories']={}
        with self.assertRaisesRegex(ValueError,'membership'):module.advance(cohort,source,source_sha='b'*64,contracts=CONTRACTS)

    def test_rehashed_cohort_cannot_change_feature_without_entry_seal(self):
        cohort,_=initial();body={k:v for k,v in copy.deepcopy(cohort).items() if k!='cohort_sha256'}
        entry=next(iter(body['events'].values()));entry['entry']['features']['signal_volume_over_formation']=999
        forged=module.finish(body)
        with self.assertRaisesRegex(ValueError,'entry_seal'):module.validate(forged)

if __name__=='__main__':unittest.main()

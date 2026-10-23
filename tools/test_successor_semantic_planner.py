"""Staged original builder with corrected retest branch; no runtime authority."""
import importlib.util
import json
from pathlib import Path
import unittest
from research_lab.cpc_successor_v1.tests.test_entry_window_v2 import fixture,POLICY

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE_POLICY=json.loads((ROOT/'tmp/successor_semantic_contract/candidate_policy.json').read_text())


def staged_builder():
    path=ROOT/'tmp/successor_semantic_contract/entry_window_v2.py'
    spec=importlib.util.spec_from_file_location('research_lab.cpc_successor_v1.entry_window_semantic_candidate',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.build_entry_window


class SemanticPlannerTests(unittest.TestCase):
    def run_bars(self,side,post):
        s,b,p=fixture(side)
        for i,(o,h,l,c) in enumerate(post,start=13):
            b.append(dict(open_time=i*300000,close_time=(i+1)*300000-1,open=o,high=h,low=l,close=c))
        return staged_builder()(structure=s,closed_5m_bars=b,barriers=p,policy=CANDIDATE_POLICY,as_of_ms=b[-1]['close_time'])

    def test_first_break_geometry_unchanged(self):
        from research_lab.cpc_successor_v1.entry_window_v2 import build_entry_window
        for side in ('long','short'):
            s,b,p=fixture(side);args=dict(structure=s,closed_5m_bars=b,barriers=p,policy=POLICY,as_of_ms=b[-1]['close_time'])
            before=build_entry_window(**args);after=staged_builder()(**{**args,'policy':CANDIDATE_POLICY})
            for key in ('status','route','signal_reference','stop_price','target_price','risk_distance',
                'first_breakout_close_time','entry_extension_r','remaining_target_space_r'):
                self.assertEqual(before[key],after[key])

    def test_wick_only_contact_no_longer_called_retest(self):
        result=self.run_bars('long',[(102,104,100.5,103)])
        self.assertEqual('WAIT_RETEST',result['status'])
        self.assertEqual('LEVEL_TOUCH_WITHOUT_SEPARATE_CORRECTION',result['pattern_wait_reason'])

    def test_correction_without_resume_stays_correction(self):
        result=self.run_bars('long',[(102,103,100.5,101.5)])
        self.assertEqual('WAIT_RETEST',result['status'])
        self.assertEqual('CLOSED_CORRECTION_NOT_RESUMED',result['pattern_wait_reason'])

    def test_true_long_short_retest_resume_accepted_as_observation(self):
        for side,post in (('long',[(102,103,100.5,101.5),(101.5,104,101.2,103.5)]),
            ('short',[(98,99.5,97,98.5),(98.5,98.8,96,96.5)])):
            result=self.run_bars(side,post)
            self.assertEqual('CLOSED_5M_RETEST_RECLAIM',result['route'])
            self.assertEqual('CLOSED_RETEST_RESUME',result['setup_lifecycle']['phase'])
            self.assertFalse(result['eligible_for_execution'])
            self.assertFalse(result['economic_validation'])

    def test_failed_attempt_not_revived(self):
        result=self.run_bars('long',[(102,103,99,100),(100,104,99,103)])
        self.assertEqual('INVALIDATED',result['status'])
        self.assertEqual('FAILED_RANGE_CROSS',result['setup_lifecycle']['phase'])

    def test_old_policy_cannot_silently_select_new_semantics(self):
        s,b,p=fixture()
        result=staged_builder()(structure=s,closed_5m_bars=b,barriers=p,policy=POLICY,as_of_ms=b[-1]['close_time'])
        self.assertEqual('UNAVAILABLE',result['status'])
        self.assertEqual(['setup_lifecycle_contract_unbound'],result['reason_codes'])

if __name__=='__main__':unittest.main()

"""Reject partial, late, dirty or unowned comparison receipts."""
from copy import deepcopy
import unittest
from tools.compare_successor_entry_responses import analyze


def fixture():
    experiment=dict(response='ACK',process_only=True,dropped=0,original_hashes={'a':'hash'},
        final_hashes={'a':'hash'},canonical_sources_unchanged=True,
        events=[dict(kind='ENTRY_POST',symbol=s,started_at_ms=100,finished_at_ms=400) for s in ('ETHUSDT','SOLUSDT')])
    plans=[dict(candidate_id=s,symbol=s) for s in ('ETHUSDT','SOLUSDT')]
    runner=dict(test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',capacity_target=2,plans=plans,boundary_ms=100,
        original_policy_restored_exact=True,
        attempts=[dict(candidate_id=p['candidate_id'],symbol=p['symbol'],status='PROTECTED_OPEN',finished_at_ms=1000) for p in plans],
        cleanup=[dict(candidate_id=p['candidate_id'],result=dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED')) for p in plans])
    return experiment,runner


class ComparisonTests(unittest.TestCase):
    def test_exact_pair_reports_post_and_protection_separately(self):
        result=analyze(*fixture(),'ACK')
        self.assertEqual(result['total_serial_entry_post_ms'],600)
        self.assertEqual(result['max_protection_after_close_ms'],900)

    def test_failed_restoration_cleanup_source_or_identity_rejected(self):
        for kind in ('policy','cleanup','source','identity','lost_event','response'):
            e,r=deepcopy(fixture())
            if kind=='policy':r['original_policy_restored_exact']=False
            elif kind=='cleanup':r['cleanup'][0]['result']['status']='UNCERTAIN'
            elif kind=='source':e['final_hashes']['a']='changed'
            elif kind=='identity':r['attempts'][0]['candidate_id']='foreign'
            elif kind=='lost_event':e['dropped']=1
            else:e['response']='RESULT'
            with self.subTest(kind=kind),self.assertRaises(ValueError):analyze(e,r,'ACK')

    def test_late_unprotected_or_negative_duration_never_passes(self):
        for kind in ('late','status','negative'):
            e,r=fixture()
            if kind=='late':r['attempts'][0]['finished_at_ms']=15100
            elif kind=='status':r['attempts'][0]['status']='OUTCOME_UNKNOWN'
            else:e['events'][0]['finished_at_ms']=99
            with self.subTest(kind=kind),self.assertRaises(ValueError):analyze(e,r,'ACK')


if __name__=='__main__':unittest.main()

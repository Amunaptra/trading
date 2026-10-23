import unittest
from tools.analyze_successor_parallel_demo_result import engineering_acceptance


class CapacityAnalysisTests(unittest.TestCase):
    def test_loaded_total_ten_is_not_ten_fresh_and_needs_original_deadline(self):
        proof,rows=self.case()
        proof.update(ten_entry_capacity_proven=False,loaded_capacity10=True,
            loaded_total_capacity_proven=True,capacity_target=7,
            before_boundary=[{}, {}, {}],ten_protected_owner_snapshot=[{}]*10)
        proof['attempts']=proof['attempts'][:7];proof['plans']=proof['plans'][:7]
        result=engineering_acceptance(proof,rows[:7])
        self.assertEqual(result['capacity_acceptance'],'FAIL')
        self.assertEqual(result['loaded_total_capacity_acceptance'],'PASS')
        proof['attempts'][0]['finished_at_ms']=315000
        self.assertEqual(engineering_acceptance(proof,rows[:7])['loaded_total_capacity_acceptance'],'NOT_PROVEN')

    def test_aborted_before_plan_is_capacity_failure_not_exception_or_success(self):
        result=engineering_acceptance(dict(boundary_ms=300000,ten_entry_capacity_proven=False),[])
        self.assertEqual('FAIL',result['capacity_acceptance'])
        self.assertEqual('PENDING_OR_FAILED',result['close_accounting_acceptance'])
        self.assertFalse(result['full_stability_proven'])

    def case(self):
        plans=[dict(candidate_id=str(i),plan_hash=str(i)) for i in range(10)]
        attempts=[dict(candidate_id=str(i),status='PROTECTED_OPEN',finished_at_ms=314999) for i in range(10)]
        proof=dict(plans=plans,attempts=attempts,boundary_ms=300000,ten_entry_capacity_proven=True,
                   original_policy_restored_exact=True)
        rows=[dict(plan_hash=str(i),evaluation_eligible=False,sync_delay_seconds=20) for i in range(10)]
        return proof,rows

    def test_full_engineering_acceptance_does_not_claim_full_stability(self):
        proof,rows=self.case();result=engineering_acceptance(proof,rows)
        self.assertEqual(result['capacity_acceptance'],'PASS')
        self.assertEqual(result['close_accounting_acceptance'],'PASS')
        self.assertFalse(result['full_stability_proven'])

    def test_no_closed_rows_not_a_vacuous_success(self):
        proof,_=self.case();result=engineering_acceptance(proof,[])
        self.assertEqual(result['close_accounting_acceptance'],'PENDING_OR_FAILED')

    def test_late_protection_duplicate_identity_or_missing_timing_not_accepted(self):
        proof,rows=self.case();proof['attempts'][0]['finished_at_ms']=315000
        self.assertEqual(engineering_acceptance(proof,rows)['capacity_acceptance'],'FAIL')
        proof,rows=self.case();rows[-1]['plan_hash']='0'
        self.assertEqual(engineering_acceptance(proof,rows)['close_accounting_acceptance'],'PENDING_OR_FAILED')
        proof,rows=self.case();rows[-1]['sync_delay_seconds']=None
        self.assertEqual(engineering_acceptance(proof,rows)['close_accounting_acceptance'],'PENDING_OR_FAILED')


if __name__=='__main__':unittest.main()

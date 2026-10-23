import unittest
from tools.test_successor_parallel_demo import preplan_abort_safe_to_recheck


class PreplanAbortRecheckTests(unittest.TestCase):
    def case(self):
        return dict(test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',
            status='BATCH_FAILED_ENTRIES_PAUSED',failure_phase='PRE_BOUNDARY_FRESH_ACCOUNT',
            error_code='authenticated_demo_account_unavailable',capacity_target=2,
            symbols=['ETHUSDT','SOLUSDT'],before_boundary=[{'candidate_id':'owned'}],
            plans=[],attempts=[],cleanup=[])

    def test_exact_get_failure_only_permits_fresh_recheck(self):
        self.assertTrue(preplan_abort_safe_to_recheck(self.case(),[],[],[]))

    def test_any_plan_dispatch_or_cleanup_blocks(self):
        for args in (([{}],[],[]),([],[{}],[]),([],[],[{}])):
            self.assertFalse(preplan_abort_safe_to_recheck(self.case(),*args))
        for key in ('plans','attempts','cleanup'):
            self.assertFalse(preplan_abort_safe_to_recheck(dict(self.case(),**{key:[{}]}),[],[],[]))

    def test_post_dispatch_or_unknown_failure_blocks(self):
        for change in (dict(failure_phase='BATCH_DISPATCH'),dict(error_code='UNKNOWN'),
                       dict(status='BATCH_DRAINED'),dict(test_kind='NATURAL')):
            self.assertFalse(preplan_abort_safe_to_recheck(dict(self.case(),**change),[],[],[]))

    def test_full_capacity_and_other_inventory_contract_blocks(self):
        for change in (dict(capacity_target=10),dict(before_boundary=[]),dict(symbols=['OTHERUSDT'])):
            self.assertFalse(preplan_abort_safe_to_recheck(dict(self.case(),**change),[],[],[]))


if __name__=='__main__':
    unittest.main()

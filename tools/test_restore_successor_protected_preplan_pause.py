import unittest
from tools.restore_successor_protected_preplan_pause import validate


class ProtectedPreplanSafetyTests(unittest.TestCase):
    def case(self):
        original = dict(mode='ACTIVE_DEMO', orders_enabled=True)
        proof = dict(test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',
            status='BATCH_FAILED_ENTRIES_PAUSED', failure_phase='PRE_BOUNDARY_FRESH_ACCOUNT',
            error_code='authenticated_demo_account_unavailable', symbols=['ETHUSDT', 'SOLUSDT'],
            capacity_target=2, before_boundary=[dict(candidate_id='natural')],
            plans=[], attempts=[], cleanup=[])
        return proof, original, dict(original, orders_enabled=False)

    def test_exact_never_planned_case(self):
        validate(*self.case())

    def test_exact_single_nonfill_and_limit_are_never_planned_cases(self):
        proof,original,current=self.case()
        for flag in ('nonfill_probe','single_limit_probe'):
            single=dict(proof,symbols=['ETHUSDT'],capacity_target=1,**{flag:True})
            validate(single,original,current)
            with self.assertRaises(ValueError):
                validate(dict(single,nonfill_probe=True,single_limit_probe=True),original,current)
            with self.assertRaises(ValueError):
                validate(dict(single,plans=[{}]),original,current)

    def test_any_possible_test_activity_rejected(self):
        proof, original, current = self.case()
        for key in ('plans', 'attempts', 'cleanup'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(dict(proof, **{key: [{}]}), original, current)

    def test_other_phase_or_missing_original_inventory_rejected(self):
        proof, original, current = self.case()
        for change in (dict(failure_phase='BATCH_DISPATCH'), dict(before_boundary=[]),
                       dict(symbols=['OTHERUSDT']), dict(capacity_target=10)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate(dict(proof, **change), original, current)

    def test_policy_drift_rejected(self):
        proof, original, current = self.case()
        with self.assertRaises(ValueError):
            validate(proof, original, dict(current, unrelated='changed'))


if __name__ == '__main__':
    unittest.main()

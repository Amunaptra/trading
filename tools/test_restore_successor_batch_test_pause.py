import unittest
from copy import deepcopy
from tools.restore_successor_batch_test_pause import validate


class RecoveryTests(unittest.TestCase):
    def fixture(self):
        plans=[dict(candidate_id=str(i),symbol='S'+str(i)+'USDT',plan_hash='p'+str(i)) for i in range(10)]
        proof=dict(test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',status='BATCH_FAILED_ENTRIES_PAUSED',
            before_boundary=[],plans=plans,capacity_target=10,cleanup=[dict(candidate_id=p['candidate_id'],
            result=dict(status='NO_ACTIVE_OWNED_TEST_RESERVATION')) for p in plans])
        original=dict(mode='ACTIVE_DEMO',orders_enabled=True)
        row=dict(candidate_id='0',state='RESERVED',expires_at_ms=10,signal_plan=plans[0])
        return proof,original,dict(original,orders_enabled=False),[row],20

    def test_exact_expired_never_claimed_allowed(self):validate(*self.fixture())

    def test_unknown_attempted_filled_foreign_or_future_rejected(self):
        for change in (dict(state='OUTCOME_UNKNOWN'),dict(state='SUBMITTING'),dict(state='FILLED'),
                       dict(submitted_at_ms=1),dict(candidate_id='foreign'),dict(expires_at_ms=21),dict(intent={'x':1})):
            values=list(self.fixture());values[3][0].update(change)
            with self.subTest(change=change),self.assertRaises(ValueError):validate(*values)

    def test_geometry_and_current_policy_drift_rejected(self):
        values=list(self.fixture());values[3][0]['signal_plan']=dict(candidate_id='0',plan_hash='changed')
        with self.assertRaises(ValueError):validate(*values)
        values=list(self.fixture());values[2]['orders_enabled']=True
        with self.assertRaises(ValueError):validate(*values)

    def test_missing_or_uncertain_cleanup_rejected(self):
        for modify in ('missing','uncertain'):
            values=list(self.fixture())
            if modify=='missing':values[0]['cleanup'].pop()
            else:values[0]['cleanup'][0]['result']['status']='CLEANUP_UNCERTAIN_NO_RETRY'
            with self.assertRaises(ValueError):validate(*values)


if __name__=='__main__':unittest.main()

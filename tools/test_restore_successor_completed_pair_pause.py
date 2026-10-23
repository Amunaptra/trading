import unittest
from tools.test_compare_successor_entry_responses import fixture
from tools.restore_successor_completed_pair_pause import validate


class RestorePairTests(unittest.TestCase):
    def case(self):
        _,proof=fixture(); proof.update(status='BATCH_DRAINED',phase='FINAL_FRESH_EMPTY_BOUNDARY',symbols=['ETHUSDT','SOLUSDT'])
        original=dict(mode='ACTIVE_DEMO',orders_enabled=True)
        return proof,original,dict(original,orders_enabled=False)

    def test_exact_terminal_pair_accepted(self):
        validate(*self.case())

    def test_unfinished_dirty_or_foreign_pair_never_grants_restore(self):
        for kind in ('phase','status','cleanup','identity','policy','scope'):
            p,o,c=self.case()
            if kind=='phase':p['phase']='BATCH_DISPATCH'
            elif kind=='status':p['status']='BATCH_STARTED'
            elif kind=='cleanup':p['cleanup'][0]['result']['status']='UNCERTAIN'
            elif kind=='identity':p['attempts'][0]['candidate_id']='foreign'
            elif kind=='policy':c['other_change']=True
            else:p['capacity_target']=10
            with self.subTest(kind=kind),self.assertRaises(ValueError):validate(p,o,c)


if __name__=='__main__':unittest.main()

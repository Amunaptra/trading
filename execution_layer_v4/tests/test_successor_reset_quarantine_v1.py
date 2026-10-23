import copy,json,sqlite3,tempfile,unittest
from contextlib import closing
from pathlib import Path
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from execution_layer_v4.tests.test_successor_reservations_v2 import candidate


class ResetQuarantineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'owners.sqlite';self.ledger=SuccessorReservations(self.path)
    def tombstone(self,quarantine=True,symbol='TEST0USDT'):
        owner=dict(symbol=symbol,candidate_id='old',account_reset=dict(symbol_quarantine_active=quarantine,
            unresolved_protection_algo_ids=[1000000246666931],exit_fill_verified=False,net_pnl_usdt=None))
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('INSERT INTO reservations VALUES(?,?,?,?,?,?)',('old','old-plan',symbol,'ACCOUNT_RESET_UNRESOLVED',1,json.dumps(owner)))
            db.commit()
        return owner
    def test_fresh_candidate_same_symbol_rejected_without_new_reservation(self):
        saved=self.tombstone();r=self.ledger.reserve(**candidate())
        self.assertEqual(r['status'],'REJECTED');self.assertEqual(r['reason'],'symbol_quarantined_after_demo_reset')
        self.assertEqual(self.ledger.active(),[])
        with closing(sqlite3.connect(self.path)) as db:
            state,raw=db.execute('SELECT state,payload FROM reservations').fetchone()
        self.assertEqual(state,'ACCOUNT_RESET_UNRESOLVED');self.assertEqual(json.loads(raw),saved)
    def test_other_symbol_can_reserve_and_claim(self):
        self.tombstone();args=candidate(1);r=self.ledger.reserve(**args)
        self.assertEqual(r['status'],'RESERVED')
        p=args['signal_plan'];claim=self.ledger.claim_submit(candidate_id=p['candidate_id'],signal_plan_hash=p['plan_hash'],now_ms=args['now_ms'])
        self.assertTrue(claim['first_attempt'])
    def test_does_not_consume_a_position_slot(self):
        self.tombstone()
        results=[self.ledger.reserve(**candidate(i)) for i in range(1,11)]
        self.assertEqual(sum(r['status']=='RESERVED' for r in results),10)
    def test_reserved_before_quarantine_cannot_claim(self):
        args=candidate();self.assertEqual(self.ledger.reserve(**args)['status'],'RESERVED');self.tombstone()
        p=args['signal_plan'];r=self.ledger.claim_submit(candidate_id=p['candidate_id'],signal_plan_hash=p['plan_hash'],now_ms=args['now_ms'])
        self.assertFalse(r['first_attempt']);self.assertEqual(r['status'],'SYMBOL_QUARANTINED_AFTER_DEMO_RESET')
    def test_old_reset_without_quarantine_not_a_new_symbol_ban(self):
        self.tombstone(False);self.assertEqual(self.ledger.reserve(**candidate())['status'],'RESERVED')
    def test_restart_retains_hold(self):
        self.tombstone();reopened=SuccessorReservations(self.path)
        self.assertEqual(reopened.reserve(**candidate())['reason'],'symbol_quarantined_after_demo_reset')


if __name__=='__main__':unittest.main()

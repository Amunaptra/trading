import copy,json,sqlite3,unittest
from tools import reconcile_bome_reset_20261020 as reset

def owner():
    return dict(candidate_id=reset.CID,symbol='BOMEUSDT',entry_order=dict(orderId=227296804,
        symbol='BOMEUSDT',side='BUY',status='FILLED',executedQty='162919',avgPrice='.0006123',
        clientOrderId='csv2_'+reset.CID[:30]),intent=dict(plan_hash=reset.PLAN),
        emergency_exit_attempted=True,execution_incident=dict(reason='keep'),verified_protection=[dict(algoId=1000000246666931)])
def fact(at):
    return dict(environment='binance_futures_demo',complete=True,position_mode='ONE_WAY',
        observed_at_ms=at,entry_orders=[],algo_orders=[],positions=[],
        exact_position=dict(symbol='BOMEUSDT',positionSide='BOTH',positionAmt='0'),
        old_stop=dict(symbol='BOMEUSDT',algoId=1000000246666931,
            clientAlgoId='v4stop_BOMEUSDT_e69a4d562059',algoStatus='TRIGGERING',actualOrderId=''))
class ResetReconciliationTests(unittest.TestCase):
    def db(self):
        db=sqlite3.connect(':memory:',isolation_level=None);self.addCleanup(db.close)
        db.execute('CREATE TABLE reservations(candidate TEXT PRIMARY KEY,plan_hash TEXT,symbol TEXT,state TEXT,expires INTEGER,payload TEXT)')
        db.execute('INSERT INTO reservations VALUES(?,?,?,?,?,?)',(reset.CID,reset.PLAN,'BOMEUSDT','FILLED',1,json.dumps(owner())))
        return db
    def apply(self,db,facts=None):return reset.archive(db,facts or [fact(1000),fact(2000)],2100,'operation')
    def test_reset_is_unknown_not_a_profitable_or_losing_close(self):
        db=self.db();result=self.apply(db)
        self.assertEqual(result['state'],'ACCOUNT_RESET_UNRESOLVED');self.assertIsNone(result['net_pnl_usdt'])
        row=db.execute('SELECT state,payload FROM reservations').fetchone();saved=json.loads(row['payload'])
        for key,value in owner().items():self.assertEqual(saved[key],value)
        self.assertNotIn('exit_order',saved);self.assertFalse(saved['account_reset']['exit_fill_verified'])
        self.assertTrue(saved['account_reset']['symbol_quarantine_active'])
        self.assertFalse(saved['account_reset']['strategy_evaluation_eligible'])
    def test_idempotent_but_different_operation_forbidden(self):
        db=self.db();self.apply(db);self.assertFalse(self.apply(db)['changed'])
        with self.assertRaises(ValueError):reset.archive(db,[fact(1000),fact(2000)],2100,'different')
    def test_nonflat_or_missing_exact_or_orders_refuse_release(self):
        for key,value in [('positions',[dict(positionAmt='1')]),('entry_orders',[{}]),('algo_orders',[{}]),
            ('exact_position',dict(symbol='BOMEUSDT',positionSide='BOTH',positionAmt='1')),('environment','prod'),('complete',False)]:
            db=self.db();f=fact(1000);f[key]=value
            with self.assertRaises((ValueError,ArithmeticError)):self.apply(db,[f,fact(2000)])
            self.assertEqual(db.execute('SELECT state FROM reservations').fetchone()[0],'FILLED')
    def test_unrelated_or_executing_child_is_not_this_reset_exception(self):
        for key,value in [('algoId',1),('actualOrderId','123'),('algoStatus','FINISHED')]:
            db=self.db();f=fact(1000);f['old_stop'][key]=value
            with self.assertRaises(ValueError):self.apply(db,[f,fact(2000)])
    def test_other_active_owner_or_wrong_owner_refuse(self):
        db=self.db();db.execute("INSERT INTO reservations VALUES('other','p','OTHER','RESERVED',1,'{}')")
        with self.assertRaises(ValueError):self.apply(db)
        db=self.db();o=owner();o['entry_order']['orderId']=2;db.execute('UPDATE reservations SET payload=?',(json.dumps(o),))
        with self.assertRaises(ValueError):self.apply(db)
    def test_two_fresh_distinct_reads_required(self):
        for facts in ([fact(2000),fact(2000)],[fact(-20000),fact(2000)],[fact(2000)]):
            with self.assertRaises(ValueError):self.apply(self.db(),facts)
    def test_quarantine_is_persisted_atomically(self):
        db=self.db();self.apply(db)
        from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
        self.assertTrue(SuccessorReservations._reset_quarantine(db,'BOMEUSDT'))
        self.assertFalse(SuccessorReservations._reset_quarantine(db,'ETHUSDT'))

if __name__=='__main__':unittest.main()

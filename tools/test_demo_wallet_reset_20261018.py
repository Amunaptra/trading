import importlib.util,json,sqlite3,unittest,sys,tempfile
from pathlib import Path
spec=importlib.util.spec_from_file_location('reset_repair',Path(__file__).with_name('reconcile_demo_wallet_reset_20261018.py'))
M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)
def owner():
    return dict(candidate_id=M.CID,symbol='ZKUSDT',entry_order=dict(orderId=247571896,
        executedQty='6828',symbol='ZKUSDT',side='BUY',status='FILLED',clientOrderId='csv2_'+M.CID[:30]),
        intent=dict(plan_hash=M.PLAN,entry_order_id=247571896),signal_plan=dict(candidate_id=M.CID,plan_hash=M.PLAN),
        recovery_failure=dict(stage='VERIFY_CONSERVED_OWNED_EXITS',reason='successor_exit_quantity_not_conserved'),
        verified_protection=[{'algoId':1}],original_stop_price='0.014461')
def facts(at):return dict(environment='binance_futures_demo',complete=True,position_mode='ONE_WAY',
    observed_at_ms=at,positions=[],entry_orders=[],algo_orders=[],exact_position=dict(symbol='ZKUSDT',positionSide='BOTH',positionAmt='0'))
class ResetTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform=='linux','Linux flock semantics')
    def test_same_existing_lock_excludes_engine_and_does_not_replace_inode(self):
        import fcntl
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'write.lock';path.touch();inode=path.stat().st_ino
            with path.open('a') as engine:
                fcntl.flock(engine,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with M.existing_writer_lock(path) as acquired:self.assertFalse(acquired)
                fcntl.flock(engine,fcntl.LOCK_UN)
            with M.existing_writer_lock(path) as acquired:
                self.assertTrue(acquired)
                with path.open('a') as engine:
                    with self.assertRaises(BlockingIOError):fcntl.flock(engine,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.assertEqual(path.stat().st_ino,inode)
    def db(self):
        db=sqlite3.connect(':memory:',isolation_level=None);self.addCleanup(db.close)
        db.execute('CREATE TABLE reservations(candidate TEXT PRIMARY KEY,plan_hash TEXT,symbol TEXT,state TEXT,expires INTEGER,payload TEXT)')
        self.before=owner();db.execute('INSERT INTO reservations VALUES(?,?,?,?,?,?)',(M.CID,M.PLAN,'ZKUSDT','FILLED',1,json.dumps(self.before)))
        return db
    def apply(self,db,values=None):return M.archive(db,facts=values or [facts(1000),facts(2000)],now=2100,operation='test',backup='/backup/test')
    def test_unknown_terminal_preserves_source_without_fake_close(self):
        db=self.db();r=self.apply(db);self.assertTrue(r['changed']);self.assertIsNone(r['net_pnl_usdt'])
        state,raw=db.execute('SELECT state,payload FROM reservations').fetchone();out=json.loads(raw)
        self.assertEqual(state,M.STATE);self.assertNotEqual(state,'CLOSED')
        for key,value in self.before.items():self.assertEqual(out[key],value)
        self.assertNotIn('exit_order',out);self.assertNotIn('closure',out)
        self.assertFalse(out['account_reset']['exit_fill_verified']);self.assertFalse(out['account_reset']['strategy_evaluation_eligible'])
        self.assertEqual(db.execute('SELECT COUNT(*) FROM reservations WHERE state IN (?,?,?,?)',M.ACTIVE).fetchone()[0],0)
        self.assertEqual(db.execute('SELECT COUNT(*) FROM reservations WHERE candidate=?',(M.CID,)).fetchone()[0],1)
    def test_idempotent_and_conflicting_reset_refused(self):
        db=self.db();self.apply(db);before=db.execute('SELECT payload FROM reservations').fetchone()[0]
        self.assertFalse(self.apply(db)['changed']);self.assertEqual(db.execute('SELECT payload FROM reservations').fetchone()[0],before)
        with self.assertRaises(ValueError):M.archive(db,facts=[facts(1000),facts(2000)],now=2100,operation='other',backup='/backup')
    def test_orders_positions_mainnet_incomplete_cannot_release(self):
        for key,value in [('entry_orders',[{'id':1}]),('algo_orders',[{'id':2}]),('positions',[{'positionAmt':'1'}]),('environment','prod'),('complete',False),('exact_position',{})]:
            with self.subTest(key=key):
                db=self.db();bad=facts(1000);bad[key]=value
                with self.assertRaises((ValueError,ArithmeticError,TypeError)):self.apply(db,[bad,facts(2000)])
                self.assertEqual(db.execute('SELECT state FROM reservations').fetchone()[0],'FILLED')
    def test_other_owner_same_clock_and_stale_refuse(self):
        db=self.db();db.execute('INSERT INTO reservations VALUES(?,?,?,?,?,?)',('other','p','OTHER','RESERVED',1,'{}'))
        with self.assertRaises(ValueError):self.apply(db)
        db=self.db()
        with self.assertRaises(ValueError):self.apply(db,[facts(2000),facts(2000)])
        with self.assertRaises(ValueError):M.validate_flat(facts(1),21000)
    def test_wrong_owner_and_existing_exit_refuse(self):
        for key,value in [('symbol','BTCUSDT'),('exit_order',{'orderId':123}),('recovery_failure',{})]:
            db=self.db();o=owner();o[key]=value;db.execute('UPDATE reservations SET payload=?',(json.dumps(o),))
            with self.assertRaises(ValueError):self.apply(db)
            self.assertEqual(db.execute('SELECT state FROM reservations').fetchone()[0],'FILLED')
    def test_prospective_keeps_nonclosed_entry_unknown(self):
        source=Path(__file__).with_name('successor_prospective_accounting_20261018.py').read_text()
        self.assertIn("if state!='CLOSED':r['classification']='OPEN_OR_UNRESOLVED_ENTRY'",source)
if __name__=='__main__':unittest.main()

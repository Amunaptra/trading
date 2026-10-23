import hashlib
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from tools.analyze_successor_boundary_payoff import join


class BoundaryPayoffTests(unittest.TestCase):
    def test_both_sides_use_filled_price_original_stop_quantity_and_leave_db_unchanged(self):
        for side,stop in (('long','0.8'),('short','1.2')):
            with tempfile.TemporaryDirectory() as folder:
                path=Path(folder)/'owner.sqlite'
                owner=dict(intent={'source_plan':dict(plan_hash='hash',symbol='AAAUSDT',side=side)},
                    entry_order=dict(avgPrice='1',executedQty='10'),original_stop_price=stop)
                with closing(sqlite3.connect(path)) as db:
                    db.execute('CREATE TABLE reservations(candidate TEXT,state TEXT,payload TEXT)')
                    db.execute('INSERT INTO reservations VALUES(?,?,?)',('id','CLOSED',json.dumps(owner)))
                    db.commit()
                before=hashlib.sha256(path.read_bytes()).hexdigest()
                feature=dict(candidate='id',symbol='AAAUSDT',side=side,outcome='profit_lock',net='1',
                    chosen_boundary_confirmed=True,route='CLOSED_5M_BREAKOUT')
                inventory=dict(rows=[dict(successor_candidate_id='id',symbol='AAAUSDT',side=side,
                    plan_hash='hash',outcome='profit_lock',net_pnl_usdt='1')])
                result=join(dict(rows=[feature]),inventory,path)
                self.assertEqual('2.0',result['rows'][0]['initial_fill_risk_usdt'])
                self.assertEqual('0.5',result['rows'][0]['net_r'])
                self.assertEqual(before,hashlib.sha256(path.read_bytes()).hexdigest())
                inventory['rows'][0]['plan_hash']='foreign'
                self.assertEqual([],join(dict(rows=[feature]),inventory,path)['rows'])
                self.assertEqual(before,hashlib.sha256(path.read_bytes()).hexdigest())


if __name__=='__main__':unittest.main()

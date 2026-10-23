"""Known owned closure must not be resurrected by the legacy empty-read hold."""
from contextlib import closing
import copy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from execution_layer_v4.lifecycle_reconcile_once import hold_transient_empty_position_read, validate_closed_owner_projection
from execution_layer_v4.src.lifecycle_publication_guard import SnapshotSuperseded


class ClosedSuccessorProjectionTests(unittest.TestCase):
    def setUp(self):
        root=Path(os.environ.get('GRAVITY_EVIDENCE_ROOT',Path(__file__).resolve().parents[2]))
        # All values from the frozen actual BAT close, not a fabricated profitable trade.
        capture=json.loads((root/'data_lake/research/successor_post_clock_delta_20261018_v1/followup_20261018_v3.json').read_text())
        self.item=next(r for r in capture['owners'] if r['candidate'].startswith('0074875'))
        self.owner=copy.deepcopy(self.item['owner']);entry=self.owner['entry_order'];plan=self.owner['signal_plan']
        self.previous=dict(symbol=plan['symbol'],side=plan['side'],position_open=True,state='PROTECTED_OPEN',
                           plan_snapshot=dict(engine=plan['engine'],candidate_id=plan['candidate_id'],
                                              entry_order_id=entry['orderId'],plan_hash=plan['plan_hash']))
        self.temp=tempfile.TemporaryDirectory(prefix='closed-projection-');self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'positions_state.json';self.path.write_text(json.dumps({'positions':[self.previous]}))
        self.ledger=Path(self.temp.name)/'owners.sqlite3'
        with closing(sqlite3.connect(self.ledger)) as db:
            db.execute('CREATE TABLE reservations(candidate TEXT PRIMARY KEY,symbol TEXT,state TEXT,payload TEXT)')
            db.execute('INSERT INTO reservations VALUES(?,?,?,?)',(self.item['candidate'],plan['symbol'],'CLOSED',json.dumps(self.owner)))
            db.commit()
        self.status=dict(position_risk={'ok':True},open_orders={'ok':True},open_algo_orders={'ok':True})

    def update(self,owner=None,state='CLOSED'):
        with closing(sqlite3.connect(self.ledger)) as db:
            db.execute('UPDATE reservations SET state=?,payload=?',(state,json.dumps(owner or self.owner)));db.commit()

    def call(self,positions=None,orders=None,path=None):
        return hold_transient_empty_position_read(self.path,positions or [],orders or [],self.status,
                                                 owner_ledger_path=path or self.ledger)

    def test_first_complete_empty_read_resolves_actual_closed_owner(self):
        before=hashlib.sha256(self.ledger.read_bytes()).hexdigest()
        held,rows,guard=self.call()
        self.assertFalse(held);self.assertEqual(rows,[]);self.assertFalse(guard['active'])
        self.assertEqual(guard['closed_owner_projection']['resolved'][0]['candidate_id'],self.item['candidate'])
        self.assertEqual(hashlib.sha256(self.ledger.read_bytes()).hexdigest(),before)

    def test_legacy_caller_without_ledger_keeps_previous_guard(self):
        held,rows,guard=hold_transient_empty_position_read(self.path,[],[],self.status)
        self.assertTrue(held);self.assertEqual(rows[0]['stale_empty_read_hold_count'],1)

    def test_incomplete_private_read_preserves_old_position(self):
        self.status['position_risk']['ok']=False
        held,rows,guard=self.call()
        self.assertTrue(held);self.assertEqual(guard['reason'],'private_exchange_read_incomplete')

    def test_current_open_position_never_pruned(self):
        held,rows,guard=self.call(positions=[{'symbol':'BATUSDT','positionAmt':'-540.2'}])
        self.assertFalse(held);self.assertIsNone(guard)

    def test_new_same_symbol_owner_prevents_stale_flat_inference(self):
        with closing(sqlite3.connect(self.ledger)) as db:
            db.execute('INSERT INTO reservations VALUES(?,?,?,?)',('NEXT','BATUSDT','FILLED','{}'));db.commit()
        held,rows,guard=self.call();self.assertTrue(held)
        self.assertEqual(guard['closed_owner_projection']['resolved'],[])

    def test_pending_order_for_symbol_preserves_previous_guard(self):
        held,rows,guard=self.call(orders=[{'symbol':'BATUSDT','type':'STOP_MARKET'}])
        self.assertTrue(held);self.assertEqual(guard['closed_owner_projection']['resolved'],[])

    def test_wrong_entry_identity_does_not_clear_projection(self):
        self.previous['plan_snapshot']['entry_order_id']+=1
        self.path.write_text(json.dumps({'positions':[self.previous]}))
        self.assertTrue(self.call()[0])

    def test_unconserved_closed_payload_does_not_clear(self):
        self.owner['exit_progress']['exited_quantity']='0';self.update()
        self.assertTrue(self.call()[0])

    def test_filled_owner_never_cleared_from_empty_read(self):
        self.update(state='FILLED');self.assertTrue(self.call()[0])

    def test_missing_or_corrupt_ledger_preserves_old_guard(self):
        self.assertTrue(self.call(path=Path(self.temp.name)/'missing.sqlite3')[0])
        bad=Path(self.temp.name)/'bad.sqlite3';bad.write_bytes(b'not sqlite')
        self.assertTrue(self.call(path=bad)[0])

    def test_only_verified_successor_removed_from_mixed_previous_rows(self):
        legacy=dict(self.previous,symbol='BTCUSDT',plan_snapshot={'engine':'legacy'})
        self.path.write_text(json.dumps({'positions':[self.previous,legacy]}))
        held,rows,guard=self.call()
        self.assertTrue(held);self.assertEqual([r['symbol'] for r in rows],['BTCUSDT'])
        self.assertEqual(len(guard['closed_owner_projection']['resolved']),1)

    def test_consumed_closed_payload_change_rejects_publication(self):
        _,_,guard=self.call();validate_closed_owner_projection(self.ledger,guard)
        self.owner['audit_revision']='changed';self.update()
        with self.assertRaises(SnapshotSuperseded):validate_closed_owner_projection(self.ledger,guard)

    def test_new_owner_after_read_rejects_publication(self):
        _,_,guard=self.call()
        with closing(sqlite3.connect(self.ledger)) as db:
            db.execute('INSERT INTO reservations VALUES(?,?,?,?)',('NEXT','BATUSDT','RESERVED','{}'));db.commit()
        with self.assertRaises(SnapshotSuperseded):validate_closed_owner_projection(self.ledger,guard)


if __name__=='__main__':unittest.main()

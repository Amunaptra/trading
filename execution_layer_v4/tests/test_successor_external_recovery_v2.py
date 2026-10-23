"""Real dispatcher and SQLite transaction; external evidence never permits orders."""
import json
import unittest
from unittest.mock import Mock,patch
from execution_layer_v4.tests import test_successor_dispatch_v2 as dispatch_fixtures

class ExternalRecoveryTests(unittest.TestCase):
    def case(self,side='long'):
        base=dispatch_fixtures.DispatcherTests();base.addCleanup=lambda callback:self.addCleanup(callback)
        args,ledger,row,gateway,clock,dispatcher=base.setup_case(side)
        gateway.order.update(time=clock[0]-2,updateTime=clock[0]-1)
        self.assertEqual(dispatcher.dispatch_reserved(row)['status'],'PROTECTED_OPEN')
        gateway.pos['positionAmt']='0'
        gateway.owned_exit_evidence=Mock(return_value=dict(orders=[],owned_order_ids=[]))
        gateway.emergency_close=Mock(return_value=dict(verified=False))
        def read(owner,owned):
            entry=owner['entry_order'];qty=entry['executedQty'];now=clock[0]+10
            exit_order=dict(orderId=999,clientOrderId='outside_close',symbol=owner['symbol'],
                positionSide='BOTH',side='SELL' if side=='long' else 'BUY',status='FILLED',
                reduceOnly=True,executedQty=qty,updateTime=clock[0]+1)
            trades=[dict(id=i,orderId=o['orderId'],symbol=owner['symbol'],side=o['side'],
                positionSide='BOTH',qty=qty,time=tm) for i,o,tm in
                [(1,entry,entry['updateTime']),(2,exit_order,exit_order['updateTime'])]]
            return dict(entry=entry,exit_order=exit_order,position=dict(gateway.pos),trades=trades,
                normal_orders=[],algo_orders=[],owned_exit_ids=owned,observed_at_ms=now,now_ms=now,
                window_start_ms=entry['time'],window_end_ms=now)
        gateway.external_close_evidence=Mock(side_effect=read)
        return ledger,gateway,clock,dispatcher

    def payload(self,ledger):
        with ledger._transaction() as db:
            r=db.execute('SELECT state,payload FROM reservations').fetchone()
            return r['state'],json.loads(r['payload'])

    def test_both_sides_recover_atomic_external_exclusion_without_exchange_write(self):
        for side in ['long','short']:
            ledger,g,clock,d=self.case(side)
            original=ledger.active()[0]['intent']
            with patch('execution_layer_v4.src.successor_reservations_v2.time.time',return_value=(clock[0]+10)/1000):
                out=d.recover(ledger.active()[0])
            self.assertEqual(out['classification'],'EXTERNAL_INTERVENTION')
            self.assertEqual(out['status'],'CLOSED');self.assertEqual(ledger.active(),[])
            state,payload=self.payload(ledger)
            self.assertEqual(payload['intent'],original)
            self.assertTrue(payload['execution_incident'])
            self.assertFalse(payload['external_closure']['strategy_evaluation_eligible'])
            self.assertFalse(payload['external_closure']['owned_exit'])
            self.assertEqual(g.sends,1);g.emergency_close.assert_not_called()

    def test_unavailable_external_evidence_keeps_owner_and_visible_failure(self):
        ledger,g,clock,d=self.case();g.external_close_evidence.side_effect=ValueError('fresh_read_failed')
        out=d.recover(ledger.active()[0])
        self.assertEqual(out['status'],'FILL_RECONCILIATION_OR_PROTECTION_FAILED')
        self.assertEqual(out['external_close_reconciliation']['status'],'UNPROVEN_NO_RELEASE')
        self.assertEqual(len(ledger.active()),1)
        self.assertNotIn('external_closure',self.payload(ledger)[1])
        self.assertEqual(g.sends,1)

    def test_changed_ledger_identity_cannot_be_closed_by_stale_evidence(self):
        ledger,g,clock,d=self.case()
        owner=ledger.active()[0]
        ledger.record_recovery_failure(candidate_id=owner['candidate_id'],stage='VERIFY_CONSERVED_OWNED_EXITS',reason='successor_exit_quantity_not_conserved')
        evidence=g.external_close_evidence(ledger.active()[0],[])
        with ledger._transaction() as db:db.execute("UPDATE reservations SET plan_hash='changed'")
        with patch('execution_layer_v4.src.successor_reservations_v2.time.time',return_value=(clock[0]+10)/1000),self.assertRaises(ValueError):
            ledger.save_external_closure(candidate_id=owner['candidate_id'],evidence=evidence)
        self.assertEqual(len(ledger.active()),1)

    def test_transaction_failure_cannot_release_without_exclusion(self):
        ledger,g,clock,d=self.case()
        with ledger._transaction() as db:
            db.execute("CREATE TRIGGER reject_external BEFORE UPDATE ON reservations WHEN NEW.state='CLOSED' BEGIN SELECT RAISE(ABORT,'injected'); END")
        with patch('execution_layer_v4.src.successor_reservations_v2.time.time',return_value=(clock[0]+10)/1000):out=d.recover(ledger.active()[0])
        state,payload=self.payload(ledger)
        self.assertEqual(state,'FILLED');self.assertNotIn('external_closure',payload)
        self.assertTrue(payload['execution_incident']);self.assertNotEqual(out['status'],'CLOSED')

    def test_repeat_same_closure_idempotent_different_exit_rejected(self):
        ledger,g,clock,d=self.case();owner=ledger.active()[0]
        with patch('execution_layer_v4.src.successor_reservations_v2.time.time',return_value=(clock[0]+10)/1000):d.recover(owner)
        evidence=g.external_close_evidence.call_args[0][0]
        proof=g.external_close_evidence.side_effect(evidence,[])
        self.assertFalse(ledger.save_external_closure(candidate_id=owner['candidate_id'],evidence=proof)['released'])
        proof['exit_order']['orderId']=1000
        with self.assertRaises(ValueError):ledger.save_external_closure(candidate_id=owner['candidate_id'],evidence=proof)

if __name__=='__main__':unittest.main()

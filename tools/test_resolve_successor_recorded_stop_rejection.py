import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock
from execution_layer_v4.tests import test_successor_stop_moves_v2 as fixtures
from tools.resolve_successor_recorded_stop_rejection import validate_event, find_event, repair


class RecordedRejectTests(unittest.TestCase):
    def case(self):
        helper=fixtures.StopMoveTests(); self.addCleanup(helper.doCleanups)
        ledger,identity,meta,position,request,row,client,order=helper.case()
        pending=helper.claim(ledger,identity,request,position)['pending']
        event=dict(schema_version='execution_v4_exchange_write_event_v1',source_layer='execution_layer_v4',
            producer='execution_layer_v4/src/binance_client.py',method='POST',path='/fapi/v1/algoOrder',
            created_at_ms=pending['claimed_at_ms']+1000,params=dict(pending['request'],algoType='CONDITIONAL'),
            ok=False,http_status=400,error=dict(code=-2021),response_data=None)
        client=Mock(); client.demo_get.side_effect=[dict(ok=True,data=dict(positions=[])),
            dict(ok=False,http_status=400,error=dict(code=-2013))]
        return ledger,identity,pending,event,client

    def test_recorded_direct_reject_clears_only_claim_preserves_owned_geometry(self):
        ledger,identity,pending,event,client=self.case(); before=copy.deepcopy(ledger.active()[0])
        result=repair(ledger,identity=identity,pending=pending,event=event,client=client)
        self.assertEqual(result['state'],'REJECTED'); after=ledger.active()[0]
        self.assertNotIn('pending_stop_move',after)
        for key in ('intent','binding','entry_order','verified_protection'):
            self.assertEqual(before[key],after[key])
        client.submit_algo_order.assert_not_called(); client.cancel_algo_order.assert_not_called()

    def test_foreign_geometry_time_producer_or_nondefinitive_error_cannot_authorize(self):
        for mutation in (dict(params={}),dict(created_at_ms=0),dict(producer='foreign'),
                dict(error=dict(code=-1007)),dict(response_data=dict(algoId=10)),dict(method='GET')):
            ledger,identity,pending,event,client=self.case()
            with self.assertRaises(ValueError):
                repair(ledger,identity=identity,pending=pending,event=dict(event,**mutation),client=client)
            self.assertIn('pending_stop_move',ledger.active()[0]); client.demo_get.assert_not_called()

    def test_lookup_absence_without_rejection_never_authorizes(self):
        ledger,identity,pending,event,client=self.case(); event['error']['code']=-2013
        with self.assertRaises(ValueError): repair(ledger,identity=identity,pending=pending,event=event,client=client)
        self.assertIn('pending_stop_move',ledger.active()[0])

    def test_nonflat_or_failed_account_does_not_clear(self):
        for account in (dict(ok=False),dict(ok=True,data=dict(positions=[dict(symbol='BTCUSDT',positionAmt='1')]))):
            ledger,identity,pending,event,client=self.case()
            account=copy.deepcopy(account)
            if account.get('ok'): account['data']['positions'][0]['symbol']=pending['request']['symbol']
            client.demo_get.side_effect=[account]
            with self.assertRaises(ValueError): repair(ledger,identity=identity,pending=pending,event=event,client=client)
            self.assertIn('pending_stop_move',ledger.active()[0])

    def test_lookup_success_or_transport_failure_contradicts_repair(self):
        for lookup in (dict(ok=True,data=dict(algoId=98)),dict(ok=False,http_status=None,error=dict(code='Timeout'))):
            ledger,identity,pending,event,client=self.case()
            client.demo_get.side_effect=[dict(ok=True,data=dict(positions=[])),lookup]
            with self.assertRaises(ValueError): repair(ledger,identity=identity,pending=pending,event=event,client=client)
            self.assertIn('pending_stop_move',ledger.active()[0])

    def test_exact_single_cold_record_required_duplicate_is_rejected(self):
        ledger,identity,pending,event,client=self.case()
        path=ledger.path.parent/'events.jsonl'; line=json.dumps(event)+'\n'; path.write_text(line)
        self.assertEqual(find_event(path,pending)['event'],event)
        path.write_text(line+line)
        with self.assertRaises(ValueError): find_event(path,pending)

    def test_changed_pending_identity_cannot_be_repaired(self):
        ledger,identity,pending,event,client=self.case()
        with self.assertRaises(ValueError): repair(ledger,identity=dict(identity,entry_order_id=999),
            pending=pending,event=event,client=client)
        self.assertIn('pending_stop_move',ledger.active()[0])


if __name__=='__main__': unittest.main()

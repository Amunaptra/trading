import copy
import unittest
from tools.audit_successor_latest_stops import reconcile


def fixture():
    entry=dict(orderId=1,clientOrderId='entry1',symbol='TESTUSDT',side='BUY',executedQty='2',avgPrice='100',status='FILLED',updateTime=1000)
    exit=dict(orderId=2,clientOrderId='stop1',symbol='TESTUSDT',side='SELL',executedQty='2',avgPrice='99',status='FILLED',reduceOnly=True)
    owner=dict(entry_order=entry,original_stop_price='99',status='RESERVED',
        exit_progress=dict(exit_orders=[exit],closure_ready=True),
        intent=dict(successor_signal_plan=dict(entry_reference='100')))
    row=dict(symbol='TESTUSDT',side='long',successor_candidate_id='candidate',opened_at='2026-10-12T00:00:00Z',
        closed_at='2026-10-12T00:01:00Z',realized_pnl_usdt='-2',commission_usdt='0.02',net_pnl_usdt='-2.02')
    fills=[[dict(id=1,orderId=1,symbol='TESTUSDT',side='BUY',commissionAsset='USDT',qty='2',realizedPnl='0',commission='0.01')],
           [dict(id=2,orderId=2,symbol='TESTUSDT',side='SELL',commissionAsset='USDT',qty='2',realizedPnl='-2',commission='0.01')]]
    algo=dict(actualOrderId=2,clientAlgoId='stop1',symbol='TESTUSDT',orderType='STOP_MARKET',workingType='MARK_PRICE',
        reduceOnly=True,quantity='2',triggerPrice='99',createTime=1200)
    owner['protection_history']=[copy.deepcopy(algo)]
    return row,owner,[entry,exit],fills,algo,'CLOSED'


class LatestStopTests(unittest.TestCase):
    def test_closed_ledger_not_old_payload_status(self):
        r=reconcile(*fixture())
        self.assertTrue(r['passed']);self.assertEqual(r['ledger_state'],'CLOSED')
        self.assertEqual(r['payload_status_is_legacy_metadata'],'RESERVED')
        self.assertEqual(r['net'],'-2.02');self.assertEqual(r['initial_cash_risk'],'2')
        self.assertEqual(r['entry_fill_to_stop_create_ms'],200)

    def test_wrong_child_or_trigger_rejected(self):
        for key,value in [('actualOrderId',3),('triggerPrice','98'),('quantity','1'),('workingType','CONTRACT_PRICE')]:
            args=list(copy.deepcopy(fixture()));args[4][key]=value
            self.assertFalse(reconcile(*args)['passed'])

    def test_submitted_tick_price_distinct_from_raw_plan(self):
        args=list(copy.deepcopy(fixture()));args[1]['original_stop_price']='98.999'
        r=reconcile(*args)
        self.assertTrue(r['passed']);self.assertTrue(r['normalized_stop_price_not_equal_to_raw_plan'])

    def test_fill_fee_quantity_or_identity_rejected(self):
        for key,value in [('qty','1'),('commission','0'),('orderId',5),('commissionAsset','BNB')]:
            args=list(copy.deepcopy(fixture()));args[3][1][0][key]=value
            self.assertFalse(reconcile(*args)['passed'])

    def test_exit_must_be_reduce_only_and_closed(self):
        args=list(copy.deepcopy(fixture()));args[1]['exit_progress']['exit_orders'][0]['reduceOnly']=False
        self.assertFalse(reconcile(*args)['passed'])
        args=list(copy.deepcopy(fixture()));args[5]='FILLED'
        self.assertFalse(reconcile(*args)['passed'])


if __name__=='__main__':unittest.main()

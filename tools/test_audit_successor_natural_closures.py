"""Pure reconciliation regression: false matches must never become PASS."""
from copy import deepcopy
import unittest

from tools.audit_successor_natural_closures import compare


def fixture():
    entry=dict(orderId=10,symbol='ETHUSDT',side='BUY',clientOrderId='entry',executedQty='2',status='FILLED')
    exits=[dict(orderId=i,symbol='ETHUSDT',side='SELL',clientOrderId='exit'+str(i),executedQty='1',status='FILLED') for i in (11,12)]
    owner=dict(entry_order=entry,exit_orders=exits,exit_progress=dict(closure_ready=True,remaining_quantity='0'))
    row=dict(symbol='ETHUSDT',successor_candidate_id='candidate',plan_hash='plan',outcome='tp1',side='long',
             realized_pnl_usdt='2',commission_usdt='0.3',net_pnl_usdt='1.7',
             closed_at='2026-10-08T20:00:00+00:00',db_materialized_at='2026-10-08T20:00:20+00:00')
    trades=[dict(id=i,orderId=o['orderId'],symbol='ETHUSDT',positionSide='BOTH',side=o['side'],
                 qty=o['executedQty'],realizedPnl='0' if i==0 else '1',commission='0.1',commissionAsset='USDT')
            for i,o in enumerate([entry]+exits)]
    return row,owner,{o['orderId']:deepcopy(o) for o in [entry]+exits},trades,[deepcopy(row)]


class NaturalClosureAuditTests(unittest.TestCase):
    def test_two_owned_exit_fills_aggregate_correctly(self):
        result=compare(*fixture())
        self.assertTrue(result['passed']);self.assertEqual(result['closed_to_db_seconds'],20)
        self.assertEqual(result['exact_fill_count'],3)

    def test_unrelated_order_fills_cannot_contaminate_pnl(self):
        args=fixture();args[3].append(dict(orderId=999))
        self.assertTrue(compare(*args)['passed'])

    def test_missing_partial_exit_is_not_full_close(self):
        args=fixture();args[3].pop()
        self.assertIn('fill_quantity_not_fully_observed',compare(*args)['errors'])

    def test_duplicate_trade_ids_rejected_not_double_counted(self):
        args=fixture();args[3].append(deepcopy(args[3][0]))
        self.assertIn('duplicate_exchange_trade_id',compare(*args)['errors'])

    def test_foreign_symbol_side_or_position_identity_rejected(self):
        for change in (dict(symbol='BTCUSDT'),dict(side='BUY'),dict(positionSide='LONG')):
            args=fixture();args[3][1].update(change)
            self.assertFalse(compare(*args)['passed'])

    def test_non_usdt_commission_not_assumed_equal(self):
        args=fixture();args[3][1]['commissionAsset']='BNB'
        self.assertIn('non_usdt_commission_requires_conversion',compare(*args)['errors'])

    def test_stale_or_duplicate_ui_row_is_not_parity(self):
        for duplicate in (False,True):
            args=fixture()
            if duplicate:args[4].append(deepcopy(args[4][0]))
            else:args[4][0]['net_pnl_usdt']='999'
            self.assertFalse(compare(*args)['passed'])

    def test_remaining_quantity_or_wrong_exchange_client_rejected(self):
        args=fixture();args[1]['exit_progress']['remaining_quantity']='1'
        self.assertFalse(compare(*args)['passed'])
        args=fixture();args[2][11]['clientOrderId']='foreign'
        self.assertIn('exact_owned_order_mismatch',compare(*args)['errors'])


if __name__=='__main__':
    unittest.main()

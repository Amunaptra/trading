"""Mixed zero/nonzero PnL execution fills are still real exit quantity."""
from decimal import Decimal
import unittest
from unittest.mock import Mock,patch
from execution_layer_v4 import sync_closed_trades_once as s


class ZeroPnlExitTests(unittest.TestCase):
    def project(self,side='short',partial=False,all_zero=False):
        entry_side,exit_side=('SELL','BUY') if side=='short' else ('BUY','SELL')
        intent=dict(symbol='SOLUSDT',side=side,engine='cpc_successor_entry_v2',
            plan_hash='a'*64,created_at='2026-10-08T08:00:00+00:00',
            source_plan=dict(symbol='SOLUSDT',side=side,engine='cpc_successor_entry_v2',
                entry='100',original_entry='100',stop='101' if side=='short' else '99',
                tp1='98' if side=='short' else '102'))
        trades=[dict(side=entry_side,price='100',qty='.86',commission='.04',realizedPnl='0',
                     time=1791446407290,orderId=1)]
        for qty,pnl in (('.11','0' if all_zero else '.0011'),('.05','0' if all_zero else '.0005')):
            trades.append(dict(side=exit_side,price='100',qty=qty,commission='.002',
                realizedPnl=pnl,time=1791446424179,orderId=2))
        if not partial:trades.append(dict(side=exit_side,price='100',qty='.70',commission='.032',
            realizedPnl='0',time=1791446424179,orderId=2))
        client=Mock();client.user_trades.return_value=dict(ok=True,data=trades)
        client.all_algo_orders.return_value=dict(ok=True,data=[])
        client.signed_get.return_value=dict(ok=True,data=dict(orderId=2,type='MARKET',
            status='FILLED',clientOrderId='sv2exit_fixture',reduceOnly=True))
        with patch.object(s,'load_shadow_research_index',side_effect=AssertionError('no cold history')):
            return s._project_closed_intents({},[intent],{},[0],float('inf'),client,set(),True)

    def test_short_mixed_exit_quantity_and_all_commission_preserved(self):
        rows=self.project();self.assertEqual(len(rows),1)
        self.assertEqual(Decimal(str(rows[0]['commission_usdt'])),Decimal('.076'))
        self.assertEqual(Decimal(str(rows[0]['realized_pnl_usdt'])),Decimal('.0016'))

    def test_long_mixed_zero_pnl_exit_is_a_full_close(self):
        self.assertEqual(len(self.project(side='long')),1)

    def test_partial_exit_stays_open(self):
        self.assertEqual(self.project(partial=True),[])

    def test_all_zero_pnl_still_closes_and_pays_commission(self):
        rows=self.project(all_zero=True);self.assertEqual(len(rows),1)
        self.assertEqual(Decimal(str(rows[0]['realized_pnl_usdt'])),0)
        self.assertEqual(Decimal(str(rows[0]['commission_usdt'])),Decimal('.076'))


if __name__=='__main__':unittest.main()

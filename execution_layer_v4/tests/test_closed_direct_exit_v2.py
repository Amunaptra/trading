"""Exact normal-exit optimization must preserve canonical attribution."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from execution_layer_v4 import sync_closed_trades_once as m
from execution_layer_v4.tests import test_closed_parallel_reads as fixtures


class DirectExitTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.intent=fixtures.intents(1)[0]
        self.intent.update(entry_order_id=1)
        self.intent['source_plan']['candidate_id']='candidate'
        self.order=dict(symbol='C0USDT',orderId=2,clientOrderId='sv2exit_1',
            type='MARKET',origType='MARKET',status='FILLED',reduceOnly=True,
            positionSide='BOTH',side='SELL',executedQty='1')
        self.path=self.root/'successor_reservations_v2.sqlite3'
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('CREATE TABLE reservations(candidate TEXT PRIMARY KEY,state TEXT,plan_hash TEXT,payload TEXT)')
            db.execute('INSERT INTO reservations VALUES (?,?,?,?)',('candidate','CLOSED',self.intent['plan_hash'],
                json.dumps(dict(entry_order={'orderId':1},exit_order=self.order))))

    def test_exact_closed_direct_exit_hint_is_read_only(self):
        before=self.path.read_bytes()
        self.assertEqual(m.direct_exit_hint(self.root,self.intent,2),self.order)
        self.assertEqual(self.path.read_bytes(),before)

    def test_wrong_candidate_plan_entry_or_final_exit_has_no_hint(self):
        for change in ({'plan_hash':'wrong'},{'entry_order_id':9},{'engine':'legacy'}):
            intent=dict(self.intent,**change)
            self.assertIsNone(m.direct_exit_hint(self.root,intent,2))
        self.assertIsNone(m.direct_exit_hint(self.root,self.intent,3))
        self.assertIsNone(m.direct_exit_hint(self.root/'missing',self.intent,2))

    def test_active_or_algo_exit_is_not_a_direct_hint(self):
        for state, order in [('FILLED',self.order),('CLOSED',dict(self.order,clientOrderId='sv2tp_fixture')),
                             ('CLOSED',dict(self.order,origType='TAKE_PROFIT_MARKET'))]:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute('UPDATE reservations SET state=?,payload=?',(state,json.dumps(dict(entry_order={'orderId':1},exit_order=order))))
            self.assertIsNone(m.direct_exit_hint(self.root,self.intent,2))

    def test_fresh_order_must_match_identity_side_full_quantity_and_reduce_only(self):
        self.assertTrue(m.verified_direct_exit(self.order,self.order,'C0USDT','long',2,m.dec(1)))
        for field,value in [('symbol','OTHER'),('orderId',3),('clientOrderId','external'),
                            ('side','BUY'),('executedQty','.5'),('reduceOnly',False),
                            ('status','NEW'),('type','LIMIT'),('origType','STOP_MARKET'),
                            ('positionSide','LONG')]:
            with self.subTest(field=field):
                self.assertFalse(m.verified_direct_exit(dict(self.order,**{field:value}),self.order,'C0USDT','long',2,m.dec(1)))

    def run_projection(self, hint, order=None):
        client=fixtures.ReadClient()
        client.signed_get=lambda path,params: (client.calls.append(('order',params['symbol'])) or dict(ok=True,data=deepcopy(order or self.order)))
        with patch.object(m,'direct_exit_hint',return_value=hint):
            rows,metrics=fixtures.ClosedParallelTests().run_projection(client,records=[self.intent],workers=1)
        return rows,metrics,client.calls

    def test_missing_general_exit_is_recovered_from_exact_authenticated_fills(self):
        client=fixtures.ReadClient();client.open_symbols.add('C0USDT')
        fill=dict(id=8,orderId=2,symbol='C0USDT',side='SELL',qty='1',price='105',
            realizedPnl='5',commission='.04',commissionAsset='USDT',time=1791280900000)
        def read(path,params):
            client.calls.append((path,params['symbol']))
            return dict(ok=True,data=[fill] if path=='/fapi/v1/userTrades' else self.order)
        client.signed_get=read
        with patch.object(m,'direct_exit_hint',return_value=self.order):
            rows,metrics=fixtures.ClosedParallelTests().run_projection(client,records=[self.intent],workers=1)
        self.assertEqual(len(rows),1)
        self.assertEqual(m.dec(rows[0]['realized_pnl_usdt']),m.dec(5))
        self.assertEqual(m.dec(rows[0]['commission_usdt']),m.dec('.08'))
        self.assertEqual(sum(path=='/fapi/v1/userTrades' for path,_ in client.calls),1)
        self.assertEqual(metrics['read_failures'],[])

    def test_open_owner_does_not_fetch_exact_exit_or_fabricate_close(self):
        client=fixtures.ReadClient();client.open_symbols.add('C0USDT')
        with patch.object(m,'direct_exit_hint',return_value=None):
            rows,_=fixtures.ClosedParallelTests().run_projection(client,records=[self.intent],workers=1)
        self.assertEqual(rows,[])
        self.assertEqual(client.calls,[('trades','C0USDT')])

    def test_exact_direct_exit_skips_history_with_identical_full_financial_row(self):
        baseline,_,oldcalls=self.run_projection(None)
        actual,metrics,calls=self.run_projection(self.order)
        self.assertEqual(actual,baseline)
        self.assertIn(('algos','C0USDT'),oldcalls)
        self.assertNotIn(('algos','C0USDT'),calls)
        self.assertEqual(metrics['get_calls'],2)

    def test_failed_identity_keeps_algo_fallback_and_does_not_repeat_order_read(self):
        _,_,calls=self.run_projection(self.order,dict(self.order,reduceOnly=False))
        self.assertIn(('algos','C0USDT'),calls)
        self.assertEqual(calls.count(('order','C0USDT')),1)


if __name__=='__main__':unittest.main()

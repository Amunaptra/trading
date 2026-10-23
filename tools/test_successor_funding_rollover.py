import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch,Mock
from tools.successor_funding_history import FundingHistory
from tools.successor_funding_rollover import reconcile_history
from tools.reconcile_successor_funding import collect
from execution_layer_v4.src.successor_funding_projection import index_receipt,project,display_evidence


class FundingRolloverTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.d=self.root/'research_lab/runtime/successor_funding';self.d.mkdir(parents=True)
        self.h=FundingHistory(self.d/'successor_funding_history.sqlite3');self.addCleanup(self.h.close)
        self.now=31*86400000

    def owner(self,cid='old',start=10,end=30):
        return dict(candidate_id=cid,symbol='ETHUSDT',start_ms=start,end_ms=end,state='CLOSED',
                    plan_hash='exact',entry_quantity='1')

    def event(self,stamp=20):
        return dict(tranId=1608491304436861060,time=stamp,symbol='ETHUSDT',
                    incomeType='FUNDING_FEE',asset='USDT',income='0.1')

    def report(self,owners):
        r=reconcile_history(self.h,owners,start_ms=self.now-1000,end_ms=self.now,recent_incomes=[])
        r['environment']='binance_futures_demo'
        return r

    def test_old_complete_interval_survives_rolling_window(self):
        self.h.commit([self.event()],start_ms=10,end_ms=40,observed_ms=40,
                      complete=True,source_sha256='a'*64)
        r=self.report([self.owner()]);owner=r['owners'][0]
        self.assertEqual(owner['status'],'CLOSED_HISTORICAL_RECONCILED')
        self.assertEqual(owner['funding_cash_flow_usdt'],'0.1')
        self.assertEqual(owner['coverage_evidence']['evidence_origin_ms'],40)
        index_receipt(r,self.now)

    def test_missing_history_is_not_zero_and_does_not_block_new_owner(self):
        self.h.commit([],start_ms=self.now-1000,end_ms=self.now,observed_ms=self.now,
                      complete=True,source_sha256='a'*64)
        r=self.report([self.owner(),self.owner('new',self.now-900,self.now-1)])
        self.assertEqual(r['owners'][0]['status'],'MISSING_HISTORY_COVERAGE')
        self.assertIsNone(r['owners'][0]['funding_cash_flow_usdt'])
        self.assertEqual(r['owners'][1]['status'],'CLOSED_RECONCILED')
        index_receipt(r,self.now)

    def test_changed_owner_interval_requires_new_coverage(self):
        self.h.commit([],start_ms=10,end_ms=30,observed_ms=40,
                      complete=True,source_sha256='a'*64)
        self.assertEqual(self.report([self.owner(end=31)])['owners'][0]['status'],'MISSING_HISTORY_COVERAGE')

    def test_historical_owner_overlap_stays_ambiguous(self):
        self.h.commit([self.event()],start_ms=10,end_ms=40,observed_ms=40,
                      complete=True,source_sha256='a'*64)
        r=self.report([self.owner(),self.owner('other')])
        self.assertTrue(all(o['status']=='AMBIGUOUS' for o in r['owners']))

    def test_projection_keeps_origin_separate_from_publication_and_net_unchanged(self):
        self.h.commit([self.event()],start_ms=10,end_ms=40,observed_ms=40,
                      complete=True,source_sha256='a'*64)
        r=self.report([self.owner()]);index,asof=index_receipt(r,self.now)
        row=dict(status='closed',symbol='ETHUSDT',successor_candidate_id='old',plan_hash='exact',qty='1',
                 opened_at='1970-01-01T00:00:00.010+00:00',closed_at='1970-01-01T00:00:00.030+00:00',
                 net_pnl_usdt='2')
        value=project(row,index,asof)
        self.assertEqual(value['net_pnl_usdt'],'2')
        self.assertEqual(value['funding_reconciliation']['status'],'RECONCILED_HISTORICAL')
        self.assertEqual(value['funding_reconciliation']['evidence_origin_ms'],40)
        self.assertIsNotNone(display_evidence(value,self.now))
        self.assertIsNone(display_evidence(value,self.now+900001))
        r['owners'][0]['coverage_evidence']['start_ms']=11
        with self.assertRaises(ValueError):index_receipt(r,self.now)

    def install_owner_fixture(self):
        config=self.root/'execution_layer_v4/config';config.mkdir(parents=True)
        (config/'settings.json').write_text(json.dumps(dict(environment='binance_futures_demo',
            base_url='https://demo-fapi.binance.com')))
        runtime=self.root/'execution_layer_v4/runtime';runtime.mkdir(parents=True)
        p=dict(entry_order=dict(symbol='ETHUSDT',orderId=1,executedQty='1',time=10,side='BUY'),
            intent=dict(entry_order_id=1,symbol='ETHUSDT',side='long',plan_hash='exact'),
            exit_order=dict(symbol='ETHUSDT',orderId=2,executedQty='1',status='FILLED',
                            reduceOnly=True,updateTime=30,side='SELL'))
        with closing(sqlite3.connect(runtime/'successor_reservations_v2.sqlite3')) as db:
            db.execute('CREATE TABLE reservations(candidate TEXT,symbol TEXT,state TEXT,payload TEXT)')
            db.execute('INSERT INTO reservations VALUES (?,?,?,?)',('old','ETHUSDT','CLOSED',json.dumps(p)))
            db.commit()
        (self.root/'research_lab/reports').mkdir()

    def test_collector_more_than_thirty_days_uses_history_and_bounded_get(self):
        self.install_owner_fixture()
        self.h.commit([self.event()],start_ms=10,end_ms=40,observed_ms=40,
                      complete=True,source_sha256='a'*64)
        client=Mock();client.signed_get.return_value=dict(ok=True,data=[])
        with patch('execution_layer_v4.src.binance_client.BinanceClient',return_value=client),patch(
                'tools.reconcile_successor_funding.time.time',return_value=self.now/1000):
            path,r=collect(self.root)
        self.assertTrue(path.exists());self.assertEqual(r['owners'][0]['status'],'CLOSED_HISTORICAL_RECONCILED')
        params=client.signed_get.call_args.args[1]
        self.assertEqual(params['page'],1)
        self.assertLessEqual(params['endTime']-params['startTime'],30*86400000)
        self.assertEqual(r['exchange_writes'],0);self.assertEqual(r['ledger_writes'],0)
        index_receipt(r,self.now)

    def test_lost_journal_with_v2_cache_requires_restore(self):
        self.install_owner_fixture()
        (self.d/'latest.json').write_text(json.dumps(dict(schema_version='successor_demo_income_reconciliation_v2')))
        client=Mock()
        with patch('execution_layer_v4.src.binance_client.BinanceClient',return_value=client),patch(
                'tools.reconcile_successor_funding.time.time',return_value=self.now/1000):
            with self.assertRaisesRegex(ValueError,'journal_restore_required'):collect(self.root)
        client.signed_get.assert_not_called()


if __name__=='__main__':unittest.main()

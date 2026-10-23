import copy
import unittest
from execution_layer_v4.src.successor_funding_projection import index_receipt,project,timestamp,display_evidence,load_snapshot


class FundingProjectionTests(unittest.TestCase):
    def test_terminal_update_exact_clock_not_tolerance(self):
        row,r,now=self.fixture();owner=r['owners'][0]
        owner.update(entry_update_ms=owner['start_ms']+3,entry_order_id=1,entry_order_status='FILLED')
        row['opened_at']='2026-10-09T08:00:00.003000+00:00'
        index,asof=index_receipt(r,now);out=project(row,index,asof)
        self.assertEqual(out['funding_reconciliation']['entry_time_join_basis'],'ORDER_TERMINAL_UPDATE_TIME_EXACT')
        self.assertEqual(out['opened_at'],row['opened_at'])
        for value in ('2026-10-09T08:00:00.002000+00:00','2026-10-09T08:00:00.004000+00:00'):
            bad=dict(row,opened_at=value);self.assertEqual(project(bad,index,asof),bad)

    def test_invalid_update_identity_and_nonterminal_status_rejected(self):
        for change in (dict(entry_update_ms=True),dict(entry_update_ms=0),dict(entry_order_id=True),
                       dict(entry_order_status='NEW')):
            row,r,now=self.fixture();owner=r['owners'][0]
            owner.update(entry_update_ms=owner['start_ms']+3,entry_order_id=1,entry_order_status='FILLED')
            owner.update(change)
            with self.assertRaises(ValueError):index_receipt(r,now)

    def test_expired_partial_entry_has_exact_time_but_no_quantity_relaxation(self):
        row,r,now=self.fixture();owner=r['owners'][0]
        owner.update(entry_update_ms=owner['start_ms']+3,entry_order_id=1,entry_order_status='EXPIRED')
        row['opened_at']='2026-10-09T08:00:00.003000+00:00'
        index,asof=index_receipt(r,now)
        self.assertIn('funding_reconciliation',project(row,index,asof))
        bad=dict(row,qty='0.040');self.assertEqual(project(bad,index,asof),bad)

    def fixture(self):
        start=timestamp('2026-10-09T08:00:00Z');end=start+60000;asof=end+1000
        row=dict(id='x',successor_candidate_id='c',symbol='ETHUSDT',plan_hash='exact',qty='0.039',
                 status='closed',opened_at='2026-10-09T08:00:00Z',closed_at='2026-10-09T08:01:00Z',net_pnl_usdt='2')
        owner=dict(candidate_id='c',symbol='ETHUSDT',plan_hash='exact',entry_quantity='0.039',
                   start_ms=start,end_ms=end,status='CLOSED_RECONCILED',state='CLOSED',
                   funding_cash_flow_usdt='-0.1',funding_fee_usdt='0.1',
                   transactions=[dict(tran_id='1608491305275721250',symbol='ETHUSDT',time_ms=start+1,income_usdt='-0.1')])
        receipt=dict(schema_version='successor_demo_income_reconciliation_v1',environment='binance_futures_demo',
                     query_complete=True,exchange_writes=0,ledger_writes=0,closed_pnl_changed=False,
                     window_start_ms=start,window_end_ms=asof,owners=[owner])
        return row,receipt,asof

    def test_exact_debit_projection_preserves_row_and_large_id(self):
        row,receipt,now=self.fixture();index,asof=index_receipt(receipt,now)
        out=project(row,index,asof)
        self.assertNotIn('funding_reconciliation',row)
        for key,value in row.items():self.assertEqual(out[key],value)
        self.assertEqual(out['funding_reconciliation']['net_including_funding_asof_usdt'],'1.9')
        self.assertEqual(out['funding_reconciliation']['transaction_ids'],['1608491305275721250'])
        self.assertFalse(out['funding_reconciliation']['final_settlement'])

    def test_credit_and_complete_empty_zero(self):
        for cash in ('0.2','0'):
            row,r,now=self.fixture();o=r['owners'][0]
            o.update(funding_cash_flow_usdt=cash,funding_fee_usdt=str(-float(cash)))
            o['transactions']=[] if cash=='0' else [dict(o['transactions'][0],income_usdt=cash)]
            index,asof=index_receipt(r,now)
            self.assertEqual(project(row,index,asof)['funding_reconciliation']['funding_cash_flow_usdt'],cash)

    def test_foreign_identity_time_quantity_never_joins(self):
        row,r,now=self.fixture();index,asof=index_receipt(r,now)
        for key,value in dict(successor_candidate_id='other',symbol='SOLUSDT',plan_hash='other',qty='1',
                              opened_at='bad',closed_at='bad',status='open').items():
            bad=dict(row,**{key:value});self.assertEqual(project(bad,index,asof),bad)

    def test_stale_future_partial_or_wrong_environment_rejected(self):
        row,r,now=self.fixture()
        for when in (now+900001,now-1):
            with self.assertRaises(ValueError):index_receipt(r,when)
        for change in (dict(query_complete=False),dict(environment='prod'),dict(exchange_writes=1),dict(closed_pnl_changed=True)):
            with self.assertRaises(ValueError):index_receipt(dict(r,**change),now)

    def test_duplicate_income_wrong_sign_or_nonfinite_rejected(self):
        row,r,now=self.fixture()
        for change in ('duplicate','sign','nan','foreign'):
            bad=copy.deepcopy(r);o=bad['owners'][0]
            if change=='duplicate':o['transactions']*=2
            if change=='sign':o['funding_fee_usdt']='-0.1'
            if change=='nan':o['funding_cash_flow_usdt']='NaN'
            if change=='foreign':o['transactions'][0]['symbol']='SOLUSDT'
            with self.assertRaises(ValueError):index_receipt(bad,now)

    def test_ambiguous_open_owner_not_projected(self):
        row,r,now=self.fixture()
        for status in ('AMBIGUOUS','INCOMPLETE_QUERY','OPEN_ACCRUAL_ONLY'):
            r['owners'][0]['status']=status;index,asof=index_receipt(r,now)
            self.assertEqual(project(row,index,asof),row)

    def test_display_revalidates_expiry_and_arithmetic(self):
        row,r,now=self.fixture();index,asof=index_receipt(r,now);out=project(row,index,asof)
        self.assertIsNotNone(display_evidence(out,now))
        self.assertIsNone(display_evidence(out,now+900001))
        bad=copy.deepcopy(out);bad['funding_reconciliation']['net_including_funding_asof_usdt']='999'
        self.assertIsNone(display_evidence(bad,now))

    def test_snapshot_missing_corrupt_stale_are_visible_not_zero(self):
        import tempfile,json
        from pathlib import Path
        row,r,now=self.fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'research_lab/runtime/successor_funding/latest.json'
            self.assertEqual(load_snapshot(root,now)[2],'ABSENT')
            p.parent.mkdir(parents=True);p.write_text('{')
            self.assertEqual(load_snapshot(root,now)[2],'STALE_OR_INVALID_NOT_APPLIED')
            p.write_text(json.dumps(r));self.assertEqual(load_snapshot(root,now)[2],'VALIDATED_AS_OF')
            self.assertEqual(load_snapshot(root,now+900001)[2],'STALE_OR_INVALID_NOT_APPLIED')

import copy
from contextlib import closing,redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from tools.successor_prospective_accounting_20261018 import evaluate


class ProspectiveAccountingTest(unittest.TestCase):
    def setUp(self):
        root=Path(os.environ.get('GRAVITY_EVIDENCE_ROOT',Path(__file__).resolve().parents[1]))
        self.capture=json.loads((root/'data_lake/research/successor_post_clock_delta_20261018_v1/capture.json').read_text())
        # A fixed historical fixture tests accounting, not the prospective edge.
        self.seal=dict(entry_window_start='2026-10-17T00:00:00+00:00',entry_window_end_exclusive='2026-10-18T00:00:00+00:00',reporting_cutoff='2026-10-19T00:00:00+00:00')

    def test_full_cohort_does_not_drop_open_excluded_or_unsent(self):
        r=evaluate(self.capture,self.seal)
        self.assertEqual(r['actual_entry_count'],15)
        self.assertEqual(r['unresolved_entry_count'],2)
        self.assertEqual(r['classification_counts']['KNOWN_UNSENT_EXPIRY'],1)
        self.assertEqual(r['realized_closed_subtotal']['realized_net_subtotal_excluding_funding'],'5.80128293')
        self.assertEqual(r['excluded_or_unknown_eligibility_diagnostic']['realized_net_subtotal_excluding_funding'],'2.38447279')
        self.assertIsNone(r['complete_ledger_entry_cohort_cash_excluding_funding'])

    def test_before_window_not_zero_or_historical_pnl(self):
        self.seal.update(entry_window_start='2026-10-18T00:00:00+00:00',entry_window_end_exclusive='2026-10-25T00:00:00+00:00',reporting_cutoff='2026-10-26T00:00:00+00:00')
        r=evaluate(self.capture,self.seal)
        self.assertEqual(r['phase'],'BEFORE_WINDOW');self.assertIsNone(r['financial_summary'])

    def test_entry_clock_not_source_or_exit_clock(self):
        selected=next(r for r in self.capture['owners'] if r['state']=='CLOSED')
        selected['owner']['signal_plan']['close_time']=0
        selected['owner']['binding']['prepared_at_ms']=0
        r=evaluate(self.capture,self.seal)
        row=next(r for r in r['records'] if r['candidate']==selected['candidate'])
        self.assertTrue(row['entry_in_window']);self.assertFalse(row['source_in_window'])

    def test_bad_cash_stays_unknown_in_denominator(self):
        selected=next(r for r in self.capture['owners'] if r['state']=='CLOSED')
        selected['canonical']['net_pnl_usdt']='999'
        r=evaluate(self.capture,self.seal)
        self.assertEqual(r['actual_entry_count'],15);self.assertEqual(r['unresolved_entry_count'],3)
        self.assertEqual(r['classification_counts']['CLOSED_CASH_UNKNOWN'],1)

    def test_later_actual_close_is_right_censored_at_cutoff(self):
        selected=next(r for r in self.capture['owners'] if r['state']=='CLOSED')
        exits=selected['owner'].get('exit_orders') or [selected['owner']['exit_order']]
        exits[0]['time']=1792454400001
        r=evaluate(self.capture,self.seal)
        self.assertEqual(r['classification_counts']['CENSORED_AT_REPORTING_CUTOFF'],1)
        self.assertIsNone(next(r for r in r['records'] if r['candidate']==selected['candidate'])['cash'])

    def test_policy_drift_cannot_complete_final_accounting(self):
        self.capture['owners']=[r for r in self.capture['owners'] if r['state']=='CLOSED']
        self.capture['all_reservation_rows_read']=True;self.capture['observed_at_ms']=1792454400010
        self.capture['attempts']=[r['attempt'] for r in self.capture['owners'] if r.get('attempt')]
        self.capture['all_attempt_rows_read']=True
        complete=evaluate(self.capture,self.seal)
        self.assertEqual(complete['complete_ledger_entry_cohort_cash_excluding_funding'],'5.80128293')
        self.assertIsNone(evaluate(self.capture,self.seal,policy_drift=['source_changed'])['complete_ledger_entry_cohort_cash_excluding_funding'])

    def test_funding_after_cutoff_not_falsely_final(self):
        selected=next(r for r in self.capture['owners'] if r['state']=='CLOSED')
        selected['canonical']['funding_reconciliation']=dict(status='RECONCILED_AS_OF',asof_ms=1792454400001,funding_cash_flow_usdt='100',final_settlement=True)
        r=evaluate(self.capture,self.seal)
        self.assertIn(selected['candidate'],r['funding_unavailable_or_after_cutoff'])
        self.assertFalse(r['funding_final_for_all_reconciled'])

    def test_duplicate_owner_rejected(self):
        self.capture['owners'].append(copy.deepcopy(self.capture['owners'][0]))
        with self.assertRaisesRegex(ValueError,'duplicate'):evaluate(self.capture,self.seal)

    def test_manual_exit_cash_retained_not_silently_cleaned(self):
        selected=next(r for r in self.capture['owners'] if r['state']=='CLOSED')
        exits=selected['owner'].get('exit_orders') or [selected['owner']['exit_order']]
        exits[0]['clientOrderId']='manual_exit_example'
        r=evaluate(self.capture,self.seal)
        row=next(r for r in r['records'] if r['candidate']==selected['candidate'])
        self.assertEqual(row['classification'],'CLOSED_CASH_RECONCILED')
        self.assertFalse(row['cash']['all_exits_match_recorded_protection'])
        self.assertEqual(r['realized_closed_subtotal']['realized_net_subtotal_excluding_funding'],'5.80128293')

    def test_upper_boundary_entry_not_in_primary_cash_cohort(self):
        selected=next(r for r in self.capture['owners'] if r['state']=='CLOSED')
        selected['owner']['entry_order']['time']=1792281600000
        r=evaluate(self.capture,self.seal)
        row=next(r for r in r['records'] if r['candidate']==selected['candidate'])
        self.assertEqual(row['classification'],'ENTRY_OUTSIDE_WINDOW')
        self.assertEqual(r['actual_entry_count'],14)

    def test_orphan_attempt_does_not_become_zero_or_proven_lost_trade(self):
        self.capture['attempts']=[dict(candidate_id='ORPHAN',status='OUTCOME_UNKNOWN',entry_order_id=123,
                                     preparation_trace=dict(started_at_ms=1792236000000),finished_at_ms=1792236001000)]
        self.capture['all_attempt_rows_read']=True
        r=evaluate(self.capture,self.seal)
        self.assertEqual(r['orphan_attempt_entry_membership_unknown'],['ORPHAN'])
        self.assertEqual(r['actual_entry_count'],15)
        self.assertFalse(r['cross_database_atomic_snapshot'])

    def test_attempt_finished_time_not_silently_entry_or_start_time(self):
        self.capture['attempts']=[dict(candidate_id='NO_START',status='REJECTED',finished_at_ms=1792236001000)]
        r=evaluate(self.capture,self.seal)
        self.assertEqual(r['attempt_start_count'],0);self.assertEqual(r['attempt_membership_unknown_count'],1)

    def test_actual_sqlite_reader_branch_uses_only_readonly_existing_data(self):
        import tools.read_successor_prospective_evidence_20261018 as reader
        with tempfile.TemporaryDirectory(prefix='successor-accounting-test-') as tmp:
            root=Path(tmp);runtime=root/'execution_layer_v4/runtime';runtime.mkdir(parents=True)
            config=root/'execution_layer_v4/config';config.mkdir(parents=True)
            (config/'successor_evaluation_v2.json').write_text('{}')
            for table,filename in [('reservations','successor_reservations_v2.sqlite3'),('attempts','successor_attempts_v2.sqlite3')]:
                with closing(sqlite3.connect(runtime/filename)) as db:
                    if table=='reservations':
                        db.execute('CREATE TABLE reservations(candidate TEXT,state TEXT,payload TEXT)')
                        db.executemany('INSERT INTO reservations VALUES(?,?,?)',[(r['candidate'],r['state'],json.dumps(r['owner'])) for r in self.capture['owners']])
                    else:
                        db.execute('CREATE TABLE attempts(candidate TEXT,payload TEXT)')
                        db.executemany('INSERT INTO attempts VALUES(?,?)',[(r['candidate'],json.dumps(r['attempt'])) for r in self.capture['owners'] if r.get('attempt')])
                    db.commit()
            model=root/'research_lab/reports/v4_closed_trades_db_read_model.json';model.parent.mkdir(parents=True)
            model.write_text(json.dumps(dict(parity={'ok':True},updated_at='fixture',closed_trades=[r['canonical'] for r in self.capture['owners'] if r['canonical']])))
            now=self.capture['observed_at_ms']
            (runtime/'successor_demo_consumer_v2.json').write_text(json.dumps(dict(generated_at_ms=now-100,state='ACTIVE_DEMO',orders_enabled=True,counters={'started_at_ms':1})))
            seal=dict(self.seal,source_financial_pins={},evaluation_policy_sha256=hashlib.sha256(b'{}').hexdigest())
            raw=json.dumps(seal).encode();seal_dir=root/'data_lake/research/successor_prospective_evidence_20261018_v1';seal_dir.mkdir(parents=True)
            (seal_dir/'seal_v1.json').write_bytes(raw)
            output_dir=root/'cold-output';output=output_dir/'result.json'
            protected=[runtime/'successor_reservations_v2.sqlite3',runtime/'successor_attempts_v2.sqlite3',model]
            before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
            with patch.multiple(reader,ROOT=root,STAGE=output_dir,SEAL_PIN=hashlib.sha256(raw).hexdigest()),patch('sys.argv',['reader','--output',str(output)]),patch.object(reader.time,'time',return_value=now/1000),redirect_stdout(io.StringIO()):
                reader.main()
            result=json.loads(output.read_text())
            self.assertEqual(result['reads']['ledger_rows'],16)
            self.assertTrue(result['attempt_ledger_complete_read'])
            self.assertEqual(result['realized_closed_subtotal']['realized_net_subtotal_excluding_funding'],'5.80128293')
            self.assertEqual({p:hashlib.sha256(p.read_bytes()).hexdigest() for p in protected},before)
            self.assertEqual(result['exchange_requests'],0)


if __name__=='__main__':unittest.main()

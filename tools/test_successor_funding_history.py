import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
from tools.successor_funding_history import FundingHistory,seed_receipt


class FundingHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'successor_funding_history.sqlite3'
        self.h=FundingHistory(self.path)

    def tearDown(self):
        self.h.close();self.tmp.cleanup()

    def event(self, identity=1608491304436861060, stamp=20, income='0.1'):
        return dict(tranId=identity,time=stamp,income=income,symbol='ETHUSDT',
                    asset='USDT',incomeType='FUNDING_FEE')

    def commit(self, rows, start=10, end=30, observed=40, **kwargs):
        return self.h.commit(rows,start_ms=start,end_ms=end,observed_ms=observed,
                             complete=True,source_sha256='a'*64,**kwargs)

    def test_dedicated_database_only(self):
        with self.assertRaises(ValueError):FundingHistory(self.path.with_name('successor_reservations_v2.sqlite3'))

    def test_empty_complete_interval_is_evidence_not_missing(self):
        self.commit([])
        self.assertEqual(self.h.interval(10,30)['transactions'],[])
        self.assertEqual(self.h.interval(10,30)['status'],'VERIFIED_HISTORICAL_INTERVAL')
        self.assertFalse(self.h.interval(10,30)['final_settlement'])

    def test_gap_is_unknown_not_zero(self):
        self.commit([],end=20);self.commit([],start=22,end=30)
        result=self.h.interval(10,30)
        self.assertEqual(result['status'],'MISSING_COVERAGE')
        self.assertIsNone(result['funding_cash_flow_usdt'])

    def test_adjacent_intervals_and_true_historical_timestamp(self):
        self.commit([],end=20);self.commit([],start=21,end=40,observed=100)
        self.assertEqual(self.h.interval(10,40)['evidence_observed_ms'],40)

    def test_overlap_idempotent_lossless(self):
        first=self.commit([self.event()]);second=self.commit([self.event()])
        self.assertEqual(first,second)
        self.assertEqual(self.h.db.execute('SELECT count(*) FROM receipts').fetchone()[0],1)
        self.assertEqual(self.h.interval(10,30)['transactions'][0]['tran_id'],'1608491304436861060')

    def test_conflict_and_missing_event_do_not_expand_coverage(self):
        self.commit([self.event()])
        for rows in ([],[self.event(income='0.2')]):
            with self.assertRaises(ValueError):self.commit(rows,end=50,observed=60)
            self.assertEqual(self.h.interval(10,50)['status'],'MISSING_COVERAGE')
        self.assertEqual(self.h.interval(10,30)['transactions'][0]['income_usdt'],'0.1')

    def test_same_id_moved_outside_old_window_rejected(self):
        self.commit([self.event()])
        with self.assertRaisesRegex(ValueError,'identity_conflict'):
            self.commit([self.event(stamp=50)],start=40,end=60,observed=70)

    def test_incomplete_and_bad_events_never_commit(self):
        with self.assertRaises(ValueError):self.h.commit([],start_ms=10,end_ms=30,
            observed_ms=40,complete=False,source_sha256='a'*64)
        for event in (self.event(income='NaN'),self.event(stamp=31),dict(self.event(),asset='BTC')):
            with self.assertRaises(ValueError):self.commit([event])
        self.assertEqual(self.h.interval(10,30)['status'],'MISSING_COVERAGE')

    def test_exception_before_commit_rolls_back_all_tables(self):
        def fail():raise OSError('injected_disk_failure')
        with self.assertRaises(OSError):self.commit([self.event()],before_commit=fail)
        for table in ('events','receipts','coverage'):
            self.assertEqual(self.h.db.execute('SELECT count(*) FROM '+table).fetchone()[0],0)

    def test_reopen_preserves_evidence_beyond_thirty_days(self):
        self.commit([self.event()])
        self.h.close();self.h=FundingHistory(self.path)
        self.commit([],start=30*86400000,end=31*86400000,observed=32*86400000)
        self.assertEqual(self.h.interval(10,30)['evidence_observed_ms'],40)
        self.assertEqual(len(self.h.interval(10,30)['transactions']),1)

    def test_concurrent_writer_is_bounded_and_does_not_publish(self):
        other=sqlite3.connect(self.path,timeout=0.01)
        try:
            other.execute('BEGIN IMMEDIATE')
            with self.assertRaises(sqlite3.OperationalError):self.commit([self.event()])
            self.assertEqual(self.h.interval(10,30)['status'],'MISSING_COVERAGE')
        finally:other.rollback();other.close()

    def test_decimal_precision_is_not_rounded(self):
        value='0.123456789012345678901234567890123456789'
        self.commit([self.event(income=value)])
        self.assertEqual(self.h.interval(10,30)['transactions'][0]['income_usdt'],value)

    def test_extreme_decimal_cannot_expand_memory(self):
        for value in ('1e1000000000','1e-1000000000','1'*129):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.commit([self.event(income=value)])
        self.assertEqual(self.h.interval(10,30)['status'],'MISSING_COVERAGE')

    def test_actual_process_crash_before_commit_leaves_no_partial_receipt(self):
        code="""import os,sys
from tools.successor_funding_history import FundingHistory
h=FundingHistory(sys.argv[1])
h.commit([],start_ms=10,end_ms=30,observed_ms=40,complete=True,
 source_sha256='a'*64,before_commit=lambda:os._exit(91))
"""
        child=subprocess.run([sys.executable,'-c',code,str(self.path)],timeout=10)
        self.assertEqual(child.returncode,91)
        self.assertEqual(self.h.interval(10,30)['status'],'MISSING_COVERAGE')
        self.assertEqual(self.h.db.execute('SELECT count(*) FROM receipts').fetchone()[0],0)

    def test_actual_process_exit_after_commit_preserves_receipt(self):
        code="""import os,sys
from tools.successor_funding_history import FundingHistory
h=FundingHistory(sys.argv[1])
h.commit([],start_ms=10,end_ms=30,observed_ms=40,complete=True,source_sha256='a'*64)
os._exit(92)
"""
        child=subprocess.run([sys.executable,'-c',code,str(self.path)],timeout=10)
        self.assertEqual(child.returncode,92)
        self.assertEqual(self.h.interval(10,30)['status'],'VERIFIED_HISTORICAL_INTERVAL')

    def test_receipt_seed_preserves_ambiguous_and_unknown_income(self):
        from tools.reconcile_successor_funding import reconcile
        owners=[dict(candidate_id='one',symbol='ETHUSDT',start_ms=10,end_ms=30,state='CLOSED'),
                dict(candidate_id='two',symbol='ETHUSDT',start_ms=10,end_ms=30,state='CLOSED')]
        receipt=reconcile(owners,[self.event()],start_ms=10,end_ms=40,complete=True)
        receipt['environment']='binance_futures_demo'
        seed_receipt(self.h,receipt,40)
        self.assertEqual(len(self.h.interval(10,30)['transactions']),1)

    def test_seed_missing_event_count_and_stale_receipt_fail_closed(self):
        from tools.reconcile_successor_funding import reconcile
        receipt=reconcile([],[],start_ms=10,end_ms=40,complete=True)
        receipt['environment']='binance_futures_demo'
        receipt['unique_income_rows']=1
        with self.assertRaises(ValueError):seed_receipt(self.h,receipt,40)
        receipt['unique_income_rows']=0
        with self.assertRaises(ValueError):seed_receipt(self.h,receipt,900041)
        self.assertEqual(self.h.interval(10,30)['status'],'MISSING_COVERAGE')


if __name__=='__main__':unittest.main()

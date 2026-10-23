"""Same-process ledger writers queue before SQLite; durability is unchanged."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from execution_layer_v4.src import successor_reservations_v2 as module


class TransactionQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'ledger.sqlite'
        self.first=module.SuccessorReservations(self.path)
        self.second=module.SuccessorReservations(self.path.parent/'.'/self.path.name)

    def test_same_resolved_database_shares_lock_other_databases_do_not(self):
        self.assertIs(self.first._write_lock,self.second._write_lock)
        other=module.SuccessorReservations(self.path.with_name('other.sqlite'))
        self.assertIsNot(self.first._write_lock,other._write_lock)

    def test_queued_writer_does_not_open_sqlite_connection_until_prior_commit(self):
        attempted=Event();connected=Event();original=sqlite3.connect
        def connect(*args,**kwargs):connected.set();return original(*args,**kwargs)
        def worker():
            attempted.set()
            with self.second._transaction() as db:return db.execute('PRAGMA synchronous').fetchone()[0]
        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.first._transaction():
                with patch.object(module.sqlite3,'connect',side_effect=connect):
                    task=pool.submit(worker);self.assertTrue(attempted.wait(1))
                    self.assertFalse(connected.wait(.05))
            self.assertEqual(task.result(timeout=3),2)

    def test_exception_rolls_back_and_releases_queue(self):
        with self.assertRaises(ValueError):
            with self.first._transaction() as db:
                db.execute('PRAGMA user_version=99');raise ValueError('test_abort')
        with self.second._transaction() as db:self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],2)

    def test_ten_instances_keep_full_sync_delete_journal_and_all_writes(self):
        ledgers=[module.SuccessorReservations(self.path) for _ in range(10)]
        with self.first._transaction() as db:db.execute('CREATE TABLE queue_test(value INTEGER PRIMARY KEY)')
        def write(i):
            with ledgers[i]._transaction() as db:
                self.assertEqual(db.execute('PRAGMA synchronous').fetchone()[0],2)
                self.assertEqual(db.execute('PRAGMA journal_mode').fetchone()[0],'delete')
                db.execute('INSERT INTO queue_test VALUES (?)',(i,))
        with ThreadPoolExecutor(max_workers=10) as pool:list(pool.map(write,range(10)))
        with self.first._transaction() as db:self.assertEqual(db.execute('SELECT count(*) FROM queue_test').fetchone()[0],10)


if __name__=='__main__':unittest.main()

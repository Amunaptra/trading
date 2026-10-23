import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from execution_layer_v4.src.lifecycle_publication_guard import ReadEpoch,SnapshotSuperseded


@unittest.skipUnless(os.name=='posix','requires actual Linux flock')
class LifecyclePublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.ledger=self.root/'ledger.sqlite'
        with sqlite3.connect(self.ledger) as db:db.execute('CREATE TABLE test(value INTEGER)')
        self.intent=self.root/'intents';self.intent.write_text('original')
        self.lock=self.root/'write.lock';self.output=self.root/'state';self.output.write_text('preserve')

    def epoch(self):
        e=ReadEpoch([self.intent,self.output],self.ledger,lock_path=self.lock)
        self.addCleanup(e.close);return e

    def test_read_phase_holds_no_exchange_lock(self):
        import fcntl
        epoch=self.epoch()
        with self.lock.open('a+') as lock:
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            fcntl.flock(lock.fileno(),fcntl.LOCK_UN)
        with epoch.publish():self.output.write_text('new')
        self.assertEqual(self.output.read_text(),'new')

    def test_entry_reservation_during_read_discards_snapshot(self):
        epoch=self.epoch()
        with sqlite3.connect(self.ledger) as db:db.execute('INSERT INTO test VALUES (1)')
        with self.assertRaisesRegex(SnapshotSuperseded,'reservation_changed'):
            with epoch.publish():self.output.write_text('wrong')
        self.assertEqual(self.output.read_text(),'preserve')

    def test_new_intent_during_read_discards_snapshot(self):
        epoch=self.epoch();self.intent.write_text('entry-filled')
        with self.assertRaisesRegex(SnapshotSuperseded,'intent_settings'):
            with epoch.publish():self.output.write_text('wrong')
        self.assertEqual(self.output.read_text(),'preserve')

    def test_newer_projection_is_not_overwritten(self):
        epoch=self.epoch();self.output.write_text('newer-state')
        with self.assertRaises(SnapshotSuperseded):
            with epoch.publish():self.output.write_text('wrong')
        self.assertEqual(self.output.read_text(),'newer-state')

    def test_expired_exchange_snapshot_cannot_publish(self):
        epoch=self.epoch();epoch.started-=16
        with self.assertRaisesRegex(SnapshotSuperseded,'snapshot_too_old'):
            with epoch.publish():self.output.write_text('wrong')

    def test_busy_entry_lock_discards_without_writing(self):
        import fcntl
        epoch=self.epoch()
        with self.lock.open('a+') as lock:
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaisesRegex(SnapshotSuperseded,'publication_lock_busy'):
                with epoch.publish():self.output.write_text('wrong')
        self.assertEqual(self.output.read_text(),'preserve')

    def real_ledger(self):
        with sqlite3.connect(self.ledger) as db:
            db.execute('CREATE TABLE reservations(candidate TEXT PRIMARY KEY,state TEXT,payload TEXT,expires INTEGER)')
            db.execute('CREATE INDEX reservation_active ON reservations(state,expires)')
            db.execute("INSERT INTO reservations VALUES('old','FILLED','exact owned payload',1)")

    def test_identical_recovery_commit_does_not_starve_publication(self):
        self.real_ledger();epoch=self.epoch()
        with sqlite3.connect(self.ledger) as db:
            # Match save_fill's state/index UPDATE, not a payload-only no-op
            # SQLite can optimize away without a data_version change.
            db.execute("UPDATE reservations SET state='FILLED',payload=? WHERE candidate='old'",('exact owned payload',))
        self.assertNotEqual(epoch.connection.execute('PRAGMA data_version').fetchone()[0],epoch.version)
        with epoch.publish():self.output.write_text('new')
        self.assertEqual(self.output.read_text(),'new')

    def test_real_protection_or_ownership_change_still_discards(self):
        self.real_ledger();epoch=self.epoch()
        with sqlite3.connect(self.ledger) as db:
            db.execute("UPDATE reservations SET payload='new verified stop identity' WHERE candidate='old'")
        with self.assertRaisesRegex(SnapshotSuperseded,'reservation_changed'):
            with epoch.publish():self.output.write_text('wrong')

    def test_real_new_reservation_still_discards(self):
        self.real_ledger();epoch=self.epoch()
        with sqlite3.connect(self.ledger) as db:
            db.execute("INSERT INTO reservations VALUES('new','RESERVED','new entry',2)")
        with self.assertRaisesRegex(SnapshotSuperseded,'reservation_changed'):
            with epoch.publish():self.output.write_text('wrong')

    def test_cold_history_commit_does_not_become_live_input(self):
        self.real_ledger();epoch=self.epoch()
        with sqlite3.connect(self.ledger) as db:
            db.execute("INSERT INTO reservations VALUES('cold','CLOSED','irrelevant history',0)")
        with epoch.publish():self.output.write_text('new')
        self.assertEqual(self.output.read_text(),'new')


if __name__=='__main__':unittest.main()

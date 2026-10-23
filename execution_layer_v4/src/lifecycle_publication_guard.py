"""Long reads outside the V4 write lock; version-checked short publication."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3
import time


class SnapshotSuperseded(ValueError):
    pass


def fingerprint(path):
    try:
        s=path.stat();return s.st_ino,s.st_size,s.st_mtime_ns
    except FileNotFoundError:return None


class ReadEpoch:
    def __init__(self, paths, ledger, *, lock_path='/tmp/execution-layer-v4-write.lock',max_age_seconds=15):
        self.started=time.monotonic();self.max_age=max_age_seconds
        self.paths={Path(p):fingerprint(Path(p)) for p in paths}
        self.lock_path=Path(lock_path)
        self.connection=sqlite3.connect(Path(ledger).resolve().as_uri()+'?mode=ro',uri=True)
        self.version=self.connection.execute('PRAGMA data_version').fetchone()[0]
        self.active=self.active_snapshot()

    def active_snapshot(self):
        """Bounded exact active content, never cold-history rows.

        Recovery currently UPDATEs identical fill/protection payloads. SQLite's
        data_version changes even though no active ownership changed. Such a
        commit must not indefinitely starve a read publication. Unknown schema
        keeps the original strict data_version behavior.
        """
        try:
            rows=self.connection.execute("SELECT candidate,state,payload FROM reservations "
                "INDEXED BY reservation_active WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED') "
                "ORDER BY candidate LIMIT 11").fetchall()
        except sqlite3.OperationalError:
            return None
        if len(rows)>10 or sum(len(str(x[2])) for x in rows)>2*1024*1024:
            raise SnapshotSuperseded('active_reservation_snapshot_exceeds_bound')
        return tuple(rows)

    def close(self):self.connection.close()

    @contextmanager
    def publish(self):
        import fcntl
        with self.lock_path.open('a+') as handle:
            deadline=time.monotonic()+2
            while True:
                try:
                    fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB);break
                except BlockingIOError:
                    if time.monotonic()>=deadline:raise SnapshotSuperseded('publication_lock_busy')
                    time.sleep(.02)
            try:
                if time.monotonic()-self.started>self.max_age:
                    raise SnapshotSuperseded('exchange_snapshot_too_old')
                if self.connection.execute('PRAGMA data_version').fetchone()[0]!=self.version:
                    if self.active is None or self.active_snapshot()!=self.active:
                        raise SnapshotSuperseded('reservation_changed_during_read')
                if any(fingerprint(p)!=old for p,old in self.paths.items()):
                    raise SnapshotSuperseded('intent_settings_or_projection_changed_during_read')
                yield
            finally:fcntl.flock(handle.fileno(),fcntl.LOCK_UN)

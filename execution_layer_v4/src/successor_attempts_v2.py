"""Indexed candidate-attempt evidence, separate from reservation/financial state."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3


class Attempts:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path,timeout=2)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS attempts ('
                'candidate TEXT PRIMARY KEY, finished INTEGER NOT NULL, payload TEXT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS attempts_finished ON attempts(finished)')
            db.commit()

    def record(self, result):
        payload = json.dumps(result,sort_keys=True,allow_nan=False)
        if len(payload) > 65536:
            raise ValueError('attempt_evidence_unbounded')
        with closing(sqlite3.connect(self.path,timeout=2)) as db:
            db.execute('PRAGMA synchronous=FULL')
            db.execute('INSERT OR IGNORE INTO attempts VALUES (?,?,?)',
                (result['candidate_id'],result['finished_at_ms'],payload))
            db.commit()

    def recent(self, limit=32, *, max_limit=128):
        if (type(max_limit) is not int or not 128 <= max_limit <= 2048
                or type(limit) is not int or not 1 <= limit <= max_limit):
            raise ValueError('bounded_attempt_read_required')
        with closing(sqlite3.connect('file:'+self.path.as_posix()+'?mode=ro',uri=True,timeout=2)) as db:
            return [json.loads(r[0]) for r in db.execute(
                'SELECT payload FROM attempts ORDER BY finished DESC LIMIT ?', (limit,))]

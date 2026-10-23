"""Durable, single-symbol query surface for forward MARK_PRICE capture."""
from __future__ import annotations

import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path


class CaptureStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(self.connect()) as db, db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS marks(
                    symbol TEXT NOT NULL, event_ms INTEGER NOT NULL,
                    received_ms INTEGER NOT NULL, price REAL NOT NULL,
                    sequence_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    UNIQUE(symbol,event_ms));
                CREATE TABLE IF NOT EXISTS admission(
                    decision_ms INTEGER NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL, PRIMARY KEY(decision_ms,symbol,side));
                CREATE TABLE IF NOT EXISTS attempts(
                    decision_ms INTEGER NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL,
                    count INTEGER NOT NULL, last_ms INTEGER NOT NULL,
                    PRIMARY KEY(decision_ms,symbol,side));
            ''')
            if 'next_funding_ms' not in {r[1] for r in db.execute('PRAGMA table_info(marks)')}:
                db.execute('ALTER TABLE marks ADD COLUMN next_funding_ms INTEGER')

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('PRAGMA synchronous=FULL')
        return db

    def admitted(self, decision_ms, symbol, side):
        with closing(self.connect()) as db:
            return db.execute('SELECT snapshot_id FROM admission WHERE decision_ms=? AND symbol=? AND side=?',
                              (decision_ms, symbol, side)).fetchone()

    def record_admission(self, snapshot):
        with closing(self.connect()) as db, db:
            db.execute('INSERT OR IGNORE INTO admission VALUES(?,?,?,?)',
                       (snapshot['decision_time'], snapshot['symbol'], snapshot['side'], snapshot['snapshot_id']))

    def can_attempt(self, row, now_ms, *, maximum, interval_ms):
        with closing(self.connect()) as db:
            prior = db.execute('SELECT count,last_ms FROM attempts WHERE decision_ms=? AND symbol=? AND side=?',
                (row['decision_time'], row['symbol'], row['side'])).fetchone()
        return prior is None or (prior[0] < maximum and now_ms - prior[1] >= interval_ms)

    def record_attempt(self, row, now_ms):
        # Commit before HTTP; a crash cannot reset request-budget accounting.
        with closing(self.connect()) as db, db:
            db.execute('INSERT INTO attempts VALUES(?,?,?,?,?) ON CONFLICT(decision_ms,symbol,side) '
                'DO UPDATE SET count=count+1,last_ms=excluded.last_ms',
                (row['decision_time'], row['symbol'], row['side'], 1, now_ms))

    def append_mark(self, payload, *, received_ms, allowed_symbols):
        if payload.get('e') != 'markPriceUpdate' or payload.get('s') not in allowed_symbols:
            raise ValueError('mark_identity_invalid')
        event_ms = payload.get('E')
        price = float(payload['p'])
        if type(event_ms) is not int or event_ms <= 0 or event_ms > received_ms + 1000:
            raise ValueError('mark_event_time_invalid')
        if not math.isfinite(price) or price <= 0:
            raise ValueError('mark_price_invalid')
        scheduled = payload.get('T')
        if scheduled is not None and (type(scheduled) is not int or scheduled <= 0):
            raise ValueError('mark_funding_schedule_invalid')
        with closing(self.connect()) as db, db:
            prior = db.execute('SELECT price,next_funding_ms FROM marks WHERE symbol=? AND event_ms=?',
                               (payload['s'], event_ms)).fetchone()
            if prior and (prior[0] != price or prior[1] != scheduled):
                raise ValueError('mark_conflicting_event')
            db.execute('INSERT OR IGNORE INTO marks(symbol,event_ms,received_ms,price,next_funding_ms) VALUES(?,?,?,?,?)',
                       (payload['s'], event_ms, received_ms, price, scheduled))

    def events(self, symbol, frozen_ms, end_ms, *, limit):
        with closing(self.connect()) as db:
            rows = db.execute('SELECT event_ms,sequence_id,price,next_funding_ms FROM marks WHERE symbol=? '
                              'AND event_ms>? AND event_ms<=? ORDER BY event_ms LIMIT ?',
                              (symbol, frozen_ms, end_ms, limit + 1)).fetchall()
        if len(rows) > limit:
            raise ValueError('mark_event_resource_bound')
        return [{'symbol': symbol, 'event_time_ms': row[0], 'sequence_id': row[1], 'price': row[2],
                 'next_funding_ms': row[3],
                 'source': 'binance_usdm_public_markPrice_1s'} for row in rows]


def pending_snapshots(ledger, *, limit):
    with closing(ledger._connect()) as db:
        rows = db.execute('SELECT s.payload_json FROM snapshots s LEFT JOIN outcomes o '
                          'ON s.snapshot_id=o.snapshot_id WHERE o.snapshot_id IS NULL '
                          'ORDER BY s.frozen_at_ms LIMIT ?', (limit + 1,)).fetchall()
    if len(rows) > limit:
        raise ValueError('pending_snapshot_resource_bound')
    return [json.loads(row[0]) for row in rows]


def candidate_has_snapshot(ledger, decision_ms, symbol, side):
    # The forward ledger is authoritative even if a crash occurred before
    # the secondary admission marker was committed.
    with closing(ledger._connect()) as db:
        return db.execute('SELECT 1 FROM snapshots WHERE decision_time=? AND symbol=? AND side=? LIMIT 1',
                          (decision_ms, symbol, side)).fetchone() is not None

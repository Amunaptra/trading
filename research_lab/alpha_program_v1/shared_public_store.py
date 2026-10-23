"""Single-writer shared raw log plus rebuildable bounded SQLite read cache.

Raw JSONL is authoritative. Only startup reads log tails (or all logs for a
cold rebuild). Compact seen_refs identity-only metadata is a durable-log
dedup/recovery index, never a hot decision input or duplicated raw storage.
Observation payloads retain only 2160/31 unique event keys.
Any append failure requires closing/reopening for explicit tail recovery.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOTS = {'klines': 'closed_klines_1h', 'funding': 'funding_settlements'}
SCHEMAS = {'klines': 'BinanceUsdmClosedKline1hV1', 'funding': 'CPCFundingObservationV1'}


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _identity(kind: str, symbol: str) -> None:
    if (kind not in ROOTS or not isinstance(symbol, str) or not 1 <= len(symbol) <= 64
            or symbol != symbol.strip().upper() or not symbol.isalnum()):
        raise ValueError('invalid kind or symbol')


def _record(kind: str, symbol: str, row: dict) -> int:
    _identity(kind, symbol)
    if not isinstance(row, dict) or row.get('symbol') != symbol or row.get('schema_version') != SCHEMAS[kind]:
        raise ValueError('invalid record identity/schema')
    field = 'close_time' if kind == 'klines' else 'timestamp'
    event, requested, receipt = (row.get(field), row.get('requested_at_ms'), row.get('received_at_ms'))
    if any(type(value) is not int or value < 0 for value in (event, requested, receipt)):
        raise ValueError('invalid record timestamps')
    if not event <= requested <= receipt or (kind == 'klines' and event == requested):
        raise ValueError('invalid event/request/receipt ordering')
    if row.get('market_environment') != 'binance_usdm_public' or not isinstance(row.get('source_ref'), str) or not row['source_ref']:
        raise ValueError('invalid record environment/reference')
    _json(row)
    return event


class SharedPublicStore:
    def __init__(self, project_root: Path, *, kline_retention: int = 2160,
                 funding_retention: int = 31, readonly: bool = False):
        if any(type(n) is not int or n < 1 for n in (kline_retention, funding_retention)):
            raise ValueError('invalid retention')
        self.root = Path(project_root).resolve()
        self.readonly = bool(readonly)
        self.retention = {'klines': kline_retention, 'funding': funding_retention}
        self.cache = self.root / 'data_lake/cache'
        self.lock = None
        self.db = None
        self.failed = False
        database = self.cache / 'shared_public_market.sqlite'
        if self.readonly:
            if not database.is_file():
                raise FileNotFoundError(f'readonly shared public cache missing: {database}')
            # mode=ro is an OS-enforced write boundary.  A reader deliberately
            # does not create directories, acquire the one-writer lock, run
            # schema migration/recovery, or modify connection PRAGMAs.
            uri = database.as_uri() + '?mode=ro'
            self.db = sqlite3.connect(uri, uri=True)
            return
        self.cache.mkdir(parents=True, exist_ok=True)
        self.lock = (self.cache / 'shared_public_market.lock').open('a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                self.lock.seek(0)
                if not self.lock.read(1):
                    self.lock.write(b'0'); self.lock.flush()
                self.lock.seek(0)
                msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.db = sqlite3.connect(database)
            # WAL lets a materializer hold a stable read snapshot while the
            # sole capture writer commits its next bounded cache update.
            self.db.execute('PRAGMA journal_mode=WAL')
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.executescript('''
                CREATE TABLE IF NOT EXISTS observations(kind TEXT,symbol TEXT,event INTEGER,ref TEXT,payload TEXT,PRIMARY KEY(kind,symbol,ref));
                CREATE INDEX IF NOT EXISTS observation_events ON observations(kind,symbol,event);
                CREATE TABLE IF NOT EXISTS seen_refs(kind TEXT,symbol TEXT,ref TEXT,PRIMARY KEY(kind,symbol,ref));
                CREATE TABLE IF NOT EXISTS streams(kind TEXT,symbol TEXT,seq INTEGER,head TEXT,PRIMARY KEY(kind,symbol));
                CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY,offset INTEGER);
                CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY,payload TEXT);
            ''')
            self._recover()
        except Exception:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self) -> None:
        if self.db is not None:
            self.db.close()
            self.db = None
        if self.lock is not None and not self.lock.closed:
            self.lock.close()  # OS releases the process-owned lock.

    def _ready(self) -> None:
        if self.db is None or self.failed:
            raise RuntimeError('store closed or failed; reopen for recovery')

    def _writable(self) -> None:
        self._ready()
        if self.readonly:
            raise RuntimeError('readonly shared public store')

    @contextmanager
    def snapshot_read(self):
        """Hold one coherent SQLite read transaction across related queries.

        The writer may remain open and continue between transactions.  Values
        read inside this context all observe the same committed database state.
        """
        self._ready()
        if self.db.in_transaction:
            raise RuntimeError('snapshot transaction already active')
        self.db.execute('BEGIN')
        try:
            yield self
        finally:
            self.db.rollback()

    def _stream(self, kind: str, symbol: str) -> tuple[int, str]:
        return self.db.execute('SELECT seq,head FROM streams WHERE kind=? AND symbol=?',
                               (kind, symbol)).fetchone() or (0, '')

    def _index(self, kind: str, symbol: str, entry: dict) -> None:
        row = entry['record']
        event = _record(kind, symbol, row)
        cache_row = {key: value for key, value in row.items() if key != 'raw_payload'}
        self.db.execute('INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?)',
                        (kind, symbol, event, row['source_ref'], _json(cache_row)))
        self.db.execute('INSERT OR IGNORE INTO seen_refs VALUES(?,?,?)', (kind, symbol, row['source_ref']))
        self.db.execute('INSERT OR REPLACE INTO streams VALUES(?,?,?,?)',
                        (kind, symbol, entry['sequence'], entry['record_hash']))

    def _prune(self, kind: str, symbol: str) -> None:
        self.db.execute('''DELETE FROM observations WHERE kind=? AND symbol=? AND event NOT IN
            (SELECT DISTINCT event FROM observations WHERE kind=? AND symbol=? ORDER BY event DESC LIMIT ?)''',
                        (kind, symbol, kind, symbol, self.retention[kind]))

    def _recover(self) -> None:
        offsets = dict(self.db.execute('SELECT path,offset FROM files'))
        discovered = {}
        base = self.root / 'data_lake/market_state/binance_usdm'
        for kind, directory in ROOTS.items():
            for path in (base / directory).glob('date=*/symbol=*/observations.jsonl'):
                symbol = path.parent.name.removeprefix('symbol=')
                _identity(kind, symbol)
                discovered[path.relative_to(self.root).as_posix()] = (kind, symbol, path)
        if set(offsets) - set(discovered):
            raise ValueError('indexed raw file missing')
        pending = []
        updated = {}
        for relative, (kind, symbol, path) in discovered.items():
            offset = offsets.get(relative, 0)
            if path.stat().st_size < offset:
                raise ValueError('raw log truncated')
            with path.open('rb') as handle:
                handle.seek(offset)
                for line in handle:
                    if not line.endswith(b'\n'):
                        raise ValueError('partial raw log tail')
                    try:
                        entry = json.loads(line)
                        row = entry['record']
                        _record(kind, symbol, row)
                        date = datetime.fromtimestamp(row['received_at_ms']/1000, timezone.utc).strftime('%Y-%m-%d')
                        if path.parent.parent.name != 'date='+date:
                            raise ValueError('receipt partition mismatch')
                        body = {key: entry[key] for key in ('record', 'previous_hash', 'sequence')}
                        if type(entry['sequence']) is not int or hashlib.sha256(_json(body).encode()).hexdigest() != entry['record_hash']:
                            raise ValueError('raw hash mismatch')
                    except (KeyError, TypeError, json.JSONDecodeError) as exc:
                        raise ValueError('corrupt raw log') from exc
                    pending.append((kind, symbol, entry))
                updated[relative] = handle.tell()
        with self.db:
            affected = set()
            for kind, symbol, entry in sorted(pending, key=lambda item: (item[0], item[1], item[2]['sequence'])):
                seq, head = self._stream(kind, symbol)
                if entry['sequence'] != seq+1 or entry['previous_hash'] != head:
                    raise ValueError('raw predecessor mismatch')
                self._index(kind, symbol, entry)
                affected.add((kind, symbol))
            for kind, symbol in affected:
                self._prune(kind, symbol)
            self.db.executemany('INSERT OR REPLACE INTO files VALUES(?,?)', updated.items())

    def append(self, kind: str, symbol: str, records: list[dict]) -> int:
        self._writable()
        _identity(kind, symbol)
        if not isinstance(records, list):
            raise ValueError('records must be list')
        fresh, refs = [], set()
        for row in records:
            _record(kind, symbol, row)
            ref = row['source_ref']
            if ref not in refs and not self.db.execute('SELECT 1 FROM seen_refs WHERE kind=? AND symbol=? AND ref=?', (kind, symbol, ref)).fetchone():
                fresh.append(row)
                refs.add(ref)
        seq, head = self._stream(kind, symbol)
        batches = {}
        entries = []
        for row in fresh:
            seq += 1
            body = {'record': row, 'previous_hash': head, 'sequence': seq}
            head = hashlib.sha256(_json(body).encode()).hexdigest()
            entry = dict(body, record_hash=head)
            date = datetime.fromtimestamp(row['received_at_ms']/1000, timezone.utc).strftime('%Y-%m-%d')
            path = self.root / 'data_lake/market_state/binance_usdm' / ROOTS[kind] / ('date='+date) / ('symbol='+symbol) / 'observations.jsonl'
            batches.setdefault(path, []).append((_json(entry)+'\n').encode())
            entries.append(entry)
        try:
            offsets = []
            for path, lines in batches.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('ab') as handle:
                    handle.writelines(lines)
                    handle.flush()
                    os.fsync(handle.fileno())
                    offsets.append((path.relative_to(self.root).as_posix(), handle.tell()))
            with self.db:
                for entry in entries:
                    self._index(kind, symbol, entry)
                self._prune(kind, symbol)
                self.db.executemany('INSERT OR REPLACE INTO files VALUES(?,?)', offsets)
        except Exception:
            self.failed = True
            raise
        return len(fresh)

    def recent(self, kind: str, symbol: str, limit: int) -> list[dict]:
        """Latest limit UNIQUE event keys ascending, including every conflict."""
        self._ready()
        _identity(kind, symbol)
        if type(limit) is not int or limit < 1:
            raise ValueError('invalid limit')
        rows = self.db.execute('''SELECT payload FROM observations WHERE kind=? AND symbol=? AND event IN
            (SELECT DISTINCT event FROM observations WHERE kind=? AND symbol=? ORDER BY event DESC LIMIT ?)
            ORDER BY event,ref''', (kind, symbol, kind, symbol, min(limit, self.retention[kind])))
        return [json.loads(row[0]) for row in rows]

    def count(self, kind: str, symbol: str) -> int:
        """Retained unique event count, not all-history or quality certification."""
        self._ready()
        _identity(kind, symbol)
        return self.db.execute('SELECT COUNT(DISTINCT event) FROM observations WHERE kind=? AND symbol=?', (kind, symbol)).fetchone()[0]

    def latest_event(self, kind: str, symbol: str) -> int | None:
        self._ready()
        _identity(kind, symbol)
        return self.db.execute('SELECT MAX(event) FROM observations WHERE kind=? AND symbol=?', (kind, symbol)).fetchone()[0]

    def cache_token(self) -> tuple[int, int, str]:
        """Cheap content-change token, intended for polling/debounce only."""
        self._ready()
        row = self.db.execute(
            'SELECT COUNT(*),COALESCE(MAX(rowid),0) FROM observations'
        ).fetchone()
        state_rows = self.db.execute('SELECT key,payload FROM state ORDER BY key').fetchall()
        state_hash = hashlib.sha256(_json(state_rows).encode()).hexdigest()
        return int(row[0]), int(row[1]), state_hash

    def state_get(self, key: str) -> dict | None:
        self._ready()
        row = self.db.execute('SELECT payload FROM state WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def state_set(self, key: str, payload: dict) -> None:
        self._writable()
        if not isinstance(key, str) or not key or not isinstance(payload, dict):
            raise ValueError('invalid state')
        encoded = _json(payload)
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO state VALUES(?,?)', (key, encoded))

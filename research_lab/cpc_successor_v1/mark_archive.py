"""Bounded copy-verify-delete archival; immutable price evidence never discarded."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import tempfile
from contextlib import closing
from pathlib import Path


def _encoded(rows):
    return b''.join((json.dumps(row, separators=(',', ':'), allow_nan=False) + '\n').encode()
                    for row in rows)


def read_archive(path: Path, *, limit=5000):
    with gzip.open(path, 'rb') as handle:
        header = json.loads(handle.readline(1024))
        if header.get('schema_version') not in ('CPCSuccessorMarkArchiveV1', 'CPCSuccessorMarkArchiveV2'):
            raise ValueError('mark_archive_schema_invalid')
        rows = []
        for _ in range(limit + 1):
            raw = handle.readline(4096)
            if not raw:
                break
            if not raw.endswith(b'\n'):
                raise ValueError('mark_archive_record_bound')
            rows.append(json.loads(raw))
    if len(rows) > limit or len(rows) != header['count']:
        raise ValueError('mark_archive_count_invalid')
    if hashlib.sha256(_encoded(rows)).hexdigest() != header['sha256']:
        raise ValueError('mark_archive_hash_invalid')
    return rows


def _sync_directory(path):
    if os.name != 'nt':
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def archive_batch(store, ledger, destination: Path, *, now_ms, retention_ms,
                  batch_size=5000, pending_limit=12, after_publish=None):
    if not 1 <= batch_size <= 5000 or retention_ms < 86_400_000:
        raise ValueError('mark_archive_policy_invalid')
    from .capture_store import pending_snapshots
    protected = sorted({s['symbol'] for s in pending_snapshots(ledger, limit=pending_limit)})
    clause = (' AND symbol NOT IN (' + ','.join('?' for _ in protected) + ')') if protected else ''
    with closing(store.connect()) as db:
        rows = [list(row) for row in db.execute(
            'SELECT sequence_id,symbol,event_ms,received_ms,price,next_funding_ms FROM marks '
            'WHERE event_ms<?' + clause + ' ORDER BY sequence_id LIMIT ?',
            (now_ms-retention_ms, *protected, batch_size)).fetchall()]
    if not rows:
        return {'archived_records': 0, 'protected_symbols': len(protected)}
    body = _encoded(rows)
    digest = hashlib.sha256(body).hexdigest()
    destination.mkdir(parents=True, exist_ok=True)
    _sync_directory(destination.parent)
    path = destination / ('marks-' + digest + '.jsonl.gz')
    if not path.exists():
        descriptor, name = tempfile.mkstemp(prefix='.mark_archive_', dir=destination)
        temporary = Path(name)
        try:
            with os.fdopen(descriptor, 'wb') as handle:
                with gzip.GzipFile(fileobj=handle, mode='wb', mtime=0) as compressed:
                    header = {'schema_version': 'CPCSuccessorMarkArchiveV2',
                              'count': len(rows), 'sha256': digest,
                              'columns': ['sequence_id', 'symbol', 'event_ms', 'received_ms', 'price', 'next_funding_ms']}
                    compressed.write((json.dumps(header, sort_keys=True) + '\n').encode())
                    compressed.write(body)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
            _sync_directory(destination)
        finally:
            if temporary.exists():
                temporary.unlink()  # only our unpublished temporary file
    if read_archive(path, limit=batch_size) != rows:
        raise ValueError('mark_archive_verification_failed')
    if after_publish:
        after_publish(path)  # injectable crash point, never used by the live runner
    # Never delete until the immutable archive is verified and durable.
    with closing(store.connect()) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS mark_archives('
                   'sha256 TEXT PRIMARY KEY,path TEXT NOT NULL,count INTEGER NOT NULL,archived_at_ms INTEGER NOT NULL)')
        before = db.total_changes
        db.executemany('DELETE FROM marks WHERE sequence_id=? AND symbol=? AND event_ms=? '
                       'AND received_ms=? AND price=? AND next_funding_ms IS ?', rows)
        if db.total_changes-before != len(rows):
            raise ValueError('mark_archive_source_changed')
        db.execute('INSERT OR IGNORE INTO mark_archives VALUES(?,?,?,?)',
                   (digest, str(path), len(rows), now_ms))
    return {'archived_records': len(rows), 'archive_sha256': digest,
            'archive_file': str(path), 'protected_symbols': len(protected)}

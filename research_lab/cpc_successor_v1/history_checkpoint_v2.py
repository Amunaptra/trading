"""Bounded replace-only warm-history cache, never a source of fresh entries.

No audit-log scan, HTTP, order IO or timestamp rewrite. The feed's single owner
supplies an immutable copied history; file IO belongs to its off-hot-path pool.
Checksum detects corruption, not malicious modification or market correctness.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile

SCHEMA = 'CPCSuccessorHistoryCheckpointV2'
MAX_BYTES = 32 * 1024 * 1024
KEYS = frozenset(('schema_version', 'saved_at_ms', 'membership_sha256',
                  'entry_policy_sha256', 'feed_policy_sha256', 'retained_bars',
                  'runtime_authority', 'execution_authority', 'histories'))


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _hash(value):
    if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
        raise ValueError('history_checkpoint_contract_hash_invalid')
    return value


def _clock(value):
    if type(value) is not int or value <= 0:
        raise ValueError('history_checkpoint_clock_invalid')


def envelope(histories, *, saved_at_ms, membership_sha256, entry_policy_sha256,
             feed_policy_sha256, retained_bars):
    _clock(saved_at_ms)
    if type(retained_bars) is not int or not 24 <= retained_bars <= 48:
        raise ValueError('history_checkpoint_retention_invalid')
    if not isinstance(histories, dict) or len(histories) > 1024:
        raise ValueError('history_checkpoint_symbol_bound')
    value = dict(schema_version=SCHEMA, saved_at_ms=saved_at_ms,
        membership_sha256=_hash(membership_sha256),
        entry_policy_sha256=_hash(entry_policy_sha256),
        feed_policy_sha256=_hash(feed_policy_sha256), retained_bars=retained_bars,
        runtime_authority='NONE', execution_authority='NONE', histories=histories)
    value['sha256'] = hashlib.sha256(_canonical(value)).hexdigest()
    raw = _canonical(value)
    if len(raw) > MAX_BYTES:
        raise ValueError('history_checkpoint_byte_bound')
    return raw


def write_checkpoint(path, raw):
    """Atomic cache replacement; an interrupted write retains the prior cache."""
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError('history_checkpoint_byte_bound')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, pending = tempfile.mkstemp(prefix=path.name+'.pending-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(pending, path)
    finally:
        if os.path.exists(pending):
            os.unlink(pending)


def save_checkpoint(path, histories, **contract):
    """Encode in the IO executor too, not in the WS/decision event loop."""
    raw = envelope(histories, **contract)
    write_checkpoint(path, raw)
    return len(raw)


def read_checkpoint(path, *, as_of_ms, membership_sha256, entry_policy_sha256,
                    feed_policy_sha256, retained_bars):
    """Only decode an exact contract; core validates per-symbol market history.

    Missing/corrupt/stale cache is a visible cache miss, not a worker crash.
    Caller catches errors and retains normal bounded bootstrap/repair.
    """
    _clock(as_of_ms)
    with Path(path).open('rb') as stream:
        raw = stream.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError('history_checkpoint_byte_bound')
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError('history_checkpoint_duplicate_key')
            value[key] = item
        return value
    value = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(value, dict) or set(value) != KEYS | {'sha256'}:
        raise ValueError('history_checkpoint_schema_invalid')
    checksum = value.pop('sha256')
    if checksum != hashlib.sha256(_canonical(value)).hexdigest():
        raise ValueError('history_checkpoint_checksum_invalid')
    if (value['schema_version'] != SCHEMA or value['runtime_authority'] != 'NONE'
            or value['execution_authority'] != 'NONE'
            or value['membership_sha256'] != _hash(membership_sha256)
            or value['entry_policy_sha256'] != _hash(entry_policy_sha256)
            or value['feed_policy_sha256'] != _hash(feed_policy_sha256)
            or type(value['retained_bars']) is not int or value['retained_bars'] != retained_bars):
        raise ValueError('history_checkpoint_contract_mismatch')
    _clock(value['saved_at_ms'])
    if value['saved_at_ms'] > as_of_ms:
        raise ValueError('history_checkpoint_future_save')
    if not isinstance(value['histories'], dict) or len(value['histories']) > 1024:
        raise ValueError('history_checkpoint_symbol_bound')
    # Per-receipt clocks must also precede save, not merely restart.
    for rows in value['histories'].values():
        if not isinstance(rows, list) or len(rows) != retained_bars:
            raise ValueError('history_checkpoint_history_bound')
        for row in rows:
            if (not isinstance(row, dict) or type(row.get('received_at_ms')) is not int
                    or not 0 < row['received_at_ms'] <= value['saved_at_ms']):
                raise ValueError('history_checkpoint_save_precedes_receipt')
    return value

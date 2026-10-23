"""Bounded append-only cold audit. New coverage namespace ONLY, never pilot input.

Durable checkpoint avoids rescanning historical files. Recovery reads only the
bounded uncheckpointed suffix. Torn/invalid tails stop visibly and are preserved;
never truncate, silently skip, or retry an ambiguous append in the same process.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re

from .worker_runtime import WriterLock


def canonical(row):
    return json.dumps(row, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                      allow_nan=False).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sync_directory(path):
    if os.name != 'nt':
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


class SegmentedAuditWriter:
    def __init__(self, root, *, segment_bytes=67108864, daily_bytes=268435456,
                 max_batch_rows=32, max_row_bytes=1000000, max_recovery_bytes=33554432):
        if (any(type(x) is not int for x in (segment_bytes, daily_bytes, max_batch_rows,
                                           max_row_bytes, max_recovery_bytes))
                or not 1024 <= segment_bytes <= 67108864
                or not segment_bytes <= daily_bytes <= 4294967296
                or (daily_bytes > 268435456 and daily_bytes not in (536870912, 4294967296))
                or not 1 <= max_batch_rows <= 32 or not 256 <= max_row_bytes <= 1000000
                or not max_row_bytes <= max_recovery_bytes <= 33554432):
            raise ValueError('segmented_audit_bounds_invalid')
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.segment_bytes = segment_bytes
        self.daily_bytes = daily_bytes
        self.max_batch_rows = max_batch_rows
        self.max_row_bytes = max_row_bytes
        self.max_recovery_bytes = max_recovery_bytes
        self.head_path = self.root/'durable_head.json'
        self.batch_path = self.root/'pending_batch.json'
        self.lock = WriterLock(self.root/'writer.lock')
        self.lock.__enter__()
        self.poisoned = False
        try:
            if self.head_path.exists():
                if self.head_path.stat().st_size > 4096:
                    raise ValueError('audit_head_bound')
                envelope = json.loads(self.head_path.read_bytes())
                self.head = envelope['head']
                if envelope['head_sha256'] != digest(canonical(self.head)):
                    raise ValueError('audit_head_corrupt')
                self._validate_head(self.head)
            else:
                if any(self.root.glob('date=*/segment=*.jsonl')):
                    raise ValueError('audit_unanchored_history_preserved')
                self.head = dict(schema_version='CPCSuccessorSegmentHeadV2', day=None,
                    segment=0, segment_bytes=0, daily_bytes=0, rows=0,
                    previous_record_sha256=None, last_batch_sha256=None)
                self._save_head(self.head)
            self.recovered_rows = self._recover()
        except BaseException:
            self.lock.__exit__(None, None, None)
            raise

    @staticmethod
    def _validate_head(head):
        if (head.get('schema_version') != 'CPCSuccessorSegmentHeadV2'
                or any(type(head.get(k)) is not int or head[k] < 0
                       for k in ('segment', 'segment_bytes', 'daily_bytes', 'rows'))
                or (head.get('day') is not None and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', head['day']))
                or (head.get('previous_record_sha256') is not None
                    and not re.fullmatch(r'[0-9a-f]{64}', head['previous_record_sha256']))
                or (head.get('last_batch_sha256') is not None
                    and not re.fullmatch(r'[0-9a-f]{64}', head['last_batch_sha256']))):
            raise ValueError('audit_head_contract_invalid')

    def _path(self, day, segment):
        return self.root/('date='+day)/('segment=%06d.jsonl' % segment)

    def _save_json(self, path, row):
        raw = canonical(row)+b'\n'
        temp = path.with_suffix('.pending')
        with temp.open('wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        sync_directory(self.root)

    def _save_head(self, head):
        self._save_json(self.head_path, dict(head=head, head_sha256=digest(canonical(head))))

    def _clear_batch(self):
        if self.batch_path.exists():
            self.batch_path.unlink()
            sync_directory(self.root)

    def _recover(self):
        head = dict(self.head)
        batch = None
        if self.batch_path.exists():
            if self.batch_path.stat().st_size > 4096:
                raise ValueError('audit_pending_batch_bound')
            batch = json.loads(self.batch_path.read_bytes())
            if (set(batch) != {'before_head_sha256', 'batch_sha256', 'rows'}
                    or type(batch['rows']) is not int or not 1 <= batch['rows'] <= self.max_batch_rows
                    or any(not isinstance(batch[k], str) or not re.fullmatch('[0-9a-f]{64}', batch[k])
                           for k in ('before_head_sha256', 'batch_sha256'))):
                raise ValueError('audit_pending_batch_invalid')
            if (batch['before_head_sha256'] != digest(canonical(head))
                    and head.get('last_batch_sha256') != batch['batch_sha256']):
                raise ValueError('audit_pending_batch_head_mismatch')
        paths = []
        # Only current/later partitions and suffixes; no old JSONL replay.
        for directory in sorted(self.root.glob('date=*')):
            day = directory.name.removeprefix('date=')
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day):
                raise ValueError('audit_partition_identity_invalid')
            if head['day'] is not None and day < head['day']:
                continue
            for path in sorted(directory.glob('segment=*.jsonl')):
                if not re.fullmatch(r'segment=\d{6}\.jsonl', path.name):
                    raise ValueError('audit_segment_identity_invalid')
                segment = int(path.name[8:14])
                if day == head['day'] and segment < head['segment']:
                    continue
                paths.append((day, segment, path))
                if len(paths) > self.max_batch_rows+2:
                    raise ValueError('audit_recovery_file_bound')
        if head['day'] is not None and (not paths or paths[0][:2] != (head['day'], head['segment'])):
            raise ValueError('audit_checkpoint_segment_missing')
        suffix_bytes = recovered = 0
        payloads = []
        for day, segment, path in paths:
            if day != head['day']:
                if segment != 1:
                    raise ValueError('audit_partition_segment_gap')
                head.update(day=day, segment=1, segment_bytes=0, daily_bytes=0)
            elif segment != head['segment']:
                if segment != head['segment']+1:
                    raise ValueError('audit_segment_gap')
                head.update(segment=segment, segment_bytes=0)
            size = path.stat().st_size
            if size < head['segment_bytes'] or size > self.segment_bytes:
                raise ValueError('audit_segment_size_invalid')
            if head['segment_bytes']:
                with path.open('rb') as stream:
                    start = max(0, head['segment_bytes']-self.max_row_bytes)
                    stream.seek(start)
                    anchor = stream.read(head['segment_bytes']-start)
                if not anchor.endswith(b'\n'):
                    raise ValueError('audit_checkpoint_anchor_invalid')
                record = json.loads(anchor.splitlines()[-1])
                claimed = record.pop('record_sha256')
                if claimed != head['previous_record_sha256'] or digest(canonical(record)) != claimed:
                    raise ValueError('audit_checkpoint_anchor_invalid')
            extra = size-head['segment_bytes']
            suffix_bytes += extra
            if suffix_bytes > self.max_recovery_bytes:
                raise ValueError('audit_recovery_byte_bound')
            with path.open('rb') as stream:
                stream.seek(head['segment_bytes'])
                raw = stream.read(extra)
            if raw and not raw.endswith(b'\n'):
                raise ValueError('audit_tail_incomplete_recovery_required')
            for line in raw.splitlines(keepends=True):
                if len(line) > self.max_row_bytes or recovered >= self.max_batch_rows:
                    raise ValueError('audit_recovery_row_bound')
                row = json.loads(line)
                claimed = row.pop('record_sha256')
                if (row.get('previous_record_sha256') != head['previous_record_sha256']
                        or claimed != digest(canonical(row)) or self._day(row) != day):
                    raise ValueError('audit_recovery_chain_invalid')
                head['previous_record_sha256'] = claimed
                payloads.append({k: v for k, v in row.items() if k != 'previous_record_sha256'})
                head['rows'] += 1
                head['segment_bytes'] += len(line)
                head['daily_bytes'] += len(line)
                if head['daily_bytes'] > self.daily_bytes:
                    raise ValueError('audit_recovery_daily_bound')
                recovered += 1
        if recovered:
            if (batch is None or recovered != batch['rows']
                    or digest(canonical(payloads)) != batch['batch_sha256']):
                raise ValueError('audit_incomplete_batch_recovery_required')
            head['last_batch_sha256'] = batch['batch_sha256']
        elif batch is not None and head.get('last_batch_sha256') != batch['batch_sha256']:
            raise ValueError('audit_incomplete_batch_recovery_required')
        if head != self.head:
            # A prior crashed writer may not have fsynced its completed tail.
            for _, _, path in paths:
                descriptor = os.open(path, os.O_RDWR | getattr(os, 'O_BINARY', 0))
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
                sync_directory(path.parent)
            self._save_head(head)
            self.head = head
        self._clear_batch()
        return recovered

    @staticmethod
    def _day(row):
        timestamp = row.get('recorded_at_ms')
        if type(timestamp) is not int or timestamp <= 0:
            raise ValueError('audit_record_time_invalid')
        return datetime.fromtimestamp(timestamp/1000, timezone.utc).date().isoformat()

    def append_batch(self, rows):
        if self.poisoned:
            raise RuntimeError('audit_writer_ambiguous_io_stop_restart_required')
        if not 1 <= len(rows) <= self.max_batch_rows:
            raise ValueError('audit_batch_row_bound')
        batch_hash = digest(canonical(rows))
        if batch_hash == self.head.get('last_batch_sha256'):
            return dict(committed_rows=0, durable_rows=self.head['rows'],
                        last_record_sha256=self.head['previous_record_sha256'], replay='LAST_BATCH_ALREADY_DURABLE')
        head = dict(self.head)
        plans = []
        for payload in rows:
            if 'previous_record_sha256' in payload or 'record_sha256' in payload:
                raise ValueError('audit_payload_cannot_own_chain')
            day = self._day(payload)
            if head['day'] is not None and day < head['day']:
                raise ValueError('audit_partition_clock_regression')
            if day != head['day']:
                head.update(day=day, segment=1, segment_bytes=0, daily_bytes=0)
            chained = dict(payload, previous_record_sha256=head['previous_record_sha256'])
            hashed = digest(canonical(chained))
            line = canonical(dict(chained, record_sha256=hashed))+b'\n'
            if len(line) > min(self.max_row_bytes, self.segment_bytes):
                raise ValueError('audit_record_byte_bound')
            if head['segment_bytes']+len(line) > self.segment_bytes:
                head.update(segment=head['segment']+1, segment_bytes=0)
            if head['segment'] > 999999 or head['daily_bytes']+len(line) > self.daily_bytes:
                raise RuntimeError('audit_daily_budget_stop')
            plans.append((self._path(day, head['segment']), line))
            head.update(segment_bytes=head['segment_bytes']+len(line),
                daily_bytes=head['daily_bytes']+len(line), rows=head['rows']+1,
                previous_record_sha256=hashed)
        head['last_batch_sha256'] = batch_hash
        # Full-batch bounds checked before ANY append. Single owner holds OS lock.
        try:
            self._save_json(self.batch_path, dict(before_head_sha256=digest(canonical(self.head)),
                            batch_sha256=batch_hash, rows=len(rows)))
            groups = {}
            for path, line in plans:
                groups.setdefault(path, []).append(line)
            for path, lines in groups.items():
                path.parent.mkdir(exist_ok=True)
                sync_directory(self.root)
                descriptor = os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o640)
                try:
                    raw = b''.join(lines)
                    if os.write(descriptor, raw) != len(raw):
                        raise OSError('audit_short_write_preserved')
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
                sync_directory(path.parent)
            self._save_head(head)
            self._clear_batch()
        except BaseException:
            self.poisoned = True
            raise
        self.head = head
        return dict(committed_rows=len(rows), durable_rows=head['rows'],
                    last_record_sha256=head['previous_record_sha256'])

    def close(self):
        self.lock.__exit__(None, None, None)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

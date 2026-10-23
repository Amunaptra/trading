"""Inert versioned coverage primitives. No transport or live-policy mutation."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import hashlib
import json

from .entry_admission_v2 import AdmissionBounds, ClosedBarAdmission
from .public_5m_feed_v2 import _identity
from .run_entry_feed_v2 import select_pilot

SCHEMA = 'CPCSuccessorCoverageResourcesV2'


@dataclass(frozen=True)
class CoverageResources:
    schema_version: str = SCHEMA
    symbols: int = 32
    retained_bars: int = 24
    batch_size: int = 4
    max_close_delay_ms: int = 15000
    queue_rows: int = 256
    queue_bytes: int = 8388608
    reserved_close_rows: int = 64
    reserved_close_bytes: int = 1048576
    segment_bytes: int = 67108864
    daily_bytes: int = 268435456
    audit_batch_rows: int = 32
    audit_flush_seconds: float = .025
    context_workers: int = 1
    audit_workers: int = 1
    network_workers: int = 2
    max_market_pairs_per_minute: int = 6
    runtime_authority: str = 'NONE'
    execution_authority: str = 'NONE'
    orders_enabled: bool = False
    eligible_for_execution: bool = False

    def __post_init__(self):
        # One explicit, sealed resource version; not a numeric gate-tuning API.
        expected = type(self).__dataclass_fields__
        if any(type(getattr(self, key)) is not type(field.default)
               or getattr(self, key) != field.default for key, field in expected.items()):
            raise ValueError('coverage_resources_version_or_bounds_invalid')

    def admission(self, symbols):
        if len(symbols) != self.symbols:
            raise ValueError('coverage_membership_count_invalid')
        return ClosedBarAdmission(symbols, AdmissionBounds(max_symbols=self.symbols,
            retained_bars=self.retained_bars, batch_size=self.batch_size,
            max_close_delay_ms=self.max_close_delay_ms))

    @classmethod
    def from_policy(cls, policy):
        if not isinstance(policy, dict) or set(policy) != set(cls.__dataclass_fields__):
            raise ValueError('coverage_policy_fields_invalid')
        return cls(**policy)


@dataclass(frozen=True)
class CoverageResources64(CoverageResources):
    """Approved capacity step, not a change to the entry strategy."""
    schema_version: str = 'CPCSuccessorCoverageResourcesV2Capacity64'
    symbols: int = 64
    queue_rows: int = 512
    reserved_close_rows: int = 128
    reserved_close_bytes: int = 2097152
    daily_bytes: int = 536870912
    network_workers: int = 4
    max_market_pairs_per_minute: int = 16


@dataclass(frozen=True)
class CoverageResources63(CoverageResources64):
    """Same capacity/budgets; one approved settling member removed."""
    schema_version: str = 'CPCSuccessorCoverageResourcesV2Survivors63'
    symbols: int = 63


@dataclass(frozen=True)
class CoverageResourcesFull(CoverageResources):
    """Full scope with fixed resource ceilings; only actual membership varies."""
    schema_version: str = 'CPCSuccessorCoverageResourcesV2FullUniverse'
    symbols: int = 1024
    max_symbols: int = 1024
    queue_rows: int = 8192
    queue_bytes: int = 33554432
    reserved_close_rows: int = 4096
    reserved_close_bytes: int = 16777216
    daily_bytes: int = 4294967296
    context_workers: int = 2
    network_workers: int = 4
    max_market_pairs_per_minute: int = 64

    def __post_init__(self):
        for key, field in type(self).__dataclass_fields__.items():
            value = getattr(self, key)
            if type(value) is not type(field.default) or (key != 'symbols' and value != field.default):
                raise ValueError('coverage_resources_version_or_bounds_invalid')
        if not 1 <= self.symbols <= self.max_symbols:
            raise ValueError('coverage_full_membership_count_invalid')


def resource_profile(policy):
    if policy.get('schema_version') == CoverageResourcesFull.schema_version:
        return CoverageResourcesFull.from_policy(policy)
    if policy.get('schema_version') == CoverageResources63.schema_version:
        return CoverageResources63.from_policy(policy)
    cls = (CoverageResources64 if policy.get('schema_version') ==
           CoverageResources64.schema_version else CoverageResources)
    return cls.from_policy(policy)


def coverage_membership(universe, retained, at_ms, resources=CoverageResources()):
    """Retain exact deployed12, add20 lexical quantiles from remaining Public names."""
    # Reuse existing bounded universe/time/weight validation, not its shortlist.
    _, limit = select_pilot(universe, 12, at_ms)
    retained = tuple(retained)
    if len(retained) != 12 or len(set(retained)) != 12:
        raise ValueError('coverage_retained_membership_invalid')
    names = universe['symbols']
    for symbol in retained:
        _identity(symbol)
        if symbol not in names:
            raise ValueError('coverage_retained_symbol_not_current_public')
    remainder = [name for name in names if name not in retained]
    extra_count = resources.symbols-len(retained)
    if len(remainder) < extra_count:
        raise ValueError('coverage_public_universe_too_small')
    extra = [remainder[i*len(remainder)//extra_count] for i in range(extra_count)]
    selected = tuple(sorted((*retained, *extra)))
    resources.admission(selected)
    payload = dict(schema_version='CPCSuccessorCoverageMembershipV2', symbols=selected,
        retained_symbols=tuple(sorted(retained)), added_symbols=tuple(sorted(extra)),
        source_received_at_ms=universe['received_at_ms'], selected_at_ms=at_ms,
        selection='RETAIN_DEPLOYED12_PLUS20_PUBLIC_LEXICAL_QUANTILES',
        universe_sha256=hashlib.sha256(json.dumps(names).encode()).hexdigest(),
        host_weight_limit=limit, runtime_authority='NONE', execution_authority='NONE',
        eligible_for_execution=False, orders_enabled=False)
    payload['membership_sha256'] = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return payload


class ReservedAuditQueue:
    """Single event-loop owner; byte accounting includes acquired/uncommitted rows.

    Background context/history cannot consume the closed-event reserve. Payloads
    are serialized at admission, so caller mutation cannot enlarge queued data.
    Overflow is an explicit owner stop; no drop or unbounded disk spill.
    """
    def __init__(self, resources=CoverageResources()):
        self.resources = resources
        self.queue = asyncio.Queue(maxsize=resources.queue_rows)
        self.rows = self.bytes = self.high_rows = self.high_bytes = 0
        self.held_batch = None
        self.acquiring = False

    def put_nowait(self, row, *, closed_event=False):
        raw = json.dumps(row, sort_keys=True, separators=(',', ':'),
                         ensure_ascii=False, allow_nan=False).encode()
        size = len(raw)+256  # Conservative hash-envelope overhead.
        row_limit = self.resources.queue_rows-(0 if closed_event else self.resources.reserved_close_rows)
        byte_limit = self.resources.queue_bytes-(0 if closed_event else self.resources.reserved_close_bytes)
        if size > 1000000 or self.rows+1 > row_limit or self.bytes+size > byte_limit:
            raise RuntimeError('coverage_audit_backpressure_stop')
        self.queue.put_nowait((raw, size))
        self.rows += 1
        self.bytes += size
        self.high_rows = max(self.high_rows, self.rows)
        self.high_bytes = max(self.high_bytes, self.bytes)

    async def get_batch(self):
        if self.acquiring:
            raise RuntimeError('coverage_audit_requires_single_consumer')
        if self.held_batch is not None:
            return self.held_batch
        self.acquiring = True
        try:
            self.held_batch = [await self.queue.get()]
            deadline = asyncio.get_running_loop().time()+self.resources.audit_flush_seconds
            while len(self.held_batch) < self.resources.audit_batch_rows:
                remaining = deadline-asyncio.get_running_loop().time()
                if remaining <= 0:
                    break
                try:
                    self.held_batch.append(self.queue.get_nowait())
                except asyncio.QueueEmpty:
                    # No nested cancellable Queue.get task may pop/discard a row.
                    await asyncio.sleep(min(.001, remaining))
            return self.held_batch
        finally:
            # Cancellation after acquire retains rows for the drain/retry owner.
            self.acquiring = False

    def committed(self, items):
        # Called only AFTER append/fsync + durable writer checkpoint succeeds.
        if items is not self.held_batch or self.acquiring:
            raise RuntimeError('coverage_audit_commit_identity_invalid')
        for _, size in items:
            self.queue.task_done()
            self.rows -= 1
            self.bytes -= size
        self.held_batch = None

    def snapshot(self):
        return dict(queued_rows=self.queue.qsize(), uncommitted_rows=self.rows,
            uncommitted_bytes=self.bytes, high_water_rows=self.high_rows,
            high_water_bytes=self.high_bytes, max_rows=self.resources.queue_rows,
            max_bytes=self.resources.queue_bytes, reserved_close_rows=self.resources.reserved_close_rows)


class OwnedPools:
    """Explicit 1context/1audit/2network ownership, bounded pending submissions.

    A bootstrap call can occupy only ONE network slot and is declined while
    market work exists. An already-started HTTP call is not preempted; existing
    transport timeout still applies. Caller must defer history on False.
    """
    def __init__(self, resources=CoverageResources()):
        self.executors = {name: ThreadPoolExecutor(max_workers=count, thread_name_prefix='coverage-'+name)
            for name, count in (('context', resources.context_workers),
                                ('audit', resources.audit_workers), ('network', resources.network_workers))}
        self.slots = {name: asyncio.Semaphore(count) for name, count in
                      (('context', resources.context_workers), ('audit', resources.audit_workers),
                       ('network', resources.network_workers))}
        self.history_busy = False

    async def call(self, lane, function, *args):
        async with self.slots[lane]:
            loop = asyncio.get_running_loop()
            # Shield retains capacity until the underlying thread truly exits.
            future = loop.run_in_executor(self.executors[lane], function, *args)
            try:
                return await asyncio.shield(future)
            except asyncio.CancelledError:
                while not future.done():
                    try:
                        await asyncio.shield(future)
                    except asyncio.CancelledError:
                        continue
                raise

    async def history(self, function, symbol, *, market_waiting):
        if self.history_busy or market_waiting():
            return False, None
        self.history_busy = True
        try:
            return True, await self.call('network', function, symbol)
        finally:
            self.history_busy = False

    def close(self):
        for executor in self.executors.values():
            executor.shutdown(wait=True, cancel_futures=True)

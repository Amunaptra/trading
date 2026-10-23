"""Versioned32 worker integration. Inert until separately deployed/started.

Reuse the pilot's bounded WS adapter and pure entry/market contracts, NOT its
12-symbol constructor/validators. Own strict32 resources, membership, pools,
cohort, runtime and cold writer. Publishes bounded inert signal drafts; no orders.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter, OrderedDict, deque
from copy import deepcopy
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import signal
import tempfile
import time

from .coverage_resources_v2 import CoverageResources, CoverageResourcesFull, resource_profile, OwnedPools, ReservedAuditQueue
from .coverage_cohort_v2 import CoverageCohort
from .segmented_audit_v2 import SegmentedAuditWriter, canonical
from .entry_admission_v2 import evaluate_closed_work
from .entry_context_v2 import capture_closed_context
from .entry_market_capture_v2 import MarketReadFailure
from .entry_market_join_v2 import join_entry_market
from .entry_market_scheduler_v2 import validate_market_policy
from .signal_plan_v2 import prepare_signal_plan
from .signal_outbox_v2 import SignalPlanOutbox
from .history_recovery_v1 import history_profile
from .run_entry_feed_v2 import (EntryFeedPilot, FIVE, HOUR, PublicBackoff,
    capture_history, encode_barrier_archive, now_ms, select_pilot)
from .run_structure_sweep import _atomic_json
from .worker_runtime import WriterLock
from .coverage_survivor63_contract import SELECTION, validate_survivor63
from .public_5m_feed_v2 import public_stream_url, closed_ws_receipt
from .aggressor_flow_observations_v2 import archive_work_observations
from .full_universe_contract_v2 import (FULL_SCHEMA, FULL_OUTBOX_PLANS, FULL_OUTBOX_BYTES,
    FULL_STATUS_BYTES, validate_full_universe, current_public_universe)

FEED = dict(schema_version='CPCSuccessorCoverageFeedPolicyV2',
    runtime_authority='NONE', execution_authority='NONE', orders_enabled=False,
    eligible_for_execution=False, rest_request_interval_seconds=5.1,
    rest_requests_per_rolling_minute=12, host_weight_headroom_fraction=.7,
    context_retry_seconds=5, publish_seconds=5, ws_idle_seconds=30)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def bounded_json(path, limit=1048576):
    with Path(path).open('rb') as stream:
        raw = stream.read(limit+1)
    if len(raw) > limit:
        raise ValueError('coverage_json_resource_bound')
    return json.loads(raw)


def validate_membership(manifest, resources, *, at_ms):
    if isinstance(resources, CoverageResourcesFull):
        symbols = validate_full_universe(manifest)
        if manifest['selected_at_ms'] > at_ms:
            raise ValueError('coverage_membership_age_invalid')
        resources.admission(symbols)
        return symbols
    if resources.symbols == 63:
        validate_survivor63(manifest)
    body = {k: v for k, v in manifest.items() if k != 'membership_sha256'}
    if (manifest.get('schema_version') != 'CPCSuccessorCoverageMembershipV2'
            or digest(body) != manifest.get('membership_sha256')
            or any(manifest.get(k) != 'NONE' for k in ('runtime_authority', 'execution_authority'))
            or any(manifest.get(k) is not False for k in ('orders_enabled', 'eligible_for_execution'))
            or manifest.get('selection') != ('RETAIN_DEPLOYED12_PLUS20_PUBLIC_LEXICAL_QUANTILES'
                if resources.symbols == 32 else SELECTION if resources.symbols == 63
                else 'RETAIN_DEPLOYED32_PLUS32_HISTORY_DEMO_ELIGIBLE_LEXICAL_QUANTILES')):
        raise ValueError('coverage_membership_seal_or_authority_invalid')
    for key in ('selected_at_ms', 'source_received_at_ms'):
        # Sealed membership is durable across restarts; only the CURRENT Public
        # universe (CLI) must be fresh. Never reroll or expire original selection.
        if type(manifest.get(key)) is not int or not 0 < manifest[key] <= at_ms:
            raise ValueError('coverage_membership_age_invalid')
    if manifest['source_received_at_ms'] > manifest['selected_at_ms']:
        raise ValueError('coverage_membership_age_invalid')
    symbols = tuple(manifest['symbols'])
    retained, added = tuple(manifest['retained_symbols']), tuple(manifest['added_symbols'])
    retained_count = 12 if resources.symbols == 32 else 31 if resources.symbols == 63 else 32
    added_count = resources.symbols-retained_count
    if (symbols != tuple(sorted(set(symbols))) or len(retained) != retained_count or len(added) != added_count
            or len(set(retained)) != retained_count or len(set(added)) != added_count or set(retained) & set(added)
            or set(symbols) != set(retained) | set(added)
            or type(manifest.get('host_weight_limit')) is not int or manifest['host_weight_limit'] <= 0):
        raise ValueError('coverage_membership_identity_invalid')
    resources.admission(symbols)
    return symbols


def prepare_context(reader, root, symbol, decision, cutoff):
    value = reader(root, symbol, decision, cutoff)
    # Bound the in-memory context too, not only its compressed audit envelope.
    if len(canonical(value)) > 2000000:
        raise ValueError('coverage_context_memory_bound')
    return value, encode_barrier_archive(value[1])


def validate_contracts(feed_policy, entry_policy, market_policy, resources=CoverageResources()):
    if feed_policy != FEED or any(type(feed_policy[k]) is not type(v) for k, v in FEED.items()):
        raise ValueError('coverage_feed_policy_version_invalid')
    if (entry_policy.get('schema_version') != 'CPCSuccessorEntryWindowPolicyV2'
            or any(entry_policy.get(k) != 'NONE' for k in ('runtime_authority', 'execution_authority'))
            or entry_policy.get('eligible_for_execution') is not False):
        raise ValueError('coverage_entry_authority_invalid')
    validate_market_policy(market_policy)
    if (market_policy['max_inflight'] != resources.network_workers
            or market_policy['max_captures_per_minute'] != resources.max_market_pairs_per_minute
            or market_policy['diagnostic_notional_usdt'] != 100):
        raise ValueError('coverage_market_contract_changed')


def publish_status(path, status, limit=1048576, compact=False):
    # Bound the bytes actually emitted, not canonical size followed by an
    # indented writer. Rich full-universe rows otherwise fit the producer's
    # check but exceed the UI consumer's exact 1 MiB disk-read bound.
    raw = (canonical(status)+b'\n' if compact else
           (json.dumps(status,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode())
    if limit not in (1048576, FULL_STATUS_BYTES) or len(raw) > limit:
        raise RuntimeError('coverage_hot_status_byte_bound')
    if not compact:
        _atomic_json(path, status)
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, pending = tempfile.mkstemp(prefix=path.name+'.',dir=path.parent)
    try:
        with os.fdopen(descriptor,'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(pending,path)
    finally:
        if os.path.exists(pending):
            os.unlink(pending)


def compact_ui_status(snapshot):
    """Pure all-symbol UI projection; detailed source evidence is unchanged."""
    value = deepcopy(snapshot)
    for row in value['latest_results'].values():
        results = row['results']
        compact = {}
        for side in ('long','short'):
            if side not in results:
                continue
            compact[side] = {k:v for k,v in results[side].items() if k in
                ('status','reason_codes','regime_context','pattern_observed','signal_close_time',
                 'symbol','side','work_close_time','runtime_authority','execution_authority',
                 'eligible_for_execution')}
            if isinstance(compact[side].get('regime_context'),dict):
                compact[side]['regime_context'] = {k:v for k,v in
                    compact[side]['regime_context'].items() if k in ('direction','confidence')}
        if 'source' in results:
            compact['source'] = {k:v for k,v in results['source'].items() if k in ('status','reason_codes')}
        row['results'] = compact
    for row in value['market_scheduler']['latest_results'].values():
        for side,joined in row.get('joins',{}).items():
            row['joins'][side] = {k:v for k,v in joined.items() if k in
                ('status','reason_codes','current_geometry','cost')}
            if isinstance(row['joins'][side].get('cost'),dict):
                row['joins'][side]['cost'] = {k:v for k,v in joined['cost'].items() if k in
                    ('symbol','side','runtime_authority','execution_authority','eligible_for_execution',
                     'estimated_cost_r','cost_adjusted_target_r')}
            if isinstance(row['joins'][side].get('current_geometry'),dict):
                row['joins'][side]['current_geometry'] = {k:v for k,v in joined['current_geometry'].items()
                    if k in ('entry_vwap','stop_price','target_price','entry_extension_r',
                             'remaining_target_space_r')}
    value['snapshot_projection'] = 'BOUNDED_ALL_SYMBOL_UI_NO_FULL_JOIN_EVIDENCE'
    return value


class CoverageWorker(EntryFeedPilot):
    """Reuse ONLY unchanged WS/pause/shared-budget methods from the old owner.

    Explicit32 initialization does not invoke/bypass the pilot12 validator;
    separate schema is strict. Nothing imports this class from the live pilot.
    """
    def __init__(self, root, resources, feed_policy, entry_policy, market_policy, membership,
                 *, clock=now_ms, monotonic=time.monotonic,
                 context_reader=capture_closed_context, history_reader=capture_history,
                 connect_factory=None, market_capture=None, source_budget=None,
                 public_membership_reader=None):
        validate_contracts(feed_policy, entry_policy, market_policy, resources)
        if market_capture is None:
            raise ValueError('coverage_readonly_market_owner_required')
        self.resources = resources
        self.full_universe = isinstance(resources, CoverageResourcesFull)
        self.clock, self.monotonic = clock, monotonic
        self.symbols = validate_membership(membership, resources, at_ms=clock())
        self.membership = deepcopy(membership)
        self.weight_limit = membership['host_weight_limit']
        self.root = Path(root).resolve()
        self.runtime = self.root/'research_lab/runtime/entry_v2_coverage'
        self.lake = self.root/'data_lake/cpc_successor/entry_v2_coverage'
        self.policy, self.entry_policy, self.market_policy = deepcopy(feed_policy), deepcopy(entry_policy), deepcopy(market_policy)
        self.policy_hash, self.entry_policy_hash = digest(feed_policy), digest(entry_policy)
        self.market_policy_hash = digest(market_policy)
        self.context_reader, self.history_reader = context_reader, history_reader
        self.connect_factory, self.capture = connect_factory, market_capture
        self.public_membership_reader = public_membership_reader
        self.inactive_symbols = {}
        self.unapproved_public_symbols = []
        self.history_errors, self.history_retry_at = {}, {}
        self.source_budget = source_budget or self.shared_budget_available
        self.core = resources.admission(self.symbols)
        self.cohort = CoverageCohort(self.symbols, clock=clock, monotonic=monotonic, resources=resources)
        self.audit_queue = ReservedAuditQueue(resources)
        self.writer = SegmentedAuditWriter(self.lake, segment_bytes=resources.segment_bytes,
            daily_bytes=resources.daily_bytes, max_batch_rows=resources.audit_batch_rows)
        self.pools = OwnedPools(resources)
        self.started = clock()
        self.counts = Counter()
        self.stop, self.work_ready = asyncio.Event(), asyncio.Event()
        self.contexts, self.context_errors, self.context_retry_at = {}, {}, {}
        self.repairs = OrderedDict((symbol, 'STARTUP_HISTORY') for symbol in self.symbols)
        self.seeded = set()
        self.last_frames, self.last_closes, self.last_results = {}, {}, {}
        self.connected = self.acked = False
        self.connected_at = self.last_error = self.rest_error = self.weight_used = None
        self.socket_shards = None
        self.history_policy = history_profile(full_universe=self.full_universe)
        self.request_starts = deque(maxlen=self.history_policy['requests_per_rolling_minute'])
        self.rest_retry_until = self.rest_next = self.market_backoff_until = 0.
        self.jobs, self.market_latest = {}, {}
        self.signal_outbox = SignalPlanOutbox(self.runtime/'signal_plans.json',
            membership_sha256=membership['membership_sha256'],
            entry_policy_sha256=self.entry_policy_hash, clock_fn=clock,
            **(dict(max_plans=FULL_OUTBOX_PLANS, max_bytes=FULL_OUTBOX_BYTES) if self.full_universe else {}))
        self.signal_publication = dict(state='NOT_YET_PUBLISHED', consumer_state='V4_DISPATCH_NOT_ACTIVE',
                                      orders_enabled=False)
        self.shutdown_reason = None
        self.history_checkpoint = dict(state='NOT_LOADED' if self.full_universe else 'DISABLED_LEGACY',
            restored_symbols=0, rejected_symbols=0, last_save_at_ms=None, error_code=None)
        self.checkpoint_signature = None

    def checkpoint_contract(self):
        return dict(membership_sha256=self.membership['membership_sha256'],
            entry_policy_sha256=self.entry_policy_hash, feed_policy_sha256=self.policy_hash,
            retained_bars=self.core.bounds.retained_bars)

    async def restore_history_checkpoint(self):
        if not self.full_universe:
            return
        from .history_checkpoint_v2 import read_checkpoint
        try:
            at = self.clock()
            value = await self.pools.call('audit', partial(read_checkpoint,
                self.runtime/'history_checkpoint.json', as_of_ms=at, **self.checkpoint_contract()))
            result = self.core.restore_history(value['histories'], as_of_ms=self.clock())
            for symbol in result['restored_symbols']:
                self.repairs.pop(symbol, None)
                self.seeded.add(symbol)
            self.history_checkpoint.update(state='RESTORED',
                restored_symbols=len(result['restored_symbols']),
                rejected_symbols=len(result['rejected_symbols']),
                error_code=None, loaded_save_at_ms=value['saved_at_ms'])
        except FileNotFoundError:
            self.history_checkpoint.update(state='CACHE_MISS', error_code='checkpoint_not_found')
        except (ValueError, OSError, TypeError, RecursionError) as exc:
            self.history_checkpoint.update(state='CACHE_REJECTED', error_code=type(exc).__name__)
        self.audit('HISTORY_CHECKPOINT_RESTORE', result=dict(self.history_checkpoint))

    async def save_history_checkpoint(self, *, force=False):
        if not self.full_universe:
            return
        # No hot-path persistence: give closed-event evaluation, market reads
        # and durable evidence priority. No extra network lane/request exists.
        if not force and (not 20000 <= self.clock() % FIVE < FIVE-5000
                or self.cohort.pending or self.cohort.inflight or self.jobs
                or self.audit_queue.rows):
            return
        counts = self.core.snapshot()['counters']
        signature = (self.counts['closed_events'], counts.get('history_seeded_or_repaired', 0),
                     counts.get('conflicting_history', 0))
        if not force and signature == self.checkpoint_signature:
            return
        from .history_checkpoint_v2 import save_checkpoint
        # Single owner copies before giving anything to a thread. Persistence
        # cannot race with an ingest/seed mutation of those original objects.
        histories = self.core.export_history()
        if not histories:
            return  # Never erase the prior useful cache with an empty startup.
        at = self.clock()
        try:
            size = await self.pools.call('audit', partial(save_checkpoint,
                self.runtime/'history_checkpoint.json', histories, saved_at_ms=at,
                **self.checkpoint_contract()))
            self.checkpoint_signature = signature
            self.history_checkpoint.update(last_save_at_ms=at, saved_symbols=len(histories),
                saved_bytes=size, save_error_code=None)
        except (ValueError, OSError, TypeError, RecursionError) as exc:
            self.history_checkpoint['save_error_code'] = type(exc).__name__
            self.counts['history_checkpoint_save_failures'] += 1

    async def history_checkpoint_loop(self):
        while not self.stop.is_set():
            await self.save_history_checkpoint()
            await self.pause(30)

    def audit(self, kind, **data):
        row = dict(schema_version='CPCSuccessorCoverageAuditV2', kind=kind,
            recorded_at_ms=self.clock(), runtime_authority='NONE', execution_authority='NONE',
            eligible_for_execution=False, orders_enabled=False,
            membership_sha256=self.membership['membership_sha256'],
            policy_sha256=self.policy_hash, entry_policy_sha256=self.entry_policy_hash, **data)
        self.audit_queue.put_nowait(row, closed_event=kind in ('LIVE_CLOSED_RECEIPT', 'PATTERN_EVALUATION'))

    def process_closed(self, row):
        """WS receive does NOT evaluate, freeze context, fetch HTTP or write disk."""
        if row['symbol'] in self.inactive_symbols:
            self.counts['inactive_symbol_closed_events_ignored'] += 1
            return
        outcome = self.core.ingest(row, as_of_ms=self.clock())
        symbol = row['symbol']
        self.last_closes[symbol] = max(self.last_closes.get(symbol, 0), row['close_time'])
        self.counts['closed_events'] += 1
        self.audit('LIVE_CLOSED_RECEIPT', receipt=row, admission=outcome)
        if outcome['status'] == 'UNAVAILABLE':
            self.repairs[symbol] = 'CONFLICT_OR_GAP'
        self.work_ready.set()

    async def websocket_loop(self):
        if not self.full_universe:
            return await super().websocket_loop()
        factory = self.connect_factory
        if factory is None:
            from websockets.asyncio.client import connect
            factory = connect
        from .public_socket_shards_v2 import PublicSocketShards
        self.socket_shards = PublicSocketShards(self.symbols, connect=factory,
            clock=self.clock, pause=self.pause, stop=self.stop, on_closed=self.process_closed,
            on_state=self.socket_state, audit=self.audit, counters=self.counts,
            idle_seconds=self.policy['ws_idle_seconds'])
        await self.socket_shards.run()

    def socket_state(self, snapshot, *, symbol=None, received_at_ms=None):
        if symbol is not None:
            self.last_frames[symbol] = received_at_ms
            return
        was_connected = self.connected
        self.connected = snapshot['connected_count'] == snapshot['connection_count']
        self.acked = snapshot['acknowledged_count'] == snapshot['connection_count']
        if self.connected and not was_connected:
            self.connected_at = self.clock()
        self.last_error = next((s['error'] for s in snapshot['connections']
                                if not s['acknowledged'] and s['error']), None)

    async def pattern_loop(self):
        while not self.stop.is_set():
            await self.work_ready.wait()
            self.work_ready.clear()
            while not self.stop.is_set():
                batch = self.core.take_batch(as_of_ms=self.clock())
                if not batch:
                    break
                for work in batch:
                    symbol = work['symbol']
                    if symbol in self.inactive_symbols:
                        continue
                    structures, barriers = self.contexts.get((symbol, work['decision_time']), ({}, {}))
                    if work['status'] != 'CLOSED_BAR_WORK_READY':
                        result = {'source': work}
                        self.repairs[symbol] = 'SOURCE_UNAVAILABLE'
                    else:
                        try:
                            result = evaluate_closed_work(work, structures=structures, barriers=barriers,
                                policy=self.entry_policy, as_of_ms=self.clock(),
                                max_close_delay_ms=self.resources.max_close_delay_ms)
                        except ValueError as exc:
                            result = {'source': dict(status='UNAVAILABLE', reason_codes=[str(exc)])}
                        self.counts['closed_work_evaluated'] += 1
                    admission = self.enqueue_market(work, structures, barriers, result)
                    self.last_results[symbol] = dict(close_time=work['close_time'],
                        evaluated_at_ms=self.clock(), close_to_evaluation_ms=self.clock()-work['close_time'],
                        results=result, market_admission=admission)
                    # Ancillary evidence uses the same bounded cold audit record,
                    # never feeds entry geometry, market admission or the outbox.
                    participation = None
                    if work['status'] == 'CLOSED_BAR_WORK_READY':
                        try:
                            participation = archive_work_observations(work,
                                as_of_ms=self.clock(),max_close_delay_ms=self.resources.max_close_delay_ms)
                            self.counts['flow_work_evidence_recorded'] += 1
                        except (ValueError, TypeError, KeyError) as exc:
                            participation = dict(status='UNAVAILABLE',error_code=str(exc),
                                runtime_authority='NONE',execution_authority='NONE')
                            self.counts['flow_work_evidence_unavailable'] += 1
                    self.audit('PATTERN_EVALUATION', symbol=symbol,
                        aggressor_flow_evidence=participation, **self.last_results[symbol])
                    for side in ('long', 'short'):
                        status = result.get(side, {}).get('status')
                        if status:
                            self.counts[side+'_'+status] += 1
                self.counts['pattern_batches'] += 1
                await asyncio.sleep(0)  # <=4 evaluated per event-loop turn.

    async def contexts_loop(self):
        while not self.stop.is_set():
            decision = (self.clock()//HOUR)*HOUR-1
            self.contexts = {k: v for k, v in self.contexts.items() if k[1] >= decision-HOUR}
            async def prepare_symbol(symbol):
                if decision != (self.clock()//HOUR)*HOUR-1:
                    return  # Do not finish obsolete preparation after hour rollover.
                key = (symbol, decision)
                if (symbol in self.inactive_symbols or key in self.contexts
                        or self.context_retry_at.get(symbol, 0) > self.clock()):
                    return
                cutoff = self.clock()
                try:
                    value, archive = await self.pools.call('context', prepare_context,
                        self.context_reader, self.root, symbol, decision, cutoff)
                    self.audit('CONTEXT_FROZEN', symbol=symbol, decision_time=decision,
                        receipt_cutoff_ms=cutoff, structures=value[0], **archive)
                    self.contexts[key] = value
                    self.context_errors.pop(symbol, None)
                    self.counts['contexts_captured'] += 1
                except (ValueError, OSError) as exc:
                    self.context_errors[symbol] = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                    self.context_retry_at[symbol] = self.clock()+(60000 if self.full_universe else 5000)
            for offset in range(0, len(self.symbols), self.resources.context_workers):
                await asyncio.gather(*(prepare_symbol(s) for s in
                    self.symbols[offset:offset+self.resources.context_workers]))
                if decision != (self.clock()//HOUR)*HOUR-1:
                    break
            await self.pause(1)

    def reconcile_public_membership(self, universe):
        """Never change the deployed seal; isolate removed members explicitly."""
        names, limit = current_public_universe(universe, self.clock())
        if limit != self.weight_limit:
            raise ValueError('coverage_public_weight_contract_changed')
        current = set(names)
        inactive = {s: 'NO_LONGER_CURRENT_PUBLIC_TRADING_PERPETUAL'
                    for s in self.symbols if s not in current}
        for symbol in inactive:
            self.repairs.pop(symbol, None)
            self.contexts = {k:v for k,v in self.contexts.items() if k[0] != symbol}
            if symbol in self.jobs:
                self.finish_market(self.jobs.pop(symbol), 'UNAVAILABLE', ['symbol_no_longer_public_trading'])
            self.cohort.pending.pop(symbol, None)
        for symbol in set(self.inactive_symbols)-set(inactive):
            self.repairs[symbol] = 'RETURNED_PUBLIC_TRADING_REPAIR_REQUIRED'
            self.seeded.discard(symbol)
        self.inactive_symbols = inactive
        self.unapproved_public_symbols = sorted(current-set(self.symbols))

    async def public_membership_loop(self):
        while not self.stop.is_set():
            try:
                universe = await self.pools.call('context', self.public_membership_reader)
                self.reconcile_public_membership(universe)
                self.context_errors.pop('_public_universe', None)
            except (ValueError, OSError) as exc:
                self.context_errors['_public_universe'] = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            await self.pause(60)

    async def history_loop(self):
        while not self.stop.is_set():
            mono = self.monotonic()
            while self.request_starts and mono-self.request_starts[0] >= 60:
                self.request_starts.popleft()
            if (not self.repairs or mono < max(self.rest_next, self.rest_retry_until)
                    or len(self.request_starts) >= self.history_policy['requests_per_rolling_minute'] or not self.source_budget()
                    or self.cohort.pending or self.cohort.inflight):
                await self.pause(.25)
                continue
            available = [s for s in self.repairs if s not in self.inactive_symbols
                         and self.history_retry_at.get(s, 0) <= self.clock()]
            if not available:
                await self.pause(.25)
                continue
            symbol = available[0]
            reason = self.repairs[symbol]

            self.request_starts.append(mono)
            self.rest_next = mono+self.history_policy['request_interval_seconds']
            self.counts['public_history_get_attempts'] += 1
            try:
                accepted, observation = await self.pools.history(self.history_reader, symbol,
                    market_waiting=lambda: bool(self.cohort.pending or self.cohort.inflight))
                if not accepted:
                    self.request_starts.pop()
                    self.rest_next = mono
                    self.counts['public_history_get_attempts'] -= 1
                    await self.pause(.05)
                    continue
                self.weight_used = observation['host_weight_used']
                if self.weight_used >= self.weight_limit*.7:
                    self.rest_retry_until = self.monotonic()+60
                    self.rest_error = 'host_weight_headroom_low'
                else:
                    self.rest_error = None
                self.audit('REST_HISTORY_OBSERVATION', symbol=symbol, reason=reason, **observation)
                self.core.seed(symbol, observation['receipts'], as_of_ms=self.clock())
                self.seeded.add(symbol)
                self.repairs.pop(symbol, None)
                self.history_errors.pop(symbol, None)
            except (ValueError, OSError) as exc:
                self.rest_error = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                if not self.full_universe or isinstance(exc, PublicBackoff):
                    self.rest_retry_until = self.monotonic()+(exc.seconds if isinstance(exc, PublicBackoff) else 60)
                else:
                    # One bad/new/delisted contract cannot monopolize bootstrap.
                    self.history_errors[symbol] = self.rest_error
                    self.history_retry_at[symbol] = self.clock()+60000
                    self.repairs.move_to_end(symbol)
                self.audit('HISTORY_UNAVAILABLE', symbol=symbol, error_code=self.rest_error)
            await self.pause(.05)

    def enqueue_market(self, work, structures, barriers, results):
        sides = [side for side in ('long', 'short') if results.get(side, {}).get('status') == 'ENTRY_WINDOW_OBSERVED'
                 and results[side].get('pattern_observed') is True]
        if not sides:
            return 'NO_STRUCTURALLY_ADMISSIBLE_WINDOW'
        status = self.cohort.offer(work['symbol'], work['close_time'])
        self.reconcile_pending()
        if status != 'PENDING_CURRENT_COHORT':
            return status
        job = deepcopy(dict(symbol=work['symbol'], close_time=work['close_time'], sides=sides,
            receipts=work['receipts'], structures={s: structures[s] for s in sides},
            barriers={s: barriers[s] for s in sides}, deferred=False))
        job['job_id'] = digest([job['symbol'], job['close_time'], work['source']['source_evidence_id'],
                                self.membership['membership_sha256'], self.market_policy_hash])
        self.jobs[job['symbol']] = job
        self.audit('MARKET_JOB_QUEUED', symbol=job['symbol'], close_time=job['close_time'],
            job_id=job['job_id'], sides=sides)  # Frozen source already in audit/context archive.
        return status

    def finish_market(self, job, status, reasons, **data):
        row = dict(symbol=job['symbol'], close_time=job['close_time'], job_id=job['job_id'],
            status=status, reason_codes=reasons, completed_at_ms=self.clock(), **data)
        self.counts['market_'+status] += 1
        self.market_latest[job['symbol']] = {k: v for k, v in row.items() if k != 'market'}
        self.audit('MARKET_JOB_RESULT', result=row)

    def reconcile_pending(self):
        for symbol, job in list(self.jobs.items()):
            if self.cohort.pending.get(symbol) != job['close_time']:
                self.jobs.pop(symbol)
                self.finish_market(job, 'EXPIRED', ['original_close_expired_or_superseded'])

    def observe_weights(self, counts):
        for key in ('public_depth_get_attempts', 'demo_commission_get_attempts'):
            self.counts[key] += counts.get(key, 0)
        if any(counts.get(k, 0) >= self.weight_limit*.7 for k in ('public_host_weight_used', 'demo_host_weight_used')):
            self.market_backoff_until = max(self.market_backoff_until, self.monotonic()+60)
            self.rest_retry_until = max(self.rest_retry_until, self.monotonic()+60)

    async def consume_market(self):
        admitted = self.cohort.take(source_budget_available=(self.source_budget()
            and self.monotonic() >= max(self.market_backoff_until, self.rest_retry_until)))
        job = self.jobs.pop(admitted['symbol']) if admitted['status'] == 'MARKET_PAIR_ADMITTED' else None
        self.reconcile_pending()
        if admitted['status'] == 'RESOURCE_DEFERRED':
            for job in self.jobs.values():
                if not job['deferred']:
                    job['deferred'] = True
                    self.counts['market_RESOURCE_DEFERRED'] += 1
                    self.audit('MARKET_RESOURCE_DEFERRED', symbol=job['symbol'], job_id=job['job_id'],
                        close_time=job['close_time'], strategy_rejection=False)
            return False
        if admitted['status'] != 'MARKET_PAIR_ADMITTED':
            return False
        self.counts['market_capture_pairs_started'] += 1
        market = None
        try:
            def capture_current(symbol):
                # Network capacity may have waited behind a bounded bootstrap.
                # Revalidate original deadline BEFORE an actual HTTP pair starts.
                if not 0 <= self.clock()-job['close_time'] <= self.resources.max_close_delay_ms:
                    raise MarketReadFailure('original_close_expired_before_capture')
                if symbol in self.inactive_symbols:
                    raise MarketReadFailure('symbol_no_longer_public_trading')
                return self.capture(symbol)

            market = await self.pools.call('network', capture_current, job['symbol'])
            self.observe_weights(market.get('request_counts', {}))
            at = self.clock()
            if not 0 <= at-job['close_time'] <= self.resources.max_close_delay_ms:
                status, reasons, extra = 'EXPIRED', ['original_close_expired_after_capture'], dict(market=market)
            else:
                joins = {side: join_entry_market(structure=job['structures'][side], receipts=job['receipts'],
                    barriers=job['barriers'][side], policy=self.entry_policy, quote=market['quote'],
                    depth=market['depth'], commission=market['commission'], as_of_ms=at,
                    max_close_delay_ms=self.resources.max_close_delay_ms, notional_usdt=100)
                    for side in job['sides']}
                for side, result in joins.items():
                    self.counts['market_'+side+'_'+result['status']] += 1
                # Only FULL same-close joins can produce an immutable draft.
                # This hook is before the lossy UI/audit projection below.
                await self.publish_signal_plans(joins)
                status, reasons, extra = 'CURRENT_MARKET_EVALUATED', ['current_market_join_completed'], dict(
                    market=market, joins={side: {k: v for k, v in value.items() if k in
                        ('status', 'reason_codes', 'current_geometry', 'cost', 'evidence_id')}
                        for side, value in joins.items()}, close_to_join_ms=at-job['close_time'])
        except asyncio.CancelledError:
            self.finish_market(job, 'UNAVAILABLE', ['shutdown_capture_result_not_admitted'])
            raise
        except Exception as exc:
            self.observe_weights(getattr(exc, 'request_counts', {}))
            self.market_backoff_until = max(self.market_backoff_until,
                self.monotonic()+max(getattr(exc, 'retry_after', 0), 1))
            code = str(exc) if isinstance(exc, MarketReadFailure) else 'market_join_'+type(exc).__name__
            status, reasons, extra = 'UNAVAILABLE', [code], dict(market_read_failures=getattr(exc, 'details', []))
        finally:
            self.cohort.complete(job['symbol'], job['close_time'])
        # Queue overflow is fatal, never mistaken for a market read rejection.
        self.finish_market(job, status, reasons, **extra)
        return True

    async def publish_signal_plans(self, joins):
        drafts = []
        for joined in joins.values():
            if joined.get('status') != 'ENTRY_MARKET_WINDOW_OBSERVED':
                continue
            result = prepare_signal_plan(joined=joined, membership=self.membership,
                policy=self.entry_policy, now_ms=self.clock())
            self.counts['signal_'+result['status']] += 1
            if result['plan'] is not None:
                drafts.append(result['plan'])
            else:
                self.audit('SIGNAL_PLAN_DRAFT_REJECTED', reason=result['reason'],
                           join_evidence_id=joined.get('evidence_id'))
        if not drafts:
            return
        try:
            result = await self.pools.call('audit', self.signal_outbox.publish, drafts)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # A publication defect must NOT become market backoff or stop the
            # read-only feed. It stays visible until a later successful write.
            self.counts['signal_publication_failures'] += 1
            self.signal_publication = dict(state='PUBLICATION_FAILED', error=type(exc).__name__,
                consumer_state='V4_DISPATCH_NOT_ACTIVE', orders_enabled=False,
                failed_at_ms=self.clock())
            self.audit('SIGNAL_PLAN_PUBLICATION_FAILED', error=type(exc).__name__,
                       candidate_ids=[p['candidate_id'] for p in drafts])
            return
        self.counts['signal_plans_added'] += result['added']
        self.counts['signal_plans_expired_before_write'] += result['expired_before_write']
        self.signal_publication = dict(result, state='PUBLISHED',
            consumer_state='V4_DISPATCH_NOT_ACTIVE', orders_enabled=False)
        self.audit('SIGNAL_PLAN_PUBLICATION', **result)

    async def market_loop(self):
        while not self.stop.is_set():
            if not await self.consume_market():
                await self.pause(.05)

    async def audit_loop(self):
        while True:
            batch = await self.audit_queue.get_batch()
            rows = [json.loads(raw) for raw, _ in batch]
            await self.pools.call('audit', self.writer.append_batch, rows)
            self.audit_queue.committed(batch)
            self.counts['audit_rows_written'] += len(rows)

    def snapshot(self):
        at = self.clock()
        latest, decision = ((at+1)//FIVE)*FIVE-1, (at//HOUR)*HOUR-1
        missing = [s for s in self.symbols if self.last_closes.get(s) != latest]
        contexts = [s for s in self.symbols if (s, decision) not in self.contexts]
        reasons = []
        if not self.connected or not self.acked:
            reasons.append('connection_not_confirmed')
        if len(self.seeded) != self.resources.symbols or self.repairs:
            reasons.append('history_warming_or_repair')
        if missing:
            reasons.append('current_closed_event_not_observed_for_all_symbols')
        if contexts:
            reasons.append('context_warming_or_unavailable')
        if self.core.snapshot()['conflicted_symbols']:
            reasons.append('conflicting_source_quarantined')
        if self.rest_error:
            reasons.append(self.rest_error)
        if self.signal_publication['state'] == 'PUBLICATION_FAILED':
            reasons.append('signal_plan_publication_unavailable')
        if self.inactive_symbols:
            reasons.append('removed_public_members_isolated')
        if self.unapproved_public_symbols:
            reasons.append('new_public_members_require_scope_refresh')
        if '_public_universe' in self.context_errors:
            reasons.append('current_public_membership_unavailable')
        return dict(schema_version='CPCSuccessorCoverageStatusV2', generated_at_ms=at,
            started_at_ms=self.started, health_state='HEALTHY_SOURCE' if not reasons else 'DEGRADED',
            health_reasons=reasons, runtime_authority='NONE', execution_authority='NONE',
            eligible_for_execution=False, orders_enabled=False, exchange_writes=0,
            economic_validation=False, membership_sha256=self.membership['membership_sha256'],
            symbols=self.symbols, retained_symbols=self.membership['retained_symbols'],
            policy_sha256=self.policy_hash, entry_policy_sha256=self.entry_policy_hash,
            signal_publication=self.signal_publication,
            counters=dict(self.counts), admission=dict(self.core.snapshot(),
                transport_installed=self.counts['ws_connection_attempts'] > 0, core_is_pure_no_io=True),
            close_processing=dict(current_close_time=latest,
                current_evaluated_symbols=sum(r['close_time'] == latest for r in self.last_results.values()),
                max_close_to_evaluation_ms=max((r['close_to_evaluation_ms'] for r in self.last_results.values()
                    if r['close_time'] == latest), default=None),
                over_original_15s_count=sum(r['close_time'] == latest and r['close_to_evaluation_ms'] > 15000
                    for r in self.last_results.values())),
            audit=self.audit_queue.snapshot(),
            durable_rows=self.writer.head['rows'], context_cache_count=len(self.contexts),
            connected=self.connected, subscription_acknowledged=self.acked,
            public_socket_shards=self.socket_shards.snapshot() if self.socket_shards else None,
            missing_current_closed_symbols=missing, missing_context_symbols=contexts,
            context_errors=self.context_errors, last_ws_error=self.last_error, rest_error=self.rest_error,
            inactive_symbols=self.inactive_symbols, unapproved_public_symbols=self.unapproved_public_symbols,
            history_errors=self.history_errors,
            symbol_eligibility={s:dict(demo_compatibility=('SUPPORTED' if s in
                self.membership.get('demo_compatible_symbols', []) else 'UNSUPPORTED')
                if 'demo_compatible_symbols' in self.membership else 'UNKNOWN',
                reason_codes=(['no_longer_current_public_trading'] if s in self.inactive_symbols else
                    ['canonical_1h_context_unavailable'] if (s,decision) not in self.contexts else
                    ['history_warming_or_repair'] if s in self.repairs else [])) for s in self.symbols}
                if self.full_universe else {},
            pending_history_repairs=dict(self.repairs), latest_results=self.last_results,
            history_recovery=dict(self.history_policy, pending_symbols=len(self.repairs),
                rolling_request_starts=len(self.request_starts),
                backoff_remaining_seconds=max(0,self.rest_retry_until-self.monotonic())),
            history_checkpoint=dict(self.history_checkpoint),
            market_scheduler=dict(self.cohort.snapshot(), latest_results=self.market_latest,
                backoff_remaining_seconds=max(0, self.market_backoff_until-self.monotonic()),
                diagnostic_notional_usdt=100, not_account_allocation=True),
            thread_ownership=f'{self.resources.context_workers}_CONTEXT_1_AUDIT_{self.resources.network_workers}_NETWORK_OUTER',
            resource_profile=self.resources.__dict__, shutdown_reason=self.shutdown_reason)

    def ui_snapshot(self, snapshot):
        return compact_ui_status(snapshot)

    async def publish_loop(self):
        while not self.stop.is_set():
            snapshot = self.snapshot()
            await self.pools.call('audit', publish_status, self.runtime/'status.json', snapshot,
                                 FULL_STATUS_BYTES if self.full_universe else 1048576)
            if self.full_universe:
                await self.pools.call('audit', publish_status, self.runtime/'status_ui.json', self.ui_snapshot(snapshot),
                                     1048576, True)
            await self.pause(5)

    async def run(self):
        await self.restore_history_checkpoint()
        audit = asyncio.create_task(self.audit_loop(), name='coverage-audit')
        producers = [asyncio.create_task(fn(), name='coverage-'+fn.__name__) for fn in
            (self.contexts_loop, self.history_loop, self.websocket_loop, self.pattern_loop,
             self.publish_loop)]
        producers += [asyncio.create_task(self.market_loop(), name=f'coverage-market-{i}')
                      for i in range(self.resources.network_workers)]
        if self.full_universe and self.public_membership_reader is not None:
            producers.append(asyncio.create_task(self.public_membership_loop(), name='coverage-universe'))
        if self.full_universe:
            producers.append(asyncio.create_task(self.history_checkpoint_loop(), name='coverage-history-cache'))
        stopper = asyncio.create_task(self.stop.wait())
        failure = None
        try:
            self.audit('COVERAGE_STARTED', membership=self.membership, resources=self.resources.__dict__,
                feed_policy=self.policy, history_recovery_policy=self.history_policy,
                entry_policy=self.entry_policy, market_policy=self.market_policy)
            done, _ = await asyncio.wait([audit, *producers, stopper], return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                if task is not stopper:
                    task.result()
                    if not self.stop.is_set():
                        raise RuntimeError('coverage_task_stopped_unexpectedly')
        except BaseException as exc:
            failure = exc
        finally:
            self.stop.set()
            self.shutdown_reason = type(failure).__name__ if failure else 'OPERATOR_STOP'
            for task in producers:
                task.cancel()
            outcomes = await asyncio.gather(*producers, return_exceptions=True)
            for outcome in outcomes:
                if isinstance(outcome, BaseException) and not isinstance(outcome, asyncio.CancelledError) and failure is None:
                    failure = outcome
                    self.shutdown_reason = type(outcome).__name__
            try:
                for job in list(self.jobs.values()):
                    self.finish_market(job, 'UNAVAILABLE', ['shutdown_pending_job_cancelled'])
                self.jobs.clear()
                self.cohort.pending.clear()
                await self.save_history_checkpoint(force=True)
            except BaseException as exc:
                failure = failure or exc
                self.shutdown_reason = type(failure).__name__
            drain = asyncio.create_task(self.audit_queue.queue.join())
            try:
                done, _ = await asyncio.wait([drain, audit], timeout=5, return_when=asyncio.FIRST_COMPLETED)
                if audit in done:
                    audit.result()
                elif drain not in done:
                    raise RuntimeError('coverage_audit_shutdown_drain_timeout')
            except BaseException as exc:
                failure = failure or exc
                self.shutdown_reason = type(failure).__name__
            finally:
                for task in (audit, drain, stopper):
                    task.cancel()
                await asyncio.gather(audit, drain, stopper, return_exceptions=True)
                try:
                    status = self.snapshot()
                    status.update(health_state='STOPPED', connected=False, subscription_acknowledged=False,
                        unflushed_audit_rows=self.audit_queue.rows)
                    await self.pools.call('audit', publish_status, self.runtime/'status.json', status,
                                         FULL_STATUS_BYTES if self.full_universe else 1048576)
                    if self.full_universe:
                        await self.pools.call('audit', publish_status, self.runtime/'status_ui.json', self.ui_snapshot(status),
                                             1048576, True)
                finally:
                    self.writer.close()
                    self.pools.close()
        if failure:
            raise failure


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--membership', type=Path, required=True)
    parser.add_argument('--resources', type=Path)
    parser.add_argument('--market-policy', type=Path)
    parser.add_argument('--run-coverage', action='store_true', help='Requires separate approved App/scope deployment')
    args = parser.parse_args()
    root = args.root.resolve()
    config = root/'research_lab/config'
    resources = resource_profile(bounded_json(args.resources or config/'cpc_successor_coverage_resources_v2.json'))
    membership = bounded_json(args.membership)
    symbols = validate_membership(membership, resources, at_ms=now_ms())
    from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
    with SharedPublicStore(root, readonly=True) as store:
        universe = store.state_get('public_universe')
    full = isinstance(resources, CoverageResourcesFull)
    _, limit = current_public_universe(universe, now_ms()) if full else select_pilot(universe, 12, now_ms())
    if limit != membership['host_weight_limit'] or (not full and not set(symbols).issubset(universe['symbols'])):
        raise ValueError('coverage_current_public_membership_changed_reprepare_required')
    feed = bounded_json(config/'cpc_successor_coverage_feed_v2.json')
    if feed != FEED:
        raise ValueError('coverage_feed_policy_version_invalid')
    entry = bounded_json(config/'cpc_successor_entry_window_v2.json')
    market = bounded_json(args.market_policy or config/'cpc_successor_market_scheduler_v2.json')
    validate_contracts(feed, entry, market, resources)
    if not args.run_coverage:
        print(json.dumps(dict(status='VALIDATED_NOT_STARTED', symbols=resources.symbols,
            membership_sha256=membership['membership_sha256'], orders_enabled=False, runtime_authority='NONE')))
        return
    from .entry_market_capture_v2 import ReadOnlyMarketCapture
    if full or resources.symbols in (63, 64):
        from .entry_market_capture_capacity64 import ReadOnlyMarketCapture64
        market_capture = ReadOnlyMarketCapture64.from_root(root)
    else:
        market_capture = ReadOnlyMarketCapture.from_root(root)
    with WriterLock(root/'research_lab/runtime/entry_v2_coverage/worker.lock'):
        def read_public_membership():
            with SharedPublicStore(root, readonly=True) as store:
                return store.state_get('public_universe')
        worker = CoverageWorker(root, resources, feed, entry, market, membership,
            market_capture=market_capture, public_membership_reader=read_public_membership if full else None)
        if full:
            worker.reconcile_public_membership(universe)
        async def run():
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGTERM, signal.SIGINT):
                loop.add_signal_handler(sig, worker.stop.set)
            await worker.run()
        try:
            asyncio.run(run())
        finally:
            if hasattr(market_capture, 'close'):
                market_capture.close()


if __name__ == '__main__':
    main()

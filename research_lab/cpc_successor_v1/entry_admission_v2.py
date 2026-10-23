"""Bounded closed-bar scheduling core; no transport, timer, disk or order IO.

One owner calls this object serially. A batch limit is a processing resource
bound, NEVER a position limit or a V1 shortlist/strategy eligibility gate.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from collections import Counter, OrderedDict
from itertools import islice

from .entry_window_v2 import build_entry_window
from .five_minute_source_v2 import FIVE_MINUTES, visible_public_bars
from .public_5m_feed_v2 import _identity
from .bar_volume_v3 import receipt_volume,merge_same_price_volume
from .aggressor_flow_observations_v2 import KEY as FLOW_KEY, retain_observations


@dataclass(frozen=True)
class AdmissionBounds:
    max_symbols: int = 600
    retained_bars: int = 24
    batch_size: int = 12
    max_close_delay_ms: int = 15000

    def __post_init__(self):
        values = (self.max_symbols, self.retained_bars, self.batch_size, self.max_close_delay_ms)
        if any(type(v) is not int for v in values) or not (
                1 <= self.max_symbols <= 1024 and 24 <= self.retained_bars <= 48
                and 1 <= self.batch_size <= 12 and 1 <= self.max_close_delay_ms <= 30000):
            raise ValueError('admission_resource_bounds_invalid')


def _clock(at):
    if type(at) is not int or at <= 0:
        raise ValueError('admission_clock_invalid')


def _bounded_row(row):
    if not isinstance(row, dict):
        raise ValueError('admission_receipt_object_invalid')
    # Do not retain arbitrary transport payloads in the hot cache.
    keys = ('schema_version', 'symbol', 'timeframe', 'market_environment', 'closed',
            'runtime_authority', 'execution_authority', 'received_at_ms', 'event_time_ms',
            'source_ref', 'receipt_origin', 'open_time', 'close_time', 'open', 'high', 'low', 'close')
    result = {key: row.get(key) for key in keys}
    if 'volume' in row or 'volume_quality' in row:
        result.update(receipt_volume(row))
    flow = retain_observations(row)
    if flow:
        result[FLOW_KEY] = flow
    if not isinstance(result['source_ref'], str) or len(result['source_ref']) > 256:
        raise ValueError('admission_source_reference_bound')
    if result['receipt_origin'] not in (
            'LIVE_WS_CLOSED_EVENT', 'REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT'):
        raise ValueError('admission_receipt_origin_invalid')
    # Require bounded scalar OHLC, not objects or unbounded numeric strings.
    for key in ('open', 'high', 'low', 'close'):
        value = result[key]
        if type(value) not in (str, int, float) or (isinstance(value, str) and len(value) > 64):
            raise ValueError('admission_ohlc_scalar_invalid')
    return result


def _bar_identity(row):
    return tuple(float(row[key]) for key in ('open', 'high', 'low', 'close'))


class ClosedBarAdmission:
    """Coalesce per symbol, preserve first receipt and expose every data failure.

    Caller supplies the Public universe, never V1 accepted/rejected rows.
    Bootstrap is history only. Only an actual live closed event enqueues work.
    Lost/conflicting history must be explicitly repaired; no quiet fallback.
    """

    def __init__(self, symbols, bounds: AdmissionBounds):
        symbols = tuple(islice(iter(symbols), bounds.max_symbols + 1))
        if not symbols or len(symbols) > bounds.max_symbols or len(set(symbols)) != len(symbols):
            raise ValueError('admission_universe_bound_or_duplicate')
        for symbol in symbols:
            _identity(symbol)
        self.bounds = bounds
        self._symbols = frozenset(symbols)
        self._bars = {symbol: {} for symbol in symbols}
        self._conflicts = set()
        self._pending = OrderedDict()
        self._last_taken = {}
        self._counts = Counter()

    def _symbol(self, symbol):
        if symbol not in self._symbols:
            raise ValueError('admission_symbol_outside_universe')

    def seed(self, symbol, receipts, *, as_of_ms):
        """Explicit validated bootstrap/repair, never a fresh entry admission."""
        _clock(as_of_ms)
        self._symbol(symbol)
        if not 1 <= len(receipts) <= 25:
            raise ValueError('admission_seed_bound')
        rows = [_bounded_row(row) for row in receipts]
        if any(row['receipt_origin'] != 'REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT'
               for row in rows):
            raise ValueError('admission_seed_not_rest_history')
        if any(type(row['received_at_ms']) is not int or row['received_at_ms'] > as_of_ms for row in rows):
            raise ValueError('admission_future_seed_receipt')
        visible_public_bars(rows, symbol=symbol, as_of_ms=as_of_ms,
                            max_close_delay_ms=FIVE_MINUTES)
        current = self._bars[symbol]
        proposed = {}
        for row in rows:
            end = row['close_time']
            prior = proposed.get(end) or current.get(end)
            if prior and _bar_identity(prior) == _bar_identity(row):
                row = merge_same_price_volume(row,prior)
            elif prior and symbol not in self._conflicts:
                self._conflicts.add(symbol)
                self._pending.pop(symbol, None)
                self._counts['conflicting_history'] += 1
                raise ValueError('admission_seed_conflicts_with_known_history')
            proposed[end] = row
        if current and max(proposed) < max(current):
            raise ValueError('admission_seed_would_regress_history')
        self._bars[symbol] = dict(sorted(proposed.items())[-self.bounds.retained_bars:])
        self._conflicts.discard(symbol)
        if self._pending.pop(symbol, None) is not None:
            self._counts['pending_cancelled_by_history_repair'] += 1
        self._counts['history_seeded_or_repaired'] += 1

    def ingest(self, receipt, *, as_of_ms):
        """Receive an actual closed WS event. Return status, not an order plan."""
        _clock(as_of_ms)
        row = _bounded_row(receipt)
        symbol = row['symbol']
        self._symbol(symbol)
        if row['receipt_origin'] != 'LIVE_WS_CLOSED_EVENT':
            raise ValueError('admission_requires_live_closed_event')
        if type(row['received_at_ms']) is not int or row['received_at_ms'] > as_of_ms:
            raise ValueError('admission_future_live_receipt')
        # Validate history at the candle boundary, independent of scheduling
        # delay. A late observation may repair chronology, never entry freshness.
        end = row['close_time']
        if type(end) is not int:
            raise ValueError('admission_close_clock_invalid')
        visible_public_bars([row], symbol=symbol, as_of_ms=max(end + 1, row['received_at_ms']),
                            max_close_delay_ms=FIVE_MINUTES)
        cache = self._bars[symbol]
        prior = cache.get(end)
        if prior and _bar_identity(prior) != _bar_identity(row):
            self._conflicts.add(symbol)
            self._pending.pop(symbol, None)
            self._counts['conflicting_history'] += 1
            return self._result(symbol, 'UNAVAILABLE', ['conflicting_closed_5m_receipts'])
        if prior:
            cache[end] = merge_same_price_volume(prior,row)
        elif not cache or end > max(cache):
            cache[end] = row
            for old in sorted(cache)[:-self.bounds.retained_bars]:
                del cache[old]
        else:
            self._counts['out_of_order_ignored'] += 1
            return self._result(symbol, 'IGNORED_OLD_CLOSE', ['older_than_latest_cached_close'])
        if symbol in self._conflicts:
            return self._result(symbol, 'UNAVAILABLE', ['history_conflict_requires_explicit_repair'])
        if end <= self._last_taken.get(symbol, -1) or (symbol in self._pending and self._pending[symbol] == end):
            self._counts['duplicate_live_events'] += 1
            return self._result(symbol, 'DUPLICATE', ['same_close_already_scheduled'])
        if as_of_ms - end > self.bounds.max_close_delay_ms:
            self._counts['late_live_close'] += 1
            return self._result(symbol, 'EXPIRED', ['entry_close_age_exceeded'])
        if symbol in self._pending:
            self._counts['superseded_unprocessed_closes'] += 1
        self._pending[symbol] = end
        self._counts['live_closes_scheduled'] += 1
        return self._result(symbol, 'CLOSED_BAR_QUEUED', [])

    def take_batch(self, *, as_of_ms):
        """Bounded FIFO batch; TTL is rechecked at consumption, not just ingest."""
        _clock(as_of_ms)
        results = []
        while self._pending and len(results) < self.bounds.batch_size:
            symbol, end = self._pending.popitem(last=False)
            self._last_taken[symbol] = end
            if end not in self._bars[symbol]:
                status, reasons, source = 'UNAVAILABLE', ['queued_close_no_longer_cached'], None
            elif as_of_ms < self._bars[symbol][end]['received_at_ms']:
                status, reasons, source = 'UNAVAILABLE', ['consumer_clock_precedes_receipt'], None
            else:
                try:
                    source = visible_public_bars(list(self._bars[symbol].values()), symbol=symbol,
                        as_of_ms=as_of_ms, max_close_delay_ms=self.bounds.max_close_delay_ms)
                    status, reasons = 'CLOSED_BAR_WORK_READY', []
                except ValueError as exc:
                    source = None
                    status, reasons = 'UNAVAILABLE', [str(exc)]
            self._counts[status.lower()] += 1
            result = self._result(symbol, status, reasons)
            result.update(close_time=end, decision_time=(end // 3600000) * 3600000 - 1)
            if source:
                result.update(source=source, receipts=deepcopy(list(self._bars[symbol].values())))
            results.append(result)
        return results

    @staticmethod
    def _result(symbol, status, reasons):
        return dict(schema_version='CPCSuccessorClosedBarAdmissionV2', symbol=symbol,
                    status=status, reason_codes=reasons, runtime_authority='NONE',
                    execution_authority='NONE', eligible_for_execution=False,
                    economic_validation=False)

    def export_history(self):
        """Bounded owner-thread copy, not a snapshot of pending entry authority.

        Conflicted and incomplete histories are never warm-start candidates.
        Caller must persist off the close/market hot path.
        """
        # This existing checkpoint is a PRICE warm cache. Ancillary observations
        # already belong to durable cold audit and must not silently multiply
        # its 32 MiB resource contract or be replayed as fresh flow on restart.
        return {symbol: [deepcopy({k:v for k,v in row.items() if k != FLOW_KEY})
                         for row in sorted(rows.values(), key=lambda r: r['close_time'])]
                for symbol, rows in self._bars.items()
                if symbol not in self._conflicts and len(rows) == self.bounds.retained_bars}

    def restore_history(self, histories, *, as_of_ms):
        """Cold-start only: restore original receipts, NEVER enqueue cached closes.

        Each symbol is validated independently. A valid checksum is not price
        truth; the same Public receipt and contiguous-history contract applies.
        Missed closes require ordinary REST repair, not invented observations.
        """
        _clock(as_of_ms)
        if self._pending or self._last_taken or self._conflicts or any(self._bars.values()):
            raise ValueError('admission_restore_requires_empty_owner')
        if not isinstance(histories, dict) or len(histories) > len(self._symbols):
            raise ValueError('admission_restore_universe_bound')
        if any(symbol not in self._symbols for symbol in histories):
            raise ValueError('admission_restore_foreign_symbol')
        restored, rejected, proposed = [], {}, {}
        for symbol, receipts in histories.items():
            try:
                if not isinstance(receipts, list) or len(receipts) != self.bounds.retained_bars:
                    raise ValueError('admission_restore_history_bound')
                rows = [_bounded_row(row) for row in receipts]
                if any(type(row['received_at_ms']) is not int or not 0 < row['received_at_ms'] <= as_of_ms
                       for row in rows):
                    raise ValueError('admission_restore_future_receipt')
                ends = [row['close_time'] for row in rows]
                if any(type(end) is not int for end in ends) or ends != sorted(set(ends)):
                    raise ValueError('admission_restore_order_or_duplicate')
                visible_public_bars(rows, symbol=symbol, as_of_ms=as_of_ms,
                                    max_close_delay_ms=FIVE_MINUTES)
                proposed[symbol] = {row['close_time']: row for row in rows}
                restored.append(symbol)
            except (ValueError, TypeError) as exc:
                rejected[symbol] = str(exc)
        for symbol, rows in proposed.items():
            self._bars[symbol] = rows
            # Even an unprocessed pre-crash close is history only on restart.
            # This also suppresses a replayed WS event with the same close.
            self._last_taken[symbol] = max(rows)
        self._counts['history_restored_from_checkpoint'] += len(restored)
        self._counts['history_checkpoint_symbol_rejected'] += len(rejected)
        return dict(restored_symbols=restored, rejected_symbols=rejected,
                    cached_closes_scheduled=0, exchange_writes=0)

    def snapshot(self):
        return dict(schema_version='CPCSuccessorAdmissionStatusV2',
            runtime_authority='NONE', execution_authority='NONE', eligible_for_execution=False,
            transport_installed=False, universe_size=len(self._symbols),
            cached_bars=sum(map(len, self._bars.values())),
            max_cached_bars=len(self._symbols) * self.bounds.retained_bars,
            pending_symbols=len(self._pending), conflicted_symbols=len(self._conflicts),
            counters=dict(self._counts), exchange_writes=0)


def evaluate_closed_work(work, *, structures, barriers, policy, as_of_ms, max_close_delay_ms):
    """Pure current work -> both-side pattern/geometry, without V1 rejection gates.

    Context preparation belongs OFF the WS hot path. Caller must retain at most
    its declared in-flight batch while waiting for a context and recheck TTL.
    This function does not fetch a book or join a stale task to a newer context.
    """
    _clock(as_of_ms)
    if work.get('status') != 'CLOSED_BAR_WORK_READY' or any(
            work.get(key) != 'NONE' for key in ('runtime_authority', 'execution_authority')):
        raise ValueError('admission_work_identity_or_authority_invalid')
    if work.get('eligible_for_execution') is not False:
        raise ValueError('admission_work_execution_flag_invalid')
    symbol, decision = work['symbol'], work['decision_time']
    source = visible_public_bars(work['receipts'], symbol=symbol, as_of_ms=as_of_ms,
                                max_close_delay_ms=max_close_delay_ms)
    if source['latest_close_time'] != work['close_time'] or decision != (
            work['close_time'] // 3600000) * 3600000 - 1:
        raise ValueError('admission_work_clock_identity_invalid')
    results = {}
    for side in ('long', 'short'):
        structure = structures.get(side)
        if structure is None:
            result = ClosedBarAdmission._result(symbol, 'WAIT_CONTEXT', ['closed_1h_context_not_ready'])
        elif structure.get('symbol') != symbol or structure.get('side') != side or structure.get('decision_time') != decision:
            result = ClosedBarAdmission._result(symbol, 'UNAVAILABLE', ['context_identity_does_not_match_current_close'])
        elif structure.get('source_bridge', {}).get('as_of_ms', as_of_ms) > as_of_ms:
            result = ClosedBarAdmission._result(symbol, 'UNAVAILABLE', ['future_context_receipt'])
        else:
            result = build_entry_window(structure=structure, closed_5m_bars=source['bars'],
                barriers=barriers.get(side, []), policy=policy, as_of_ms=as_of_ms)
        result.update(side=side, work_close_time=work['close_time'],
                      source_evidence_id=source['source_evidence_id'],
                      market_read_requested=False)
        results[side] = result
    return results

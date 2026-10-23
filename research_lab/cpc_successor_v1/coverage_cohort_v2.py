"""Pure 32-symbol, current-close resource admission; never strategy rejection.

This ledger schedules structurally observed jobs supplied by the existing entry
engine. It does not fetch, score signals, create plans, or change original TTL.
Fairness is among CURRENTLY ARRIVED jobs, without waiting for every socket frame.
"""
from collections import Counter, deque

from .coverage_resources_v2 import CoverageResources


class CoverageCohort:
    def __init__(self, symbols, *, clock, monotonic, resources=CoverageResources()):
        resources.admission(symbols)
        self.symbols = tuple(sorted(symbols))
        self.clock = clock
        self.monotonic = monotonic
        self.resources = resources
        self.close_time = None
        self.pending = {}
        self.seen = {}
        self.inflight = {}
        self.starts = deque(maxlen=resources.max_market_pairs_per_minute)
        self.counts = Counter()

    def offer(self, symbol, close_time):
        if symbol not in self.symbols or type(close_time) is not int:
            raise ValueError('coverage_cohort_identity_invalid')
        if not 0 <= self.clock()-close_time <= self.resources.max_close_delay_ms:
            self.counts['EXPIRED'] += 1
            return 'EXPIRED'
        if self.close_time is not None and close_time < self.close_time:
            self.counts['EXPIRED_OLDER_COHORT'] += 1
            return 'EXPIRED_OLDER_COHORT'
        if self.seen.get(symbol, -1) >= close_time:
            self.counts['DUPLICATE'] += 1
            return 'DUPLICATE'
        if close_time != self.close_time:
            self.counts['EXPIRED_SUPERSEDED_COHORT'] += len(self.pending)
            self.pending.clear()
            self.close_time = close_time
        self.seen[symbol] = close_time
        self.pending[symbol] = close_time
        self.counts['STRUCTURAL_JOB_OFFERED'] += 1
        return 'PENDING_CURRENT_COHORT'

    def take(self, *, source_budget_available=True):
        at = self.clock()
        for symbol, close in list(self.pending.items()):
            if not 0 <= at-close <= self.resources.max_close_delay_ms:
                del self.pending[symbol]
                self.counts['EXPIRED'] += 1
        mono = self.monotonic()
        while self.starts and mono-self.starts[0] >= 60:
            self.starts.popleft()
        if not self.pending:
            return dict(status='NO_PENDING_CURRENT_COHORT')
        if (len(self.inflight) >= self.resources.network_workers
                or len(self.starts) >= self.resources.max_market_pairs_per_minute
                or not source_budget_available):
            return dict(status='RESOURCE_DEFERRED', reason_codes=['market_read_resource_budget'],
                        pending=len(self.pending), strategy_rejection=False)
        offset = (self.close_time//300000) % len(self.symbols)
        rank = {symbol: (i-offset) % len(self.symbols) for i, symbol in enumerate(self.symbols)}
        available = [symbol for symbol in self.pending if symbol not in self.inflight]
        if not available:
            return dict(status='RESOURCE_DEFERRED', reason_codes=['same_symbol_capture_inflight'],
                        pending=len(self.pending), strategy_rejection=False)
        symbol = min(available, key=rank.__getitem__)
        close = self.pending.pop(symbol)
        self.inflight[symbol] = close
        self.starts.append(mono)
        self.counts['MARKET_PAIR_STARTED'] += 1
        return dict(status='MARKET_PAIR_ADMITTED', symbol=symbol, close_time=close,
                    original_deadline_ms=close+self.resources.max_close_delay_ms,
                    runtime_authority='NONE', execution_authority='NONE', eligible_for_execution=False)

    def complete(self, symbol, close_time):
        if self.inflight.get(symbol) != close_time:
            raise ValueError('coverage_completion_identity_invalid')
        del self.inflight[symbol]

    def snapshot(self):
        return dict(pending=len(self.pending), inflight=len(self.inflight),
                    current_close_time=self.close_time, counters=dict(self.counts),
                    max_pairs_per_minute=self.resources.max_market_pairs_per_minute,
                    runtime_authority='NONE', execution_authority='NONE',
                    eligible_for_execution=False, orders_enabled=False)

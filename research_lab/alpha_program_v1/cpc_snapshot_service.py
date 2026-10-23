"""Bounded CPC diagnostic snapshot service; research authority only.

The service reads the shared public candle/funding SQLite cache in one coherent
read transaction and tails the existing shared OI append-only owner into a
small rebuildable runtime cache.  It never captures raw market data, creates a
trade intent, submits an order, or claims accepted-selection/cooldown state.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import time
from collections import Counter, defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .cpc_demo_decision import decide
from .cpc_feature_snapshot import build_snapshot
from .cpc_portfolio_correlation import build_correlation_evidence
from .cpc_portfolio_decision import decide_candidate_pool
from .shared_public_store import SharedPublicStore

RUNTIME_AUTHORITY = 'NONE'
SCHEMA_VERSION = 'CPCSnapshotServiceStatusV1'
MONITORING_SCHEMA_VERSION = 'CPCMonitoringSnapshotV1'
PORTFOLIO_MONITORING_SCHEMA_VERSION = 'CPCPortfolioMonitoringSnapshotV2'
OI_STATE_VERSION = 'CPCBoundedOIReaderStateV1'
HOUR = 3_600_000
GRID = 900_000
DEFAULT_INTERVAL_SECONDS = 60.0
CLOSE_SETTLE_DELAY_MS = 15_000
OI_PRUNE_HIGH_WATER_ROWS = 35_000
DEFAULT_OI_ROOT = Path('data_lake/market_state/binance_usdm/open_interest_5m')
DEFAULT_OI_STATE = Path('research_lab/runtime/cpc_oi_reader_state.json')
DEFAULT_FEATURE_OUTPUT = Path('research_lab/runtime/cpc_feature_snapshot.json')
DEFAULT_DECISION_OUTPUT = Path('research_lab/runtime/cpc_decision_snapshot.json')
DEFAULT_MONITORING_OUTPUT = Path('research_lab/runtime/cpc_monitoring_snapshot.json')
DEFAULT_PORTFOLIO_POOL_OUTPUT = Path('research_lab/runtime/cpc_portfolio_candidate_pool.json')
DEFAULT_PORTFOLIO_CORRELATION_OUTPUT = Path('research_lab/runtime/cpc_portfolio_correlations.json')
DEFAULT_PORTFOLIO_MONITORING_OUTPUT = Path('research_lab/runtime/cpc_portfolio_monitoring_snapshot.json')
DEFAULT_PORTFOLIO_CONTEXT = Path('research_lab/runtime/cpc_portfolio_correlation_context.json')
PORTFOLIO_CONTEXT_SCHEMA_VERSION = 'CPCPortfolioCorrelationContextV1'
DEFAULT_STATUS = Path('research_lab/runtime/cpc_snapshot_service_status.json')
PUBLIC_OI_ENDPOINT = 'https://fapi.binance.com/futures/data/openInterestHist'


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def next_tick_delay_seconds(current_ms: int, interval_seconds: float, *,
                            close_settle_delay_ms: int = CLOSE_SETTLE_DELAY_MS) -> float:
    """Bound normal cadence so one tick lands just after each 1h close.

    The close repair lane supplies the first rank-capable cross-section by this
    point. This is scheduling only: decision time, visibility, features and
    candidate TTL remain unchanged.
    """
    if type(current_ms) is not int or current_ms < 0:
        raise ValueError('invalid current time')
    if not 0 < interval_seconds <= 3600:
        raise ValueError('invalid interval')
    if type(close_settle_delay_ms) is not int or not 1_000 <= close_settle_delay_ms < HOUR:
        raise ValueError('invalid close settle delay')
    phase = current_ms % HOUR
    until_target_ms = (close_settle_delay_ms - phase) % HOUR
    # A tick that just completed on the target must resume normal cadence,
    # rather than immediately spinning another tick.
    if until_target_ms < 1_000:
        until_target_ms = HOUR
    return min(interval_seconds, until_target_ms / 1000.0)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode('utf-8')


def atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f'.tmp.{os.getpid()}')
    try:
        with temporary.open('wb') as handle:
            handle.write(_canonical(payload) + b'\n')
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def build_monitoring_snapshot(snapshot: Mapping[str, Any], decision: Mapping[str, Any],
                              *, diagnostic_limit: int = 12,
                              reason_limit: int = 12) -> dict[str, Any]:
    """Materialize a small, read-only UI projection of the CPC decision.

    Feature rows and the complete diagnostics collection deliberately stay out
    of this artifact. The browser gets counts, the selected candidate (if any),
    and a bounded list of symbols with the fewest failed gates.
    """
    if type(diagnostic_limit) is not int or not 1 <= diagnostic_limit <= 50:
        raise ValueError('invalid diagnostic limit')
    if type(reason_limit) is not int or not 1 <= reason_limit <= 50:
        raise ValueError('invalid reason limit')

    diagnostics = decision.get('diagnostics')
    diagnostic_rows = diagnostics if isinstance(diagnostics, (list, tuple)) else []
    status_counts: Counter[str] = Counter()
    reason_counts: Counter[str] = Counter()
    least_blocked: list[dict[str, Any]] = []
    allowed_metrics = (
        'selector_score', 'momentum_rank', 'participation_unit_rank',
        'oi_change_6h_z30_rank', 'signed_taker', 'taker_flow_rank',
    )
    for item in diagnostic_rows:
        if not isinstance(item, Mapping):
            continue
        status = item.get('status')
        if isinstance(status, str) and status:
            status_counts[status] += 1
        reasons = [reason for reason in (item.get('reasons') or [])
                   if isinstance(reason, str) and reason]
        reason_counts.update(reasons)
        metrics = item.get('metrics')
        if not isinstance(metrics, Mapping):
            continue
        symbol = item.get('symbol')
        if not isinstance(symbol, str) or not symbol:
            continue
        bounded_metrics = {name: metrics.get(name) for name in allowed_metrics
                           if name in metrics}
        least_blocked.append({
            'symbol': symbol,
            'status': status,
            'failed_gate_count': len(reasons),
            'reasons': reasons[:12],
            'metrics': bounded_metrics,
        })
    least_blocked.sort(key=lambda row: (
        row['failed_gate_count'],
        -abs(float(row['metrics'].get('selector_score') or 0)),
        row['symbol'],
    ))

    candidate = decision.get('candidate')
    bounded_candidate = None
    if isinstance(candidate, Mapping):
        bounded_candidate = {
            key: candidate.get(key)
            for key in ('candidate_id', 'snapshot_id', 'decision_time', 'as_of_ms',
                        'symbol', 'side', 'selector_score')
            if key in candidate
        }

    return {
        'schema_version': MONITORING_SCHEMA_VERSION,
        'research_only': True,
        'read_only': True,
        'runtime_authority': RUNTIME_AUTHORITY,
        'execution_authority': 'NONE',
        'snapshot_id': snapshot.get('snapshot_id'),
        'as_of_ms': snapshot.get('as_of_ms'),
        'decision_time': decision.get('decision_time', snapshot.get('decision_time')),
        'universe_count': snapshot.get('universe_count'),
        'feature_counts': dict(snapshot.get('feature_counts') or {}),
        'diagnostics_count': len(diagnostic_rows),
        'decision': {
            'status': decision.get('status'),
            'reasons': [reason for reason in (decision.get('reasons') or [])
                        if isinstance(reason, str)][:12],
            'candidate': bounded_candidate,
            'accepted_selection_state': decision.get('accepted_selection_state'),
        },
        'diagnostic_status_counts': dict(sorted(status_counts.items())),
        'rejection_reason_counts': [
            {'reason': reason, 'count': count}
            for reason, count in sorted(reason_counts.items(), key=lambda row: (-row[1], row[0]))[
                :reason_limit]
        ],
        'least_blocked': least_blocked[:diagnostic_limit],
    }


def build_portfolio_monitoring_snapshot(
    pool: Mapping[str, Any], correlations: Mapping[str, Any], *, candidate_limit: int = 20,
) -> dict[str, Any]:
    """Return a bounded read-only V2 pool/correlation projection."""
    if type(candidate_limit) is not int or not 1 <= candidate_limit <= 50:
        raise ValueError('invalid candidate limit')
    candidates = pool.get('candidates')
    rows = candidates if isinstance(candidates, (list, tuple)) else []
    bounded = []
    for candidate in rows[:candidate_limit]:
        if not isinstance(candidate, Mapping):
            continue
        bounded.append({key: candidate.get(key) for key in (
            'candidate_id', 'pool_rank', 'symbol', 'side', 'selector_score',
            'snapshot_id', 'decision_time', 'as_of_ms') if key in candidate})
    unavailable_pairs = correlations.get('unavailable_pairs')
    return {
        'schema_version': PORTFOLIO_MONITORING_SCHEMA_VERSION,
        'research_only': True, 'read_only': True,
        'runtime_authority': RUNTIME_AUTHORITY, 'execution_authority': 'NONE',
        'snapshot_id': pool.get('snapshot_id'),
        'decision_time': pool.get('decision_time'),
        'pool_status': pool.get('status'),
        'pool_counts': dict(pool.get('counts') or {}),
        'candidate_count': len(rows),
        'candidates': bounded,
        'candidate_list_truncated': len(rows) > candidate_limit,
        'correlation_evidence_id': correlations.get('evidence_id'),
        'correlation_lookback_hours': correlations.get('lookback_hours'),
        'correlation_pair_count': len(correlations.get('pairs') or {}),
        'correlation_unavailable_pair_count': (
            len(unavailable_pairs) if isinstance(unavailable_pairs, Mapping) else 0),
        'correlation_context_symbol_count': len(correlations.get('context_symbols') or ()),
    }


def read_portfolio_context_symbols(path: Path) -> list[str]:
    """Read the runtime-owned bounded active-symbol context, failing closed."""
    if not path.exists():
        return []
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError('portfolio_context_unreadable') from exc
    symbols = value.get('symbols') if isinstance(value, Mapping) else None
    if (not isinstance(value, Mapping)
            or value.get('schema_version') != PORTFOLIO_CONTEXT_SCHEMA_VERSION
            or not isinstance(symbols, list) or len(symbols) > 32
            or any(not isinstance(symbol, str) or not symbol
                   or symbol != symbol.strip().upper() for symbol in symbols)
            or len(set(symbols)) != len(symbols)):
        raise ValueError('portfolio_context_invalid')
    return sorted(symbols)


class BoundedOIReader:
    """Incremental verifier/cache for the shared OI log (not a raw owner)."""

    def __init__(self, root: Path, state_path: Path, *, retention: int = 55,
                 legacy_public_endpoint: str | None = None):
        if type(retention) is not int or retention < 45:
            raise ValueError('OI retention must preserve at least 45 exact-grid keys')
        self.root = Path(root)
        self.state_path = Path(state_path)
        self.retention = retention
        self.legacy_public_endpoint = legacy_public_endpoint
        self.state = self._load()

    def _empty(self) -> dict:
        return {'schema_version': OI_STATE_VERSION, 'runtime_authority': RUNTIME_AUTHORITY,
                'offsets': {}, 'head': None, 'rows': [], 'source_records_seen': 0,
                'cold_rebuilds': 0}

    def _load(self) -> dict:
        if not self.state_path.exists():
            return self._empty()
        try:
            value = json.loads(self.state_path.read_text(encoding='utf-8'))
            if (value.get('schema_version') != OI_STATE_VERSION
                    or value.get('runtime_authority') != RUNTIME_AUTHORITY
                    or not isinstance(value.get('offsets'), dict)
                    or not isinstance(value.get('rows'), list)):
                raise ValueError('invalid OI reader state')
            return value
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            # Rebuildable cache corruption never becomes trusted source state.
            return self._empty()

    def _adapt(self, record: dict) -> dict:
        row = dict(record)
        if row.get('market_environment') == 'binance_usdm_public':
            return row
        # Legacy rows are usable only under an explicit, exact endpoint/schema
        # mapping.  Absence is not silently relabelled as public.
        if (self.legacy_public_endpoint == PUBLIC_OI_ENDPOINT
                and row.get('schema_version') == 'BinanceUsdmOpenInterest5mV1'
                and row.get('source') == 'binance_usdm_open_interest_statistics'
                and row.get('endpoint') == self.legacy_public_endpoint
                and isinstance(row.get('source_observation_sha256'), str)
                and row['source_observation_sha256']):
            row['market_environment'] = 'binance_usdm_public'
            row['legacy_environment_adaptation'] = {
                'verified_endpoint': self.legacy_public_endpoint,
                'schema_version': 'BinanceUsdmOpenInterest5mV1'}
            return row
        # Preserve the identifiable key so downstream reports it rejected.
        row['schema_version'] = 'UNVERIFIED_LEGACY_SOURCE_ENVIRONMENT'
        return row

    @staticmethod
    def _verify(record: dict, expected_previous: str | None) -> str:
        claimed = record.get('record_sha256')
        body = {key: value for key, value in record.items() if key != 'record_sha256'}
        if body.get('previous_record_sha256') != expected_previous:
            raise ValueError('OI chain predecessor mismatch')
        actual = hashlib.sha256(_canonical(body)).hexdigest()
        if not isinstance(claimed, str) or actual != claimed:
            raise ValueError('OI record hash mismatch')
        return claimed

    def _prune(self, rows: list[dict], anchor_ms: int) -> list[dict]:
        by_symbol: dict[str, list[dict]] = defaultdict(list)
        for row in rows:
            symbol, event = row.get('symbol'), row.get('period_end_ms')
            if isinstance(symbol, str) and type(event) is int and event >= 0 and event % GRID == 0:
                by_symbol[symbol].append(row)
        kept = []
        for symbol_rows in by_symbol.values():
            past_keys = sorted({row['period_end_ms'] for row in symbol_rows
                                if row['period_end_ms'] <= anchor_ms})[-self.retention:]
            future_keys = sorted({row['period_end_ms'] for row in symbol_rows
                                  if row['period_end_ms'] > anchor_ms})[:5]
            keys = set(past_keys + future_keys)
            kept.extend(row for row in symbol_rows if row['period_end_ms'] in keys)
        return sorted(kept, key=lambda row: (row.get('symbol', ''),
                                             row.get('period_end_ms', -1),
                                             row.get('source_observation_sha256', ''),
                                             row.get('record_sha256', '')))

    def update(self, *, anchor_ms: int) -> tuple[list[dict], bool, dict]:
        paths = sorted(self.root.glob('date=*/observations.jsonl'))
        relative = {path.relative_to(self.root).as_posix(): path for path in paths}
        offsets = self.state.get('offsets', {})
        reset = False
        if set(offsets) - set(relative):
            reset = True
        else:
            for name, offset in offsets.items():
                if type(offset) is not int or offset < 0 or relative[name].stat().st_size < offset:
                    reset = True
                    break
        if reset:
            old_rebuilds = int(self.state.get('cold_rebuilds', 0))
            self.state = self._empty()
            self.state['cold_rebuilds'] = old_rebuilds + 1
            offsets = {}
        head = self.state.get('head')
        rows = list(self.state.get('rows', []))
        changed = False
        new_offsets = dict(offsets)
        for name, path in relative.items():
            offset = offsets.get(name, 0)
            # A previously unseen path before an indexed later path implies a
            # backfill/reordering; restart from genesis to re-establish chain.
            if offset == 0 and offsets and name < max(offsets):
                old_rebuilds = int(self.state.get('cold_rebuilds', 0)) + 1
                self.state = self._empty(); self.state['cold_rebuilds'] = old_rebuilds
                return self.update(anchor_ms=anchor_ms)
            with path.open('rb') as handle:
                handle.seek(offset)
                for raw in handle:
                    if not raw.endswith(b'\n'):
                        raise ValueError('partial OI log tail')
                    try:
                        record = json.loads(raw)
                    except json.JSONDecodeError as exc:
                        raise ValueError('corrupt OI JSONL') from exc
                    if not isinstance(record, dict):
                        raise ValueError('invalid OI record')
                    head = self._verify(record, head)
                    rows.append(self._adapt(record))
                    self.state['source_records_seen'] += 1
                    changed = True
                    # A reader that resumes far behind the append-only owner
                    # must not retain the whole catch-up history until EOF.
                    # Pruning is based on event keys and is therefore safe to
                    # apply repeatedly while the hash chain is still verified
                    # record by record. This keeps the 256 MiB sidecar bounded.
                    if len(rows) >= OI_PRUNE_HIGH_WATER_ROWS:
                        rows = self._prune(rows, anchor_ms)
                new_offsets[name] = handle.tell()
        self.state.update(offsets=new_offsets, head=head,
                          rows=self._prune(rows, anchor_ms), updated_at_ms=now_ms())
        if changed or reset or not self.state_path.exists():
            atomic_write_json(self.state_path, self.state)
        status = {'cached_rows': len(self.state['rows']), 'source_records_seen': self.state['source_records_seen'],
                  'partition_count': len(new_offsets), 'cold_rebuilds': self.state['cold_rebuilds'],
                  'head': head}
        return list(self.state['rows']), changed or reset, status


class _StoreBarMapping(Mapping):
    """Non-memoizing facade: one bounded symbol read at a time."""

    def __init__(self, store: SharedPublicStore, symbols: list[str], membership: dict[str, set[int]]):
        self.store = store
        self.symbols = tuple(sorted(set(symbols) | {'BTCUSDT'}))
        self._membership = membership

    def __getitem__(self, symbol: str) -> list[dict]:
        if symbol not in self.symbols:
            raise KeyError(symbol)
        # The live feature frame needs 49 bars, while the fixed-core liquidity
        # contract needs the same trailing 720 closed hours. Membership remains
        # a compact 2160-event cache and is not rematerialized on every tick.
        return self.store.recent('klines', symbol, 720 if symbol in self._membership else 2160)

    def __iter__(self):
        return iter(self.symbols)

    def __len__(self) -> int:
        return len(self.symbols)

    def get(self, symbol: str, default=None):
        return self[symbol] if symbol in self.symbols else default

    def note_resolution(self, symbol: str, candles: list[dict], conflicts: list[int]) -> None:
        events = set(self._membership.get(symbol, set()))
        events.update(row['close_time'] for row in candles)
        events.difference_update(conflicts)
        self._membership[symbol] = set(sorted(events)[-2160:])

    def membership_count(self, symbol: str) -> int:
        return len(self._membership.get(symbol, ()))

    def membership_ref(self, symbol: str) -> str:
        sequence, head = self.store._stream('klines', symbol)
        return hashlib.sha256(_canonical({
            'symbol': symbol, 'validated_event_count': self.membership_count(symbol),
            'stream_sequence': sequence, 'stream_head': head,
        })).hexdigest()


class CPCSnapshotService:
    def __init__(self, root: Path, *, interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
                 legacy_public_oi_endpoint: str | None = None):
        self.root = Path(root).resolve()
        self.interval_seconds = float(interval_seconds)
        self.feature_path = self.root / DEFAULT_FEATURE_OUTPUT
        self.decision_path = self.root / DEFAULT_DECISION_OUTPUT
        self.monitoring_path = self.root / DEFAULT_MONITORING_OUTPUT
        self.portfolio_pool_path = self.root / DEFAULT_PORTFOLIO_POOL_OUTPUT
        self.portfolio_correlation_path = self.root / DEFAULT_PORTFOLIO_CORRELATION_OUTPUT
        self.portfolio_monitoring_path = self.root / DEFAULT_PORTFOLIO_MONITORING_OUTPUT
        self.portfolio_context_path = self.root / DEFAULT_PORTFOLIO_CONTEXT
        self.status_path = self.root / DEFAULT_STATUS
        self.store = SharedPublicStore(self.root, readonly=True)
        self.oi = BoundedOIReader(self.root / DEFAULT_OI_ROOT, self.root / DEFAULT_OI_STATE,
                                  legacy_public_endpoint=legacy_public_oi_endpoint)
        self.last_input_token = None
        self.last_success_ms = None
        self.last_snapshot_id = None
        self.last_error = None
        self.tick_count = 0
        self.rebuild_count = 0
        self.last_oi_status = None
        self.last_tick_duration_ms = None
        self.last_rebuild_duration_ms = None
        self.bar_membership: dict[str, set[int]] = {}

    def close(self) -> None:
        self.store.close()

    def tick(self, *, as_of_ms: int | None = None) -> bool:
        started_ns = time.monotonic_ns()
        rebuild_before = self.rebuild_count
        self.tick_count += 1
        cutoff = now_ms() if as_of_ms is None else as_of_ms
        decision_time = cutoff // HOUR * HOUR - 1
        try:
            oi_rows, oi_changed, self.last_oi_status = self.oi.update(anchor_ms=decision_time)
            with self.store.snapshot_read() as view:
                universe = view.state_get('public_universe')
                if not isinstance(universe, dict):
                    raise RuntimeError('public_universe unavailable')
                symbols = universe.get('symbols')
                if not isinstance(symbols, list):
                    raise RuntimeError('public_universe symbols unavailable')
                context_symbols = read_portfolio_context_symbols(self.portfolio_context_path)
                token = (decision_time, view.cache_token(), self.oi.state.get('head'),
                         tuple(context_symbols))
                if token == self.last_input_token and not oi_changed:
                    self.last_error = None
                    return True
                funding = []
                for symbol in symbols:
                    funding.extend(view.recent('funding', symbol, 31))
                # Builder consumes this facade synchronously while the SQLite
                # snapshot remains open. It does not materialize the complete
                # 2160 x universe raw candle panel in service memory.
                bars = _StoreBarMapping(view, symbols, self.bar_membership)
                snapshot = build_snapshot(bars, oi_rows, funding, universe=universe,
                                          decision_time=decision_time, as_of_ms=cutoff)
                pool = decide_candidate_pool(
                    snapshot, decision_time=decision_time, last_selected={})
                candidate_symbols = [candidate['symbol'] for candidate in pool['candidates']]
                correlation_symbols = sorted(set(candidate_symbols) | set(context_symbols))
                # Only current candidates plus the bounded active-portfolio
                # context are read. The 800-row bound leaves room for close
                # revisions without an all-universe history materialization.
                correlation_source = {
                    symbol: view.recent('klines', symbol, 800)
                    for symbol in correlation_symbols
                }
                correlations = build_correlation_evidence(
                    correlation_source, candidate_symbols=correlation_symbols,
                    snapshot_id=snapshot['snapshot_id'], decision_time=decision_time,
                    as_of_ms=cutoff)
                correlations['candidate_symbols'] = sorted(candidate_symbols)
                correlations['context_symbols'] = context_symbols
            decision = decide(snapshot, decision_time=decision_time, last_selected={})
            decision.update(runtime_authority=RUNTIME_AUTHORITY, execution_authority='NONE',
                            intent=None, order=None,
                            accepted_selection_state='NOT_BOUND')
            monitoring = build_monitoring_snapshot(snapshot, decision)
            pool.update(runtime_authority=RUNTIME_AUTHORITY, execution_authority='NONE',
                        intent=None, order=None, accepted_selection_state='NOT_BOUND')
            correlations.update(runtime_authority=RUNTIME_AUTHORITY,
                                execution_authority='NONE')
            portfolio_monitoring = build_portfolio_monitoring_snapshot(pool, correlations)
            atomic_write_json(self.feature_path, snapshot)
            atomic_write_json(self.decision_path, decision)
            atomic_write_json(self.portfolio_pool_path, pool)
            atomic_write_json(self.portfolio_correlation_path, correlations)
            # Publish the bounded UI projection last so it never announces a
            # decision before the durable feature and decision artifacts exist.
            atomic_write_json(self.monitoring_path, monitoring)
            atomic_write_json(self.portfolio_monitoring_path, portfolio_monitoring)
            self.last_input_token = token
            self.last_success_ms = now_ms()
            self.last_snapshot_id = snapshot.get('snapshot_id')
            self.last_error = None
            self.rebuild_count += 1
            return True
        except Exception as exc:
            self.last_error = f'{type(exc).__name__}:{exc}'
            logging.exception('CPC diagnostic snapshot tick failed')
            return False
        finally:
            duration = (time.monotonic_ns() - started_ns) // 1_000_000
            self.last_tick_duration_ms = duration
            if self.rebuild_count > rebuild_before:
                self.last_rebuild_duration_ms = duration

    def status_payload(self) -> dict:
        current = now_ms()
        return {'schema_version': SCHEMA_VERSION, 'runtime_authority': RUNTIME_AUTHORITY,
                'execution_authority': 'NONE', 'updated_at_ms': current,
                'interval_seconds': self.interval_seconds, 'tick_count': self.tick_count,
                'rebuild_count': self.rebuild_count, 'last_success_ms': self.last_success_ms,
                'last_success_age_ms': None if self.last_success_ms is None else current-self.last_success_ms,
                'last_snapshot_id': self.last_snapshot_id, 'last_error': self.last_error,
                'last_tick_duration_ms': self.last_tick_duration_ms,
                'last_rebuild_duration_ms': self.last_rebuild_duration_ms,
                'health_state': 'HEALTHY' if self.last_error is None and self.last_success_ms else 'UNAVAILABLE',
                'oi_reader': self.last_oi_status,
                'limits': {'oi_exact_grid_keys_per_symbol': self.oi.retention,
                           'funding_event_keys_per_symbol': 31,
                           'closed_1h_event_keys_per_symbol': 2160},
                'outputs': {'feature': self.feature_path.as_posix(),
                            'decision': self.decision_path.as_posix(),
                            'monitoring': self.monitoring_path.as_posix(),
                            'portfolio_pool': self.portfolio_pool_path.as_posix(),
                            'portfolio_correlations': self.portfolio_correlation_path.as_posix(),
                            'portfolio_monitoring': self.portfolio_monitoring_path.as_posix()}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--interval-seconds', type=float, default=DEFAULT_INTERVAL_SECONDS)
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--legacy-public-oi-endpoint')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    service = CPCSnapshotService(args.root, interval_seconds=args.interval_seconds,
                                 legacy_public_oi_endpoint=args.legacy_public_oi_endpoint)
    try:
        while True:
            ok = service.tick()
            atomic_write_json(service.status_path, service.status_payload())
            if args.once:
                return 0 if ok else 1
            time.sleep(next_tick_delay_seconds(now_ms(), service.interval_seconds))
    finally:
        service.close()


if __name__ == '__main__':
    raise SystemExit(main())

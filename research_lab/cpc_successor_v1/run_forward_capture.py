"""Bounded read-only-exchange forward capture; no order submission API."""
from __future__ import annotations

import argparse
import asyncio
import json
import time
import shutil
import sqlite3
from contextlib import closing
import urllib.parse
import urllib.request
from pathlib import Path

from .capture_store import CaptureStore, pending_snapshots, candidate_has_snapshot
from .forward_ledger import ForwardLedger
from .materializer import materialize_setup_snapshot
from .outcomes import label_outcome
from .timing_evidence import build_timing_evidence
from .liquidity_cost import build_liquidity_cost_evidence
from .run_live_liquidity_probe import _public_depth
from .run_structure_sweep import _atomic_json
from .worker_runtime import MarkStream, WriterLock
from .mark_archive import archive_batch
from .funding import freeze_basis, attach_pending


def validate_shortlist(sweep, policy, now):
    if sweep.get('schema_version') != 'CPCSuccessorStructureShortlistV1':
        raise ValueError('shortlist_schema_invalid')
    if sweep.get('runtime_authority') != 'NONE' or sweep.get('execution_authority') != 'NONE':
        raise ValueError('shortlist_authority_invalid')
    if sweep.get('eligible_for_execution') is not False:
        raise ValueError('shortlist_execution_flag_invalid')
    if not 0 <= now - int(sweep['as_of_ms']) <= policy['max_snapshot_age_ms']:
        raise ValueError('shortlist_stale_or_future')
    if not 0 <= now - int(sweep['decision_time']) <= policy['max_decision_age_ms']:
        raise ValueError('decision_stale_or_future')
    strict = sweep['shortlist']
    use_controls = policy.get('include_rejected_measurement_controls', False)
    rows = sweep.get('measurement_watchlist', strict) if use_controls else strict
    if not isinstance(rows, list) or len(rows) > policy['max_shortlist']:
        raise ValueError('shortlist_resource_bound')
    identities = set()
    for row in rows:
        if row.get('decision_time') != sweep['decision_time'] or row.get('status') != 'EVIDENCE_READY':
            raise ValueError('shortlist_row_identity_invalid')
        if row.get('runtime_authority') != 'NONE' or row.get('execution_authority') != 'NONE':
            raise ValueError('shortlist_row_authority_invalid')
        identity = (row['symbol'], row['side'])
        if identity in identities or row['side'] not in ('long', 'short'):
            raise ValueError('shortlist_duplicate_or_invalid_side')
        if not row['symbol'].isalnum() or not row['symbol'].endswith('USDT'):
            raise ValueError('shortlist_symbol_invalid')
        if use_controls and 'measurement_watchlist' in sweep:
            cohort = row.get('measurement_cohort')
            reasons = row.get('selection_rejection_reasons')
            if cohort not in ('STRICT_ELIGIBLE', 'REJECTED_CONTROL') or not isinstance(reasons, list):
                raise ValueError('measurement_cohort_invalid')
            if (cohort == 'REJECTED_CONTROL') != bool(reasons):
                raise ValueError('measurement_rejection_identity_invalid')
        identities.add(identity)
    return rows


def _five_minute_bars(symbol, decision):
    query = urllib.parse.urlencode({'symbol': symbol, 'interval': '5m',
                                   'startTime': decision + 1, 'limit': 12})
    with urllib.request.urlopen('https://fapi.binance.com/fapi/v1/klines?' + query, timeout=8) as response:
        raw = json.loads(response.read(1_000_000))
    return [{'open_time': int(row[0]), 'close_time': int(row[6]),
             'open': row[1], 'high': row[2], 'low': row[3], 'close': row[4]} for row in raw]


def _materialize(root, row, gateway, policy):
    symbol, side, decision = row['symbol'], row['side'], row['decision_time']
    bars = _five_minute_bars(symbol, decision)
    static = gateway.capture_candidate_static_evidence(symbol)
    quote, depth = _public_depth(symbol)
    now = time.time_ns() // 1_000_000
    if now - decision > policy['max_decision_age_ms']:
        raise ValueError('decision_expired_during_measurement')
    # Structure uses the exact close derived from its impulse start + extension.
    movement = row['movement']
    reference = row['signal_reference']
    risk = movement['risk_distance']
    timing = build_timing_evidence(symbol=symbol, side=side, decision_time=decision,
        as_of_ms=now, signal_reference=reference, risk_distance=risk, closed_5m_bars=bars)
    market = build_liquidity_cost_evidence(symbol=symbol, side=side, as_of_ms=now,
        signal_reference=reference, risk_distance=risk, gross_target_r=policy['gross_target_r'],
        entry_notional_usdt=policy['diagnostic_notional_usdt'], quote=quote, depth=depth,
        commission=static['commission'], max_quote_age_ms=5000, max_depth_age_ms=5000,
        max_commission_age_ms=60000)
    return materialize_setup_snapshot(structure=row, timing=timing, liquidity_cost=market)


async def capture(root, policy, report, stream=None):
    runtime = root / 'research_lab/runtime'
    sweep = json.loads((runtime / 'cpc_successor_structure_sweep_latest.json').read_text())
    ledger = ForwardLedger(runtime / 'cpc_successor_forward.sqlite')
    store = CaptureStore(runtime / 'cpc_successor_mark_capture.sqlite')
    pending = pending_snapshots(ledger, limit=policy['max_shortlist'])
    try:
        rows = validate_shortlist(sweep, policy, time.time_ns() // 1_000_000)
    except ValueError as exc:
        if str(exc) not in ('shortlist_stale_or_future', 'decision_stale_or_future'):
            raise
        rows = []
        report['diagnostics'].append({'reason': str(exc), 'new_admissions': 'BLOCKED'})
    new_rows = [row for row in rows if not candidate_has_snapshot(
        ledger, row['decision_time'], row['symbol'], row['side'])]
    new_rows = [row for row in new_rows if store.can_attempt(row, time.time_ns() // 1_000_000,
        maximum=policy.get('max_measurement_attempts_per_candidate', 3),
        interval_ms=policy.get('measurement_retry_interval_ms', 300_000))]
    new_rows = new_rows[:max(0, policy['max_shortlist'] - len(pending))]
    symbols = sorted({row['symbol'] for row in pending + new_rows})
    report.update(shortlist_count=len(sweep['shortlist']), measurement_watchlist_count=len(rows),
                  rejected_control_count=sum(r.get('measurement_cohort') == 'REJECTED_CONTROL' for r in rows),
                  pending_count=len(pending), subscribed_symbols=symbols)
    if not symbols:
        if stream is not None:
            await stream.subscribe([])
        report['health_state'] = ('DEGRADED' if report['diagnostics'] else
            'IDLE_MEASUREMENT_BUDGET' if rows else 'IDLE_NO_SHORTLIST')
        return report
    from research_lab.alpha_program_v1.cpc_v4_gateway import build_cpc_v4_gateway
    own_stream = stream is None
    stream = stream or MarkStream(store)
    before = stream.events_received
    try:
        await stream.subscribe(symbols)
        if stream.error_code:
            raise ValueError('mark_stream_not_ready')
        if new_rows:
            settings = json.loads((root / 'execution_layer_v4/config/settings.json').read_text())
            gateway = build_cpc_v4_gateway(settings)
            for row in new_rows:
                store.record_attempt(row, time.time_ns() // 1_000_000)
                report['measurement_attempts'] += 1
                try:
                    result = await asyncio.to_thread(_materialize, root, row, gateway, policy)
                    if result['status'] == 'MATERIALIZED':
                        snapshot = result['snapshot']
                        ledger.append_snapshot(snapshot, inserted_at_ms=time.time_ns() // 1_000_000)
                        store.record_admission(snapshot)
                        report['snapshots_inserted'] += 1
                    else:
                        report['diagnostics'].append({'symbol': row['symbol'], 'reasons': result['reason_codes']})
                except Exception as exc:
                    report['diagnostics'].append({'symbol': row['symbol'], 'reason': type(exc).__name__})
        # The shared stream remains open during evaluation and between cycles.
        await asyncio.sleep(policy['capture_seconds'])
    finally:
        if own_stream:
            await stream.close()
        report['mark_events_received'] = stream.events_received - before
        report['transport_reconnects'] = stream.reconnects
        report['transport_error'] = stream.error_code
    for snapshot in pending_snapshots(ledger, limit=policy['max_shortlist']):
        end = snapshot['evidence_frozen_at_ms'] + policy['horizon_ms'] + policy['max_inter_event_gap_ms']
        events = store.events(snapshot['symbol'], snapshot['evidence_frozen_at_ms']-20_000, end,
                              limit=policy['max_mark_events_per_snapshot']+20)
        result = label_outcome(snapshot=snapshot, price_events=events, horizon_ms=policy['horizon_ms'],
            max_initial_gap_ms=policy['max_initial_gap_ms'], max_inter_event_gap_ms=policy['max_inter_event_gap_ms'])
        if result['status'] == 'CLOSED':
            ledger.append_outcome(result, inserted_at_ms=time.time_ns() // 1_000_000,
                                 funding_basis=freeze_basis(snapshot, result, events))
            report['outcomes_inserted'] += 1
        else:
            if result['reason_codes'] != ['outcome_horizon_not_closed']:
                report['diagnostics'].append({'snapshot_id': snapshot['snapshot_id'], 'reasons': result['reason_codes']})
            terminal = result['reason_codes'][0] in ('initial_price_event_gap', 'inter_event_gap',
                'duplicate_price_event_identity', 'horizon_terminal_gap')
            expired = time.time_ns() // 1_000_000 > end
            if terminal or expired:
                ledger.append_outcome(result, inserted_at_ms=time.time_ns() // 1_000_000)
    if report['mark_events_received'] == 0:
        report['diagnostics'].append({'reason': 'mark_stream_no_events'})
    if stream.error_code:
        report['diagnostics'].append({'reason': 'mark_stream_reconnecting', 'error': stream.error_code})
    report['health_state'] = 'DEGRADED' if report['diagnostics'] else 'HEALTHY'
    return report


def new_report():
    return {'schema_version': 'CPCSuccessorForwardCaptureStatusV1', 'runtime_authority': 'NONE',
            'execution_authority': 'NONE', 'eligible_for_execution': False, 'exchange_writes': 0,
            'measurement_attempts': 0, 'mark_events_received': 0, 'snapshots_inserted': 0,
            'outcomes_inserted': 0, 'diagnostics': []}


def check_disk_free(runtime, policy):
    if shutil.disk_usage(runtime).free < policy.get('min_disk_free_bytes', 2_147_483_648):
        raise ValueError('forward_disk_free_bound')


def check_disk(runtime, policy):
    check_disk_free(runtime, policy)
    # SQLite reuses pages reclaimed by archival; no live VACUUM is necessary.
    total = 0
    for path in runtime.glob('cpc_successor*.sqlite'):
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            pages = db.execute('PRAGMA page_count').fetchone()[0]
            free = db.execute('PRAGMA freelist_count').fetchone()[0]
            size = db.execute('PRAGMA page_size').fetchone()[0]
            total += (pages-free)*size
        wal = path.with_name(path.name + '-wal')
        if wal.exists():
            total += wal.stat().st_size
    if total >= policy.get('max_store_bytes', 1_073_741_824):
        raise ValueError('forward_store_size_bound')


async def run_worker(root, policy, *, continuous=False):
    runtime = root / 'research_lab/runtime'
    runtime.mkdir(parents=True, exist_ok=True)
    check_disk_free(runtime, policy)
    stream = MarkStream(CaptureStore(runtime / 'cpc_successor_mark_capture.sqlite')) if continuous else None
    last_archive = -float('inf')
    last_funding = -float('inf')
    try:
        while True:
            report = new_report()
            try:
                check_disk_free(runtime, policy)
                if policy.get('archive_enabled', False) and time.monotonic()-last_archive >= policy.get('archive_interval_seconds', 60):
                    report['archive'] = await asyncio.to_thread(archive_batch,
                        CaptureStore(runtime / 'cpc_successor_mark_capture.sqlite'),
                        ForwardLedger(runtime / 'cpc_successor_forward.sqlite'),
                        root / 'data_lake/cpc_successor/mark_archive',
                        now_ms=time.time_ns() // 1_000_000,
                        retention_ms=policy.get('mark_hot_retention_ms', 172_800_000),
                        batch_size=policy.get('archive_batch_size', 5000))
                    last_archive = time.monotonic()
                check_disk(runtime, policy)
                await capture(root, policy, report, stream=stream)
                if time.monotonic()-last_funding >= 60:
                    funding = await asyncio.to_thread(attach_pending, root,
                        ForwardLedger(runtime / 'cpc_successor_forward.sqlite'),
                        as_of_ms=time.time_ns() // 1_000_000)
                    _atomic_json(runtime / 'cpc_successor_funding_latest.json', funding)
                    report['funding'] = funding
                    last_funding = time.monotonic()
            except Exception as exc:
                report.update(health_state='DEGRADED', error_code=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
                # On resource failure, stop all writes before retrying the disk check.
                if stream is not None:
                    await stream.close()
            report['updated_at_ms'] = time.time_ns() // 1_000_000
            _atomic_json(runtime / 'cpc_successor_forward_capture_latest.json', report)
            print(json.dumps(report, sort_keys=True), flush=True)
            if not continuous:
                return 1 if report['health_state'] == 'DEGRADED' else 0
            await asyncio.sleep(policy.get('worker_poll_seconds', 5))
    finally:
        if stream is not None:
            await stream.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--project-root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--continuous', action='store_true')
    args = parser.parse_args()
    root = args.project_root.resolve()
    policy = json.loads((root / 'research_lab/config/cpc_successor_forward_capture_v1.json').read_text())
    # Lock errors do not overwrite the active writer's status file.
    with WriterLock(root / 'research_lab/runtime/cpc_successor_forward.lock'):
        return asyncio.run(run_worker(root, policy, continuous=args.continuous))


if __name__ == '__main__':
    raise SystemExit(main())

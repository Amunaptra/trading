from __future__ import annotations

import json
import gzip
import hashlib
import math
import os
import sqlite3
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from functools import wraps
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


APP_VERSION = "execution_layer_v4_ui_v1"
ROOT = Path(os.environ.get("EXECUTION_V4_ROOT", "/srv/ai-server/trading/execution_layer_v4"))
AUTH_PATH = ROOT / "secrets" / "admin_auth.json"
RESEARCH_REPORTS = Path("/srv/ai-server/trading/research_lab/reports")
RESEARCH_RUNTIME = Path("/srv/ai-server/trading/research_lab/runtime")
SHADOW_V4_COMPARISON = RESEARCH_REPORTS / "shadow_vs_v4_comparison.json"
V4_EFFECTIVENESS_REPORT = RESEARCH_REPORTS / "v4_policy_effectiveness_shadow_style_report.json"
V4_CLOSED_TRADES_DB_READ_MODEL = RESEARCH_REPORTS / "v4_closed_trades_db_read_model.json"
# Bounded, read-only measurement-layer reports (Phases 1-5). None of these
# carry setup/signal/order/execution authority; the UI only displays them.
DEVELOPMENT_READINESS_REPORT = RESEARCH_REPORTS / "development_readiness_latest.json"
LIQUIDATION_BINS_REPORT = RESEARCH_REPORTS / "liquidation_15m_bins_latest.json"
OI_DESTRUCTION_REPORT = RESEARCH_REPORTS / "oi_destruction_measurements_latest.json"
STABILIZATION_REPORT = RESEARCH_REPORTS / "stabilization_measurements_latest.json"
CPC_MONITORING_SNAPSHOT = RESEARCH_RUNTIME / "cpc_monitoring_snapshot.json"
CPC_SNAPSHOT_SERVICE_STATUS = RESEARCH_RUNTIME / "cpc_snapshot_service_status.json"
CPC_RUNTIME_STATUS = RESEARCH_RUNTIME / "cpc_runtime_status.json"
CPC_EXECUTION_JOURNAL = RESEARCH_RUNTIME / "cpc_execution_events.jsonl"
CPC_PORTFOLIO_MONITORING_SNAPSHOT = RESEARCH_RUNTIME / "cpc_portfolio_monitoring_snapshot.json"
CPC_PORTFOLIO_RUNTIME_STATUS = RESEARCH_RUNTIME / "cpc_portfolio_runtime_status.json"
CPC_FUNDING_TELEMETRY_LATEST = RESEARCH_RUNTIME / "cpc_funding_no_variation_telemetry.json"
CPC_FUNDING_TELEMETRY_STATUS = RESEARCH_RUNTIME / "cpc_funding_telemetry_status.json"
CPC_ENTRY_TELEMETRY_LATEST = RESEARCH_RUNTIME / "cpc_entry_quality_telemetry_latest.json"
CPC_ENTRY_TELEMETRY_STATUS = RESEARCH_RUNTIME / "cpc_entry_quality_telemetry_status.json"
CPC_EXPLOSION_LATEST = RESEARCH_RUNTIME / "cpc_explosion_telemetry_latest.json"
CPC_EXPLOSION_STATUS = RESEARCH_RUNTIME / "cpc_explosion_telemetry_status.json"
CPC_EXPLOSION_TARGET_LATEST = RESEARCH_RUNTIME / "cpc_explosion_target_path_latest.json"
CPC_EXPLOSION_V2_LATEST = RESEARCH_RUNTIME / "cpc_explosion_v2_cohort_latest.json"
CPC_EXPLOSION_MAX_BYTES = 256 * 1024
CPC_EXPLOSION_STALE_SECONDS = 900.0
# ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007. A separate, additive read model;
# never shares a path with CPC_EXPLOSION_V2_LATEST above and never reads V1/V2
# ledgers or exchange state. The candidate id tuple is fixed and updated only
# in lockstep with an approved manifest version bump (the matrix is frozen
# after activation); the API never discovers candidates by globbing the
# directory.
CPC_EXPLOSION_V2_EXPERIMENTS_DIR = RESEARCH_RUNTIME / "cpc_explosion_v2_experiments"
CPC_EXPLOSION_V2_EXPERIMENTS_INDEX = CPC_EXPLOSION_V2_EXPERIMENTS_DIR / "index_latest.json"
CPC_EXPLOSION_V2_EXPERIMENT_IDS = ("v2_c0_baseline", "v2_c1_risk_floor_50", "v2_c2_cost_stress_15")
CPC_EXPLOSION_V2_EXPERIMENTS_MAX_BYTES = 1024 * 1024
TRUSTED_CLOSED_CUTOFF = ROOT / "runtime" / "v4_trusted_closed_cutoff.json"
ENGINE_LABELS = {
    "pro_scalp_long_5m": "5m ProScalp Long",
    "pro_scalp_short_5m": "5m ProScalp Short",
    "intraday_long_15m": "15m Intraday Long",
    "intraday_short_15m": "15m Intraday Short",
    "swing_long_4h": "4h Swing Long",
    "swing_short_4h": "4h Swing Short",
}
PROFIT_LOCK_TIMEFRAMES = ("15m", "1h", "4h")
ACTIVE_CLOSED_SOURCE_LABELS = frozenset({"Signal", "CPC"})
CURRENT_REPORTING_COHORT_ID = "cpc_successor_v1"
SUCCESSOR_EVALUATION_POLICY = ROOT / 'config' / 'successor_evaluation_v2.json'
UI_EVALUATION_EPOCH = ROOT / 'config' / 'ui_evaluation_epoch_v1.json'

COVERAGE_UI_MEMBERSHIP_SEAL = "3fcdc0299c2202f7fa97485dc6301af00553ce63f18d9dae7f9e871379813de4"


def coverage_overview_payload(*, offset: int = 0, limit: int | None = None, symbol_filter: str = '') -> dict[str, Any]:
    """Two bounded RO files; no history scan, database, or exchange access."""
    result = dict(schema_version="CPCSuccessorCoverageUiV2.1", read_only=True,
                  runtime_authority="NONE", execution_authority="NONE", orders_enabled=False,
                  eligible_for_execution=False, economic_validation=False, updated_at=utc_now(),
                  health_state="DEGRADED", source_available=False, rows=[], market_rows=[],
                  latest_reason_counts={}, counters=None, diagnostics=[])
    now = time.time()*1000
    path = RESEARCH_RUNTIME / "entry_v2_coverage/status.json"

    def bounded(path: Path, size: int) -> dict:
        with path.open('rb') as handle:
            raw = handle.read(size+1)
        if len(raw) > size:
            raise ValueError('snapshot_size_bound')
        value = json.loads(raw, parse_constant=lambda _: None)
        if not isinstance(value, dict):
            raise ValueError('snapshot_object_required')
        return value

    def integer(value):
        if type(value) is not int or value < 0:
            raise ValueError('snapshot_integer_invalid')
        return value

    def number(value):
        return value if type(value) in (int, float) and math.isfinite(value) else None

    def codes(value):
        if not isinstance(value, list) or any(not isinstance(x, str) for x in value):
            raise ValueError('snapshot_reason_codes_invalid')
        return [x[:160] for x in value[:6]]

    def none_authority(value, orders=False):
        if (any(value.get(k) != 'NONE' for k in ('runtime_authority', 'execution_authority'))
                or value.get('eligible_for_execution') is not False
                or (orders and value.get('orders_enabled') is not False)):
            raise ValueError('snapshot_authority_invalid')

    try:
        membership_name='cpc_successor_coverage_membership_v2_1.json'
        membership_seal=COVERAGE_UI_MEMBERSHIP_SEAL
        activation_path=ROOT/'config/successor_demo_activation_v2.json'
        if activation_path.exists():
            activation=bounded(activation_path,16*1024)
            relative=activation.get('membership_path','research_lab/config/'+membership_name)
            if relative not in ('research_lab/config/cpc_successor_coverage_membership_v2_1.json',
                                'research_lab/config/cpc_successor_coverage_membership_capacity64.json',
                                'research_lab/config/cpc_successor_coverage_membership_survivors63.json',
                                'research_lab/config/cpc_successor_coverage_membership_full_universe.json'):
                raise ValueError('snapshot_membership_path_invalid')
            membership_name=relative.rsplit('/',1)[-1]
            membership_seal=activation['membership_sha256']
        manifest = bounded(RESEARCH_RUNTIME.parent / ('config/'+membership_name), 256*1024)
        body = {k: v for k, v in manifest.items() if k != 'membership_sha256'}
        if (manifest.get('membership_sha256') != membership_seal
                or hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() != membership_seal):
            raise ValueError('snapshot_membership_seal_invalid')
        none_authority(manifest, orders=True)
        full_universe=manifest.get('schema_version')=='CPCSuccessorCoverageMembershipV2FullUniverse'
        if full_universe:
            # UI may run with gunicorn's cwd=ui rather than the project root.
            if str(ROOT.parent) not in sys.path:sys.path.insert(0,str(ROOT.parent))
            from research_lab.cpc_successor_v1.full_universe_contract_v2 import validate_full_universe
            validate_full_universe(manifest)
            path=RESEARCH_RUNTIME/'entry_v2_coverage/status_ui.json'
        symbols = manifest['symbols']
        if (not isinstance(symbols, list) or not full_universe and len(symbols) not in (32,63,64)
                or any(not isinstance(x, str) for x in symbols) or symbols != sorted(set(symbols))):
            raise ValueError('snapshot_membership_invalid')
        # Older full writers validated compact JSON but emitted indent=2.
        # Read that bounded encoding without accepting a larger logical snapshot.
        source = bounded(path, 2*1024*1024 if full_universe else 1024*1024)
        if full_universe:
            from research_lab.cpc_successor_v1.run_coverage_feed_v2 import compact_ui_status
            source = compact_ui_status(source)
        if full_universe and len(json.dumps(source, sort_keys=True, separators=(',', ':'),
                                            ensure_ascii=False).encode('utf-8')) > 1024*1024:
            raise ValueError('snapshot_size_bound')
        none_authority(source, orders=True)
        if (source.get('schema_version') != 'CPCSuccessorCoverageStatusV2'
                or source.get('membership_sha256') != membership_seal
                or source.get('symbols') != symbols or source.get('exchange_writes') != 0
                or source.get('economic_validation') is not False):
            raise ValueError('snapshot_contract_invalid')
        stamp = integer(source['generated_at_ms'])
        age_seconds = (now-stamp)/1000
        if not -1 <= age_seconds <= 60:
            raise ValueError('snapshot_stale_or_future')
        started = integer(source['started_at_ms'])
        if not 0 < started <= stamp:
            raise ValueError('snapshot_generation_invalid')
        latest = source['latest_results']
        scheduler = source['market_scheduler']
        none_authority(scheduler, orders=True)
        market = scheduler['latest_results']
        if (not isinstance(latest, dict) or not isinstance(market, dict)
                or not set(latest).issubset(symbols) or not set(market).issubset(symbols)):
            raise ValueError('snapshot_rows_invalid')
        rows, market_rows, reasons = [], [], Counter()
        eligibility=source.get('symbol_eligibility',manifest.get('symbol_eligibility',{}))
        if not isinstance(eligibility,dict) or not set(eligibility).issubset(symbols):
            raise ValueError('snapshot_eligibility_invalid')
        compatible=manifest.get('demo_compatible_symbols')
        missing=source['missing_context_symbols']
        if not isinstance(missing,list) or not set(missing).issubset(symbols):
            raise ValueError('snapshot_context_invalid')
        inactive=source.get('inactive_symbols',{})
        history_errors=source.get('history_errors',{})
        context_errors=source.get('context_errors',{})
        if not all(isinstance(value,dict) for value in (inactive,history_errors,context_errors)):
            raise ValueError('snapshot_symbol_health_invalid')
        additions=source.get('unapproved_public_symbols',[])
        if (not set(inactive).issubset(symbols) or not isinstance(additions,list)
                or len(additions)>1024 or any(not isinstance(s,str) for s in additions)
                or additions!=sorted(set(additions)) or set(additions).intersection(symbols)):
            raise ValueError('snapshot_current_public_membership_invalid')
        latest_closed=(int(now)+1)//300000*300000-1
        latest_evaluated={s for s,work in latest.items() if work.get('close_time')==latest_closed
            and any(side in work.get('results',{}) for side in ('long','short'))}
        for symbol in symbols:
            work = latest.get(symbol, {})
            close = work.get('close_time')
            if close is not None and not started <= integer(close) <= stamp:
                raise ValueError('snapshot_close_identity_invalid')
            for side in ('long', 'short'):
                entry = work.get('results', {}).get(side)
                row = dict(symbol=symbol, side=side, close_time=close, status='NOT_EVALUATED',
                           reason_codes=[], close_to_evaluation_ms=number(work.get('close_to_evaluation_ms')),
                           close_age_seconds=None if close is None else round((now-close)/1000, 1),
                           stale=close is None or now-close > 315000)
                support=eligibility.get(symbol,{})
                if not isinstance(support,dict):raise ValueError('snapshot_eligibility_row_invalid')
                row.update(demo_compatibility=str(support.get('demo_compatibility',
                    'SUPPORTED' if compatible is not None and symbol in compatible else
                    'UNSUPPORTED' if compatible is not None else 'UNKNOWN'))[:80],
                    eligibility_reason_codes=codes(support.get('reason_codes',[])))
                if row['demo_compatibility']=='UNSUPPORTED' and 'demo_symbol_not_tradeable' not in row['eligibility_reason_codes']:
                    row['eligibility_reason_codes'].append('demo_symbol_not_tradeable')
                if entry:
                    none_authority(entry)
                    if entry.get('symbol') != symbol or entry.get('side') != side or entry.get('work_close_time') != close:
                        raise ValueError('snapshot_entry_identity_invalid')
                    row.update(status=str(entry['status'])[:80], reason_codes=codes(entry['reason_codes']),
                               regime_direction=entry.get('regime_context', {}).get('direction'),
                               regime_confidence=number(entry.get('regime_context', {}).get('confidence')))
                elif work.get('results', {}).get('source'):
                    # Source-level rejection has no side decision; do not call it
                    # "not evaluated" or invent a valid structure/market join.
                    failure = work['results']['source']
                    row.update(status='UNAVAILABLE', reason_codes=codes(failure.get('reason_codes', [])))
                if full_universe and symbol in inactive:
                    row.update(status='UNAVAILABLE',reason_codes=['symbol_no_longer_public_trading'])
                elif full_universe and symbol in history_errors and row['stale']:
                    row.update(status='UNAVAILABLE',reason_codes=['public_history_unavailable',str(history_errors[symbol])[:160]])
                elif full_universe and symbol in missing:
                    row.update(status='UNAVAILABLE',reason_codes=['context_warming_or_unavailable']+
                        ([str(context_errors[symbol])[:160]] if symbol in context_errors else []))
                reasons.update(row['reason_codes'][:1])
                rows.append(row)
            observation = market.get(symbol)
            if not observation:
                continue
            observed_close = integer(observation['close_time'])
            completed = integer(observation['completed_at_ms'])
            if not started <= observed_close <= completed <= stamp:
                raise ValueError('snapshot_market_clock_invalid')
            joins = observation.get('joins', {})
            if not isinstance(joins, dict) or not set(joins).issubset({'long', 'short'}):
                raise ValueError('snapshot_market_sides_invalid')
            for side in joins or {'-': {}}:
                joined = joins.get(side, {})
                cost, geometry = joined.get('cost', {}), joined.get('current_geometry', {})
                if cost:
                    none_authority(cost)
                    if cost.get('symbol') != symbol or cost.get('side') != side:
                        raise ValueError('snapshot_cost_identity_invalid')
                status = joined.get('status', observation['status'])
                market_rows.append(dict(symbol=symbol, side=side, close_time=observed_close,
                    completed_at_ms=completed, status=str(status)[:80],
                    reason_codes=codes(joined.get('reason_codes', observation.get('reason_codes', []))),
                    same_latest_close=close == observed_close,
                    window_fresh=close == observed_close and 0 <= now-observed_close <= 15000,
                    close_age_seconds=round((now-observed_close)/1000, 1),
                    entry=number(geometry.get('entry_vwap')), stop=number(geometry.get('stop_price')),
                    target=number(geometry.get('target_price')), extension_r=number(geometry.get('entry_extension_r')),
                    room_r=number(geometry.get('remaining_target_space_r')),
                    estimated_cost_r=number(cost.get('estimated_cost_r')),
                    estimated_net_target_r=number(cost.get('cost_adjusted_target_r'))))
        counters = {k: integer(v) for k, v in source['counters'].items() if len(k) <= 100}
        missing = source['missing_context_symbols']
        if not isinstance(missing, list) or not set(missing).issubset(symbols):
            raise ValueError('snapshot_context_invalid')
        filtered_symbols=[s for s in symbols if symbol_filter.upper()[:40] in s]
        page_size=(50 if full_universe else len(symbols)) if limit is None else max(1,min(100,limit))
        page_start=max(0,min(offset,max(0,(len(filtered_symbols)-1)//page_size*page_size)))
        selected=set(filtered_symbols[page_start:page_start+page_size])
        result.update(source_available=True, source_age_seconds=round(age_seconds, 1),
            generated_at_ms=stamp, started_at_ms=started, membership_sha256=membership_seal,
            symbol_count=len(symbols), context_ready_count=len(symbols)-len(set(missing)), missing_context_symbols=missing,
            connected=source.get('connected') is True, subscription_acknowledged=source.get('subscription_acknowledged') is True,
            full_universe=full_universe, source_snapshot_path=path.name,
            demo_compatibility_checked_at_ms=manifest.get('demo_checked_at_ms'),
            current_public_symbol_count=len(symbols)-len(inactive)+len(additions),
            unapproved_public_symbols=additions,
            latest_evaluated_symbol_count=len(latest_evaluated),
            latest_unavailable_symbol_count=len({r['symbol'] for r in rows if r['status']=='UNAVAILABLE'}),
            demo_supported_symbol_count=len({r['symbol'] for r in rows if r['demo_compatibility']=='SUPPORTED'}),
            demo_unsupported_symbol_count=len({r['symbol'] for r in rows if r['demo_compatibility']=='UNSUPPORTED'}),
            row_page=dict(offset=page_start,limit=page_size,total_symbols=len(filtered_symbols),filter=symbol_filter[:40]),
            rows=[r for r in rows if r['symbol'] in selected],
            market_rows=sorted(market_rows, key=lambda r: r['completed_at_ms'], reverse=True)[:128],
            latest_reason_counts=dict(reasons), counters=counters,
            pending=integer(scheduler['pending']), inflight=integer(scheduler['inflight']),
            diagnostic_notional_usdt=100, not_account_allocation=True,
            diagnostics=codes(source['health_reasons']),
            health_state='HEALTHY_SOURCE' if (source['health_state'] == 'HEALTHY_SOURCE'
                and not source['health_reasons'] and source.get('connected') is True
                and source.get('subscription_acknowledged') is True and not missing) else 'DEGRADED')
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError) as exc:
        result['diagnostics'] = [str(exc)[:200]]
    # Source still has NONE authority. Separate bounded Demo consumer proof,
    # never inferred from source observations or a stale UI execution row.
    # A failed status-file read says nothing about the exchange connection.
    # Keep authority unavailable, but expose a bounded, non-sensitive reason.
    result['demo_execution'] = dict(available=False,state='STATUS_UNAVAILABLE',orders_enabled=False,
                                    diagnostics=[])
    try:
        # Recorder health is repeated per quote shard in the producer status.
        # Read the bounded producer contract, then project only UI-needed fields;
        # do not return duplicate shard histories or relax freshness/authority.
        execution = bounded(ROOT / 'runtime/successor_demo_consumer_v2.json', 1024*1024)
        stamp = integer(execution['generated_at_ms'])
        # Source projection can overlap the consumer's next atomic publication.
        # Validate against read-completion time, not function-entry time.
        execution_now = time.time()*1000
        if (execution.get('schema_version') != 'SuccessorV4DemoConsumerStatusV2'
                or execution.get('environment') != 'binance_futures_demo'
                or execution.get('execution_authority') != 'V4_DEMO_SUCCESSOR_V2'
                or not isinstance(execution.get('active_reservations'),list)
                or len(execution['active_reservations'])>10
                or not isinstance(execution.get('recent_attempts',[]),list)
                or not all(isinstance(row,dict) for row in execution.get('recent_attempts',[])[:8])):
            raise ValueError('demo_consumer_status_invalid')
        if not 0 <= execution_now-stamp <= 20000:
            raise ValueError('demo_consumer_status_stale_or_future')
        if result.get('full_universe') and (execution.get('membership_sha256')!=result['membership_sha256']
                or execution.get('symbol_count')!=result['symbol_count']):
            raise ValueError('demo_consumer_membership_mismatch')
        quotes=execution.get('demo_quotes')
        if isinstance(quotes,dict):
            quotes={key:quotes[key] for key in ('connected','symbol_count','fresh_symbol_count',
                'connected_connection_count','connection_count','reconnects','subscription_acknowledged',
                'failed_subscription_batches','subscription_errors','error_type') if key in quotes
                and isinstance(quotes[key],(str,int,float,bool,type(None)))}
            evidence=(execution.get('demo_quotes') or {}).get('price_evidence')
            if isinstance(evidence,dict):
                quotes['price_evidence']={key:evidence[key] for key in ('writer_alive','error',
                    'last_write_ms','gap_count','watched_symbols','recording_total_bytes',
                    'recording_quota_bytes','recording_quota_fraction','complete_tick_coverage')
                    if key in evidence and isinstance(evidence[key],(str,int,float,bool,type(None)))}
        else:
            quotes=None
        result['demo_execution'] = dict(available=True,state=str(execution['state'])[:80],
            orders_enabled=execution.get('orders_enabled') is True,
            active_reservations=execution.get('active_reservations',[])[:10],
            latest_result=execution.get('latest_result'),generated_at_ms=stamp,
            recent_attempts=execution.get('recent_attempts',[])[:8],
            demo_quotes=quotes,demo_read_metrics=execution.get('demo_read_metrics'),
            counters=execution.get('counters'),diagnostics=[])
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        if isinstance(exc,FileNotFoundError): reason='demo_consumer_status_missing'
        elif isinstance(exc,PermissionError): reason='demo_consumer_status_unreadable'
        elif isinstance(exc,OSError): reason='demo_consumer_status_io_error'
        elif isinstance(exc,json.JSONDecodeError): reason='demo_consumer_status_json_invalid'
        else:
            allowed={'snapshot_size_bound','snapshot_object_required','snapshot_integer_invalid',
                     'demo_consumer_status_invalid','demo_consumer_status_stale_or_future',
                     'demo_consumer_membership_mismatch'}
            reason=str(exc) if str(exc) in allowed else 'demo_consumer_status_invalid'
        result['demo_execution']['diagnostics']=[reason]
    return result


def successor_overview_payload() -> dict[str, Any]:
    """Bounded observer read model, never exchange calls or ledger writes."""
    definitions = {
        "sweep": ("cpc_successor_structure_sweep_latest.json", "CPCSuccessorStructureShortlistV1", 4200),
        "sweep_worker": ("cpc_successor_sweep_worker_latest.json", "CPCSuccessorSweepWorkerStatusV1", 4200),
        "capture": ("cpc_successor_forward_capture_latest.json", "CPCSuccessorForwardCaptureStatusV1", 120),
        "funding": ("cpc_successor_funding_latest.json", "CPCSuccessorFundingStatusV1", 180),
    }
    result = {"schema_version": "CPCSuccessorUiOverviewV1", "read_only": True,
              "runtime_authority": "NONE", "execution_authority": "NONE",
              "eligible_for_execution": False, "mode": "OBSERVATION_ONLY",
              "updated_at": utc_now(), "sources": {}, "diagnostics": []}
    for name, (filename, schema, max_age) in definitions.items():
        path = RESEARCH_RUNTIME / filename
        try:
            with path.open('rb') as handle:
                raw = handle.read(256*1024+1)
            if len(raw) > 256*1024:
                raise ValueError('snapshot_size_bound')
            value = json.loads(raw)
            if (value.get('schema_version') != schema or value.get('runtime_authority') != 'NONE'
                    or value.get('execution_authority') != 'NONE' or value.get('eligible_for_execution') is not False):
                raise ValueError('snapshot_contract_invalid')
            stamp = value.get('updated_at_ms', value.get('as_of_ms'))
            age_seconds = (time.time()*1000-int(stamp))/1000
            if not -1 <= age_seconds <= max_age:
                raise ValueError('snapshot_stale_or_future')
            if any(key in value and not isinstance(value[key], list) for key in ('shortlist', 'diagnostics', 'measurement_watchlist')):
                raise ValueError('snapshot_rows_invalid')
            value['shortlist'] = value.get('shortlist', [])[:12]
            if 'measurement_watchlist' in value:
                value['measurement_watchlist'] = value['measurement_watchlist'][:12]
            value['diagnostics'] = value.get('diagnostics', [])[:12]
            result[name] = value
            result['sources'][name] = dict(path=str(path), age_seconds=round(age_seconds, 1), available=True)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            result[name] = {}
            result['sources'][name] = dict(path=str(path), available=False, reason=str(exc))
            result['diagnostics'].append(dict(stage=name, reason=str(exc)))
    path = RESEARCH_RUNTIME / 'cpc_successor_forward.sqlite'
    result['ledger'] = dict(available=False, counts=None, rows=[])
    try:
        deadline = time.monotonic()+.25
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=.2)) as db:
            db.set_progress_handler(lambda: int(time.monotonic()>deadline), 1000)
            counts = {name: db.execute('SELECT COUNT(*) FROM '+name).fetchone()[0]
                      for name in ('snapshots', 'outcomes', 'funding_labels')}
            counts['closed'] = db.execute('SELECT COUNT(*) FROM outcomes WHERE status="CLOSED"').fetchone()[0]
            counts['unavailable'] = counts['outcomes']-counts['closed']
            counts['rejected_controls'] = db.execute("SELECT COUNT(*) FROM snapshots WHERE "
                "json_extract(payload_json,'$.measurement_cohort')='REJECTED_CONTROL'").fetchone()[0]
            rows = db.execute('SELECT s.symbol,s.side,s.decision_time,s.snapshot_id,o.status,o.closed_at_ms,'
                'o.payload_json,f.payload_json,s.payload_json FROM snapshots s LEFT JOIN outcomes o ON o.snapshot_id=s.snapshot_id '
                'LEFT JOIN funding_labels f ON f.snapshot_id=s.snapshot_id ORDER BY s.decision_time DESC LIMIT 12').fetchall()
            projected = []
            for symbol, side, decision, identity, status, closed, outcome_raw, funding_raw, snapshot_raw in rows:
                outcome = json.loads(outcome_raw) if outcome_raw else {}
                funding = json.loads(funding_raw) if funding_raw else {}
                snapshot = json.loads(snapshot_raw)
                projected.append(dict(symbol=symbol, side=side, decision_time=decision, snapshot_id=identity,
                    measurement_cohort=snapshot.get('measurement_cohort', 'STRICT_ELIGIBLE'),
                    selection_rejection_reasons=snapshot.get('selection_rejection_reasons', [])[:6],
                    status=status or 'PENDING', closed_at_ms=closed, outcome=outcome.get('outcome'),
                    estimated_net_r_ex_funding=outcome.get('estimated_net_r_ex_funding'),
                    estimated_net_r_including_funding=funding.get('estimated_net_r_including_funding'),
                    reason_codes=outcome.get('reason_codes', [])[:6], funding_status=funding.get('status', 'NOT_COMPLETE')))
        result['ledger'] = dict(available=True, path=str(path), counts=counts, rows=projected)
    except (sqlite3.Error, OSError, ValueError, TypeError, AttributeError) as exc:
        result['diagnostics'].append(dict(stage='ledger', reason=str(exc)))
    if any(result.get(n, {}).get('health_state') == 'DEGRADED' for n in definitions):
        result['diagnostics'].append(dict(stage='worker', reason='worker_degraded'))
    result['health_state'] = 'DEGRADED' if result['diagnostics'] else 'HEALTHY'
    result['selection_state'] = ('UNAVAILABLE' if not result['sources']['sweep']['available'] else
        'ZERO_STRICT_CANDIDATES' if not result['sweep'].get('structurally_eligible_rows') else
        'STRICT_CANDIDATES_MEASUREMENT_ONLY')
    result['ok'] = not result['diagnostics']
    return result


def load_binance_client(settings: dict[str, Any]):
    src_path = ROOT / "src"
    if str(src_path) not in sys.path:
        sys.path.insert(0, str(src_path))
    from binance_client import BinanceClient  # noqa: WPS433

    return BinanceClient(settings)


def default_profit_lock() -> dict[str, Any]:
    return {
        "primary": True,
        "require_min_unrealized_r": False,
        "fee_buffer_usdt_by_timeframe": {"15m": "0.08", "1h": "0.08", "4h": "0.08", "default": "0.08"},
        "timeframe_tiers": {
            "15m": [
                {"name": "15m_protect_1_20_net", "trigger_profit_usdt": "1.60", "lock_profit_usdt": "1.20"},
                {"name": "15m_protect_0_95_net", "trigger_profit_usdt": "1.20", "lock_profit_usdt": "0.95"},
                {"name": "15m_protect_0_80_net", "trigger_profit_usdt": "0.90", "lock_profit_usdt": "0.80"},
            ],
            "1h": [
                {"name": "1h_protect_2_30_net", "trigger_profit_usdt": "3.00", "lock_profit_usdt": "2.30"},
                {"name": "1h_protect_1_50_net", "trigger_profit_usdt": "2.40", "lock_profit_usdt": "1.50"},
                {"name": "1h_protect_1_00_net", "trigger_profit_usdt": "1.70", "lock_profit_usdt": "1.00"},
            ],
            "4h": [
                {"name": "4h_protect_2_usdt", "trigger_profit_usdt": "3.00", "lock_profit_usdt": "2.00"},
                {"name": "4h_protect_1_40_net", "trigger_profit_usdt": "2.00", "lock_profit_usdt": "1.40"},
                {"name": "4h_protect_0_80_net", "trigger_profit_usdt": "1.00", "lock_profit_usdt": "0.80"},
            ],
        },
    }


def default_loss_stop_lock() -> dict[str, Any]:
    return {
        "enabled": True,
        "trigger_loss_usdt": "0.80",
        "lock_loss_usdt": "1.00",
        "min_initial_risk_usdt": "1.00",
        "enabled_timeframes": ["15m", "1h", "4h"],
        "min_improve_pct": "0.0001",
    }


def default_max_loss_cap() -> dict[str, Any]:
    return {
        "enabled": True,
        "max_loss_usdt": 1.0,
        "fee_buffer_usdt": 0.10,
        "mode": "post_fill_stop_cap",
        "notes": "Protection stop is capped from actual entry and actual filled quantity before submitting/repairing stops.",
    }


def default_staged_profit_lock() -> dict[str, Any]:
    return {
        "enabled": True,
        "min_improve_pct": "0.0001",
        "timeframe_tiers": {
            "15m": [
                {"name": "15m_tp1_area_lock", "trigger_r": "1.20", "lock_r": "0.80"},
                {"name": "15m_mid_lock", "trigger_r": "0.90", "lock_r": "0.55"},
                {"name": "15m_first_lock", "trigger_r": "0.65", "lock_r": "0.35"},
            ],
            "1h": [
                {"name": "1h_tp1_area_lock", "trigger_r": "1.80", "lock_r": "1.15"},
                {"name": "1h_mid_lock", "trigger_r": "1.35", "lock_r": "0.80"},
                {"name": "1h_first_lock", "trigger_r": "1.00", "lock_r": "0.55"},
            ],
            "4h": [
                {"name": "4h_tp1_area_lock", "trigger_r": "1.00", "lock_r": "0.50"},
                {"name": "4h_mid_lock", "trigger_r": "0.75", "lock_r": "0.35"},
                {"name": "4h_first_lock", "trigger_r": "0.55", "lock_r": "0.20"},
            ],
        },
    }


def admin_profit_lock_config(settings: dict[str, Any]) -> dict[str, Any]:
    cfg = default_profit_lock()
    mirror = settings.get("profit_lock_mirror") if isinstance(settings.get("profit_lock_mirror"), dict) else {}
    current = mirror.get("usdt_profit_lock") if isinstance(mirror.get("usdt_profit_lock"), dict) else {}
    cfg.update({k: v for k, v in current.items() if k not in {"timeframe_tiers", "fee_buffer_usdt_by_timeframe"}})
    fee = current.get("fee_buffer_usdt_by_timeframe") if isinstance(current.get("fee_buffer_usdt_by_timeframe"), dict) else {}
    cfg["fee_buffer_usdt_by_timeframe"] = {**cfg["fee_buffer_usdt_by_timeframe"], **fee}
    tiers = current.get("timeframe_tiers") if isinstance(current.get("timeframe_tiers"), dict) else {}
    merged_tiers = cfg["timeframe_tiers"]
    for timeframe in PROFIT_LOCK_TIMEFRAMES:
        rows = tiers.get(timeframe)
        if isinstance(rows, list) and rows:
            merged_tiers[timeframe] = rows
    cfg["timeframe_tiers"] = {
        timeframe: (merged_tiers.get(timeframe) or [])[:3]
        for timeframe in PROFIT_LOCK_TIMEFRAMES
    }
    return cfg


def admin_staged_profit_lock_config(settings: dict[str, Any]) -> dict[str, Any]:
    cfg = default_staged_profit_lock()
    mirror = settings.get("profit_lock_mirror") if isinstance(settings.get("profit_lock_mirror"), dict) else {}
    current = mirror.get("staged_r_profit_lock") if isinstance(mirror.get("staged_r_profit_lock"), dict) else {}
    cfg.update({k: v for k, v in current.items() if k != "timeframe_tiers"})
    tiers = current.get("timeframe_tiers") if isinstance(current.get("timeframe_tiers"), dict) else {}
    merged_tiers = cfg["timeframe_tiers"]
    for timeframe in PROFIT_LOCK_TIMEFRAMES:
        rows = tiers.get(timeframe)
        if isinstance(rows, list) and rows:
            merged_tiers[timeframe] = rows
    cfg["timeframe_tiers"] = {
        timeframe: (merged_tiers.get(timeframe) or [])[:3]
        for timeframe in PROFIT_LOCK_TIMEFRAMES
    }
    return cfg


def admin_loss_stop_lock_config(settings: dict[str, Any]) -> dict[str, Any]:
    cfg = default_loss_stop_lock()
    mirror = settings.get("profit_lock_mirror") if isinstance(settings.get("profit_lock_mirror"), dict) else {}
    current = mirror.get("loss_stop_lock") if isinstance(mirror.get("loss_stop_lock"), dict) else {}
    cfg.update(current)
    timeframes = cfg.get("enabled_timeframes")
    if not isinstance(timeframes, list):
        cfg["enabled_timeframes"] = ["15m", "1h", "4h"]
    return cfg


def admin_max_loss_cap_config(settings: dict[str, Any]) -> dict[str, Any]:
    cfg = default_max_loss_cap()
    current = settings.get("max_loss_cap") if isinstance(settings.get("max_loss_cap"), dict) else {}
    cfg.update(current)
    return cfg


def parse_profit_lock_payload(payload: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    out = admin_profit_lock_config({"profit_lock_mirror": {"usdt_profit_lock": current}})
    if "primary" in payload:
        out["primary"] = bool(payload.get("primary"))
    if "require_min_unrealized_r" in payload:
        out["require_min_unrealized_r"] = bool(payload.get("require_min_unrealized_r"))

    fee_payload = payload.get("fee_buffer_usdt_by_timeframe") if isinstance(payload.get("fee_buffer_usdt_by_timeframe"), dict) else {}
    fee = out.get("fee_buffer_usdt_by_timeframe") if isinstance(out.get("fee_buffer_usdt_by_timeframe"), dict) else {}
    for key in (*PROFIT_LOCK_TIMEFRAMES, "default"):
        if key in fee_payload:
            value = max(0.0, float(fee_payload.get(key) or 0))
            fee[key] = f"{value:g}"
    out["fee_buffer_usdt_by_timeframe"] = fee

    tiers_payload = payload.get("timeframe_tiers") if isinstance(payload.get("timeframe_tiers"), dict) else {}
    tiers_out: dict[str, list[dict[str, str]]] = {}
    for timeframe in PROFIT_LOCK_TIMEFRAMES:
        rows = tiers_payload.get(timeframe)
        if not isinstance(rows, list):
            rows = (out.get("timeframe_tiers") or {}).get(timeframe) or []
        clean_rows = []
        for idx, row in enumerate(rows[:3], start=1):
            if not isinstance(row, dict):
                continue
            trigger = max(0.01, float(row.get("trigger_profit_usdt") or 0))
            lock = max(0.01, float(row.get("lock_profit_usdt") or 0))
            if lock > trigger:
                raise ValueError(f"{timeframe} profit lock {idx}: lock trigger'dan buyuk olamaz")
            clean_rows.append(
                {
                    "name": str(row.get("name") or f"{timeframe}_admin_lock_{idx}").strip() or f"{timeframe}_admin_lock_{idx}",
                    "trigger_profit_usdt": f"{trigger:g}",
                    "lock_profit_usdt": f"{lock:g}",
                }
            )
        if len(clean_rows) != 3:
            raise ValueError(f"{timeframe} icin 3 profit lock noktasi gerekli")
        tiers_out[timeframe] = sorted(clean_rows, key=lambda row: float(row["trigger_profit_usdt"]), reverse=True)
    out["timeframe_tiers"] = tiers_out
    return out


def parse_staged_profit_lock_payload(payload: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    out = admin_staged_profit_lock_config({"profit_lock_mirror": {"staged_r_profit_lock": current}})
    if "enabled" in payload:
        out["enabled"] = bool(payload.get("enabled"))
    if "min_improve_pct" in payload:
        value = max(0.0, float(payload.get("min_improve_pct") or 0))
        out["min_improve_pct"] = f"{value:g}"

    tiers_payload = payload.get("timeframe_tiers") if isinstance(payload.get("timeframe_tiers"), dict) else {}
    tiers_out: dict[str, list[dict[str, str]]] = {}
    for timeframe in PROFIT_LOCK_TIMEFRAMES:
        rows = tiers_payload.get(timeframe)
        if not isinstance(rows, list):
            rows = (out.get("timeframe_tiers") or {}).get(timeframe) or []
        clean_rows = []
        for idx, row in enumerate(rows[:3], start=1):
            if not isinstance(row, dict):
                continue
            trigger = max(0.01, float(row.get("trigger_r") or 0))
            lock = max(0.01, float(row.get("lock_r") or 0))
            if lock > trigger:
                raise ValueError(f"{timeframe} R profit lock {idx}: lock_r trigger_r'den buyuk olamaz")
            clean_rows.append(
                {
                    "name": str(row.get("name") or f"{timeframe}_r_lock_{idx}").strip() or f"{timeframe}_r_lock_{idx}",
                    "trigger_r": f"{trigger:g}",
                    "lock_r": f"{lock:g}",
                }
            )
        if len(clean_rows) != 3:
            raise ValueError(f"{timeframe} icin 3 R profit lock noktasi gerekli")
        tiers_out[timeframe] = sorted(clean_rows, key=lambda row: float(row["trigger_r"]), reverse=True)
    out["timeframe_tiers"] = tiers_out
    return out


def parse_loss_stop_lock_payload(payload: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    out = admin_loss_stop_lock_config({"profit_lock_mirror": {"loss_stop_lock": current}})
    if "enabled" in payload:
        out["enabled"] = bool(payload.get("enabled"))
    for key in ("trigger_loss_usdt", "lock_loss_usdt", "min_initial_risk_usdt", "min_improve_pct"):
        if key in payload:
            value = max(0.0, float(payload.get(key) or 0))
            out[key] = f"{value:g}"
    if float(out.get("lock_loss_usdt") or 0) < float(out.get("trigger_loss_usdt") or 0):
        raise ValueError("loss stop lock: lock_loss_usdt trigger_loss_usdt'den kucuk olamaz")
    if "enabled_timeframes" in payload:
        selected = [str(x).lower() for x in payload.get("enabled_timeframes") or []]
        out["enabled_timeframes"] = [tf for tf in PROFIT_LOCK_TIMEFRAMES if tf in selected]
    return out


def parse_max_loss_cap_payload(payload: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    out = admin_max_loss_cap_config({"max_loss_cap": current})
    if "enabled" in payload:
        out["enabled"] = bool(payload.get("enabled"))
    if "max_loss_usdt" in payload:
        value = max(0.01, float(payload.get("max_loss_usdt") or 0))
        out["max_loss_usdt"] = value
    if "fee_buffer_usdt" in payload:
        value = max(0.0, float(payload.get("fee_buffer_usdt") or 0))
        out["fee_buffer_usdt"] = value
    if float(out.get("fee_buffer_usdt") or 0) >= float(out.get("max_loss_usdt") or 0):
        raise ValueError("max_loss_cap: fee_buffer_usdt max_loss_usdt'den kucuk olmali")
    out["mode"] = "post_fill_stop_cap"
    out["notes"] = "Protection stop is capped from actual entry and actual filled quantity before submitting/repairing stops."
    return out


def max_loss_cap_from_loss_stop_lock(loss_stop_lock: dict[str, Any], current_cap: dict[str, Any] | None = None) -> dict[str, Any]:
    cap = admin_max_loss_cap_config({"max_loss_cap": current_cap or {}})
    cap["enabled"] = bool(loss_stop_lock.get("enabled", True))
    cap["max_loss_usdt"] = float(loss_stop_lock.get("lock_loss_usdt") or cap.get("max_loss_usdt") or 1.0)
    cap["mode"] = "post_fill_stop_cap"
    cap["source"] = "profit_lock_mirror.loss_stop_lock.lock_loss_usdt"
    cap["notes"] = "Synced from Admin Loss Stop Lock / Lock Loss USDT; protection stops are capped from actual entry and actual filled quantity."
    return cap


def load_admin_auth() -> dict[str, Any]:
    return read_json(AUTH_PATH, {})


def require_admin(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if session.get("v4_admin_authenticated") is True:
            return func(*args, **kwargs)
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "admin_auth_required"}), 401
        return redirect(url_for("admin_login", next=request.path))

    return wrapper


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def read_env_file(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def atomic_write_env(path: Path, env: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered_keys = [
        "BINANCE_FUTURES_API_KEY",
        "BINANCE_FUTURES_API_SECRET",
        "BINANCE_FUTURES_BASE_URL",
        "BINANCE_FUTURES_RECV_WINDOW",
        "BINANCE_FUTURES_ENV_ROLE",
    ]
    lines = []
    for key in ordered_keys:
        if key in env and env[key] != "":
            lines.append(f"{key}={env[key]}")
    for key in sorted(k for k in env if k not in ordered_keys and env[k] != ""):
        lines.append(f"{key}={env[key]}")
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, path)
        os.chmod(path, 0o600)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def masked(value: Any) -> str:
    text = str(value or "")
    if not text:
        return ""
    if len(text) <= 8:
        return "********"
    return f"{text[:4]}...{text[-4:]}"


def build_admin_config() -> dict[str, Any]:
    settings_path = ROOT / "config" / "settings.json"
    settings = read_json(settings_path, {})
    risk = settings.get("risk") if isinstance(settings.get("risk"), dict) else {}
    controls = settings.get("engine_controls") if isinstance(settings.get("engine_controls"), dict) else {}
    disabled = set(controls.get("disabled_engines") or [])
    shadow_v4_mirror = settings.get("shadow_v4_mirror") if isinstance(settings.get("shadow_v4_mirror"), dict) else {}
    llm_v4_mirror = settings.get("llm_v4_mirror") if isinstance(settings.get("llm_v4_mirror"), dict) else {}
    env_path = Path(settings.get("env_file") or ROOT / "secrets" / "binance_futures_trade.env")
    env = read_env_file(env_path)
    engines = [
        {
            "name": name,
            "label": label,
            "enabled": name not in disabled,
            "disabled": name in disabled,
        }
        for name, label in ENGINE_LABELS.items()
    ]
    return {
        "ok": True,
        "updated_at": utc_now(),
        "settings_path": str(settings_path),
        "env_path": str(env_path),
        "base_url": settings.get("base_url") or env.get("BINANCE_FUTURES_BASE_URL") or "https://demo-fapi.binance.com",
        "public_base_url": settings.get("public_base_url") or "https://fapi.binance.com",
        "recv_window": settings.get("recv_window") or env.get("BINANCE_FUTURES_RECV_WINDOW") or 5000,
        "entry_mode": settings.get("entry_mode") or "market",
        "api_key_masked": masked(env.get("BINANCE_FUTURES_API_KEY") or env.get("BINANCE_API_KEY")),
        "has_api_secret": bool(env.get("BINANCE_FUTURES_API_SECRET") or env.get("BINANCE_API_SECRET")),
        "risk": {
            "default_margin_usdt": risk.get("default_margin_usdt", 10),
            "min_leverage": risk.get("min_leverage", 1),
            "leverage": risk.get("leverage", 10),
            "max_leverage": risk.get("max_leverage", 20),
            "margin_type": risk.get("margin_type", "ISOLATED"),
            "default_notional_usdt": risk.get("default_notional_usdt", 100),
            "max_notional_usdt": risk.get("max_notional_usdt", 100),
            "max_open_positions": risk.get("max_open_positions", 10),
        },
        "max_loss_cap": admin_max_loss_cap_config(settings),
        "profit_lock": admin_profit_lock_config(settings),
        "staged_profit_lock": admin_staged_profit_lock_config(settings),
        "loss_stop_lock": admin_loss_stop_lock_config(settings),
        "engine_controls": {
            "engines": engines,
            "disabled_engines": sorted(disabled),
        },
        "shadow_v4_mirror": {
            "enabled": bool(shadow_v4_mirror.get("enabled", True)),
            "queue_path": shadow_v4_mirror.get("queue_path"),
            "events_path": shadow_v4_mirror.get("events_path"),
            "grace_seconds": shadow_v4_mirror.get("grace_seconds", 15),
            "tail_lines": shadow_v4_mirror.get("tail_lines", 2000),
        },
        "llm_v4_mirror": {
            "enabled": bool(llm_v4_mirror.get("enabled", True)),
            "queue_path": llm_v4_mirror.get("queue_path"),
            "latest_signals_path": llm_v4_mirror.get("latest_signals_path"),
            "paper_positions_path": llm_v4_mirror.get("paper_positions_path"),
            "grace_seconds": llm_v4_mirror.get("grace_seconds", 15),
            "allowed_timeframes": llm_v4_mirror.get("allowed_timeframes") or [],
        },
    }


def update_admin_config(payload: dict[str, Any]) -> dict[str, Any]:
    settings_path = ROOT / "config" / "settings.json"
    settings = read_json(settings_path, {})
    if not isinstance(settings, dict):
        settings = {}
    changed: list[str] = []

    if "base_url" in payload:
        settings["base_url"] = str(payload.get("base_url") or "").strip().rstrip("/")
        changed.append("base_url")
    if "public_base_url" in payload:
        settings["public_base_url"] = str(payload.get("public_base_url") or "").strip().rstrip("/")
        changed.append("public_base_url")
    if "recv_window" in payload:
        settings["recv_window"] = int(payload.get("recv_window") or 5000)
        changed.append("recv_window")
    if "entry_mode" in payload:
        mode = str(payload.get("entry_mode") or "market").strip().lower()
        if mode not in {"market", "limit_first"}:
            raise ValueError("entry_mode must be market or limit_first")
        settings["entry_mode"] = mode
        changed.append("entry_mode")

    risk_payload = payload.get("risk") if isinstance(payload.get("risk"), dict) else {}
    if risk_payload:
        risk = settings.get("risk") if isinstance(settings.get("risk"), dict) else {}
        margin = float(risk_payload.get("default_margin_usdt", risk.get("default_margin_usdt", 10)))
        min_leverage = int(risk_payload.get("min_leverage", risk.get("min_leverage", 1)))
        leverage = int(risk_payload.get("leverage", risk.get("leverage", 10)))
        max_leverage = int(risk_payload.get("max_leverage", risk.get("max_leverage", 20)))
        min_leverage = max(1, min(min_leverage, 125))
        max_leverage = max(1, min(max_leverage, 125))
        if min_leverage > max_leverage:
            raise ValueError("min_leverage max_leverage'den buyuk olamaz")
        leverage = max(min_leverage, min(leverage, max_leverage))
        notional = float(risk_payload.get("default_notional_usdt") or (margin * leverage))
        max_notional = float(risk_payload.get("max_notional_usdt") or (margin * max_leverage))
        risk.update(
            {
                "default_margin_usdt": margin,
                "min_leverage": min_leverage,
                "leverage": leverage,
                "max_leverage": max_leverage,
                "margin_type": str(risk_payload.get("margin_type", risk.get("margin_type", "ISOLATED"))).upper(),
                "default_notional_usdt": notional,
                "max_notional_usdt": max_notional,
                "max_open_positions": int(risk_payload.get("max_open_positions", risk.get("max_open_positions", 10))),
            }
        )
        settings["risk"] = risk
        changed.append("risk")

    max_loss_cap_payload = payload.get("max_loss_cap") if isinstance(payload.get("max_loss_cap"), dict) else {}
    if max_loss_cap_payload:
        current_cap = settings.get("max_loss_cap") if isinstance(settings.get("max_loss_cap"), dict) else {}
        settings["max_loss_cap"] = parse_max_loss_cap_payload(max_loss_cap_payload, current_cap)
        changed.append("max_loss_cap")

    profit_lock_payload = payload.get("profit_lock") if isinstance(payload.get("profit_lock"), dict) else {}
    if profit_lock_payload:
        mirror = settings.get("profit_lock_mirror") if isinstance(settings.get("profit_lock_mirror"), dict) else {}
        current_usdt = mirror.get("usdt_profit_lock") if isinstance(mirror.get("usdt_profit_lock"), dict) else {}
        mirror["usdt_profit_lock"] = parse_profit_lock_payload(profit_lock_payload, current_usdt)
        mirror["enabled"] = bool(mirror.get("enabled", True))
        mirror["apply_stop_update"] = bool(mirror.get("apply_stop_update", True))
        settings["profit_lock_mirror"] = mirror
        changed.append("profit_lock")

    staged_profit_lock_payload = payload.get("staged_profit_lock") if isinstance(payload.get("staged_profit_lock"), dict) else {}
    if staged_profit_lock_payload:
        mirror = settings.get("profit_lock_mirror") if isinstance(settings.get("profit_lock_mirror"), dict) else {}
        current_staged = mirror.get("staged_r_profit_lock") if isinstance(mirror.get("staged_r_profit_lock"), dict) else {}
        mirror["staged_r_profit_lock"] = parse_staged_profit_lock_payload(staged_profit_lock_payload, current_staged)
        mirror["enabled"] = bool(mirror.get("enabled", True))
        mirror["apply_stop_update"] = bool(mirror.get("apply_stop_update", True))
        settings["profit_lock_mirror"] = mirror
        changed.append("staged_profit_lock")

    loss_stop_payload = payload.get("loss_stop_lock") if isinstance(payload.get("loss_stop_lock"), dict) else {}
    if loss_stop_payload:
        mirror = settings.get("profit_lock_mirror") if isinstance(settings.get("profit_lock_mirror"), dict) else {}
        current_loss = mirror.get("loss_stop_lock") if isinstance(mirror.get("loss_stop_lock"), dict) else {}
        parsed_loss_stop = parse_loss_stop_lock_payload(loss_stop_payload, current_loss)
        mirror["loss_stop_lock"] = parsed_loss_stop
        mirror["enabled"] = bool(mirror.get("enabled", True))
        mirror["apply_stop_update"] = bool(mirror.get("apply_stop_update", True))
        settings["profit_lock_mirror"] = mirror
        current_cap = settings.get("max_loss_cap") if isinstance(settings.get("max_loss_cap"), dict) else {}
        settings["max_loss_cap"] = max_loss_cap_from_loss_stop_lock(parsed_loss_stop, current_cap)
        changed.append("loss_stop_lock")
        changed.append("max_loss_cap")

    controls_payload = payload.get("engine_controls") if isinstance(payload.get("engine_controls"), dict) else {}
    if controls_payload:
        disabled = [
            str(name)
            for name in controls_payload.get("disabled_engines", [])
            if str(name) in ENGINE_LABELS
        ]
        settings["engine_controls"] = {
            "disabled_engines": sorted(set(disabled)),
            "updated_at": utc_now(),
        }
        changed.append("engine_controls")

    mirror_payload = payload.get("shadow_v4_mirror") if isinstance(payload.get("shadow_v4_mirror"), dict) else {}
    if mirror_payload:
        mirror = settings.get("shadow_v4_mirror") if isinstance(settings.get("shadow_v4_mirror"), dict) else {}
        if "enabled" in mirror_payload:
            mirror["enabled"] = bool(mirror_payload.get("enabled"))
        mirror.setdefault("events_path", str(ROOT / "runtime" / "shadow_v4_mirror_events.jsonl"))
        mirror.setdefault("queue_path", str(ROOT / "runtime" / "shadow_v4_mirror_queue.json"))
        mirror.setdefault("tail_lines", 2000)
        mirror.setdefault("grace_seconds", 15)
        mirror["updated_at"] = utc_now()
        settings["shadow_v4_mirror"] = mirror
        changed.append("shadow_v4_mirror")

    llm_payload = payload.get("llm_v4_mirror") if isinstance(payload.get("llm_v4_mirror"), dict) else {}
    if llm_payload:
        mirror = settings.get("llm_v4_mirror") if isinstance(settings.get("llm_v4_mirror"), dict) else {}
        if "enabled" in llm_payload:
            mirror["enabled"] = bool(llm_payload.get("enabled"))
        mirror.setdefault("latest_signals_path", str(ROOT.parent / "research_lab" / "rooms" / "llm_signal_trader_lab" / "runtime" / "llm_signals_latest.json"))
        mirror.setdefault("paper_positions_path", str(ROOT.parent / "research_lab" / "rooms" / "llm_signal_trader_lab" / "runtime" / "paper_positions.json"))
        mirror.setdefault("queue_path", str(ROOT / "runtime" / "llm_v4_mirror_queue.json"))
        mirror.setdefault("grace_seconds", 15)
        mirror["updated_at"] = utc_now()
        settings["llm_v4_mirror"] = mirror
        changed.append("llm_v4_mirror")

    atomic_write_json(settings_path, settings)

    credential_payload = payload.get("credentials") if isinstance(payload.get("credentials"), dict) else {}
    if credential_payload:
        env_path = Path(settings.get("env_file") or ROOT / "secrets" / "binance_futures_trade.env")
        env = read_env_file(env_path)
        api_key = str(credential_payload.get("api_key") or "").strip()
        api_secret = str(credential_payload.get("api_secret") or "").strip()
        base_url = str(settings.get("base_url") or "").strip()
        if api_key:
            env["BINANCE_FUTURES_API_KEY"] = api_key
        if api_secret:
            env["BINANCE_FUTURES_API_SECRET"] = api_secret
        if base_url:
            env["BINANCE_FUTURES_BASE_URL"] = base_url
        env["BINANCE_FUTURES_RECV_WINDOW"] = str(settings.get("recv_window", 5000))
        env.setdefault("BINANCE_FUTURES_ENV_ROLE", str(settings.get("environment") or "binance_futures_demo"))
        atomic_write_env(env_path, env)
        changed.append("credentials")

    return {"ok": True, "changed": sorted(set(changed)), "config": build_admin_config()}


def update_admin_password(current_password: str, new_password: str) -> dict[str, Any]:
    auth = load_admin_auth()
    stored_hash = str(auth.get("password_hash") or "")
    if not stored_hash:
        return {"ok": False, "error": "admin_auth_not_initialized"}
    if not check_password_hash(stored_hash, current_password or ""):
        return {"ok": False, "error": "current_password_invalid"}
    if len(new_password or "") < 12:
        return {"ok": False, "error": "new_password_too_short_min_12"}
    auth["password_hash"] = generate_password_hash(new_password, method="scrypt")
    auth["password_updated_at"] = utc_now()
    atomic_write_json(AUTH_PATH, auth)
    os.chmod(AUTH_PATH, 0o600)
    session.clear()
    return {"ok": True, "changed": ["admin_password"]}


def decimal_text(value: Any) -> str:
    value_dec = dec(value)
    text = format(value_dec.normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def cancel_v4_reduce_orders(client: Any, symbol: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    open_orders = client.open_orders(symbol)
    if isinstance(open_orders.get("data"), list):
        for order in open_orders["data"]:
            client_id = str(order.get("clientOrderId") or "")
            reduce_only = str(order.get("reduceOnly") or "").lower() == "true" or bool(order.get("closePosition"))
            if not client_id.startswith("v4") or not reduce_only:
                continue
            cancel = client.signed_delete("/fapi/v1/order", {"symbol": symbol, "origClientOrderId": client_id})
            rows.append({
                "kind": "order",
                "symbol": symbol,
                "clientOrderId": client_id,
                "orderId": order.get("orderId"),
                "type": order.get("type") or order.get("origType"),
                "cancel": cancel,
            })
    open_algo = client.open_algo_orders(symbol)
    if isinstance(open_algo.get("data"), list):
        for order in open_algo["data"]:
            client_id = str(order.get("clientAlgoId") or "")
            reduce_only = str(order.get("reduceOnly") or "").lower() == "true" or bool(order.get("closePosition"))
            if not client_id.startswith("v4") or not reduce_only:
                continue
            cancel = client.cancel_algo_order(symbol=symbol, client_algo_id=client_id)
            rows.append({
                "kind": "algo_order",
                "symbol": symbol,
                "clientAlgoId": client_id,
                "algoId": order.get("algoId"),
                "orderType": order.get("orderType"),
                "cancel": cancel,
            })
    return rows


def manual_close_position(symbol: str, reason: str = "ui_manual_close") -> dict[str, Any]:
    symbol = str(symbol or "").strip().upper()
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "v4_ui_manual_close_position",
        "symbol": symbol,
        "reason": reason or "ui_manual_close",
        "admin_user": session.get("v4_admin_user"),
    }
    if not symbol:
        result.update({"ok": False, "error": "missing_symbol"})
        return result

    client = load_binance_client(settings)
    if not client.has_credentials():
        result.update({"ok": False, "error": "missing_binance_api_credentials"})
        return result

    pos_res = client.position_risk(symbol)
    result["position_read"] = {"ok": pos_res.get("ok"), "http_status": pos_res.get("http_status"), "error": pos_res.get("error")}
    if not pos_res.get("ok"):
        result.update({"ok": False, "error": "position_read_failed"})
        append_jsonl(runtime / "manual_close_events.jsonl", result)
        atomic_write_json(runtime / "manual_close_result.json", result)
        return result

    rows = pos_res.get("data") if isinstance(pos_res.get("data"), list) else []
    position = next((row for row in rows if str(row.get("symbol") or "").upper() == symbol and dec(row.get("positionAmt")) != 0), None)
    if not position:
        result.update({"ok": False, "error": "position_not_open_on_exchange", "exchange_position_count": len(rows)})
        append_jsonl(runtime / "manual_close_events.jsonl", result)
        atomic_write_json(runtime / "manual_close_result.json", result)
        return result

    amount = dec(position.get("positionAmt"))
    close_side = "SELL" if amount > 0 else "BUY"
    quantity = decimal_text(abs(amount))
    request_payload = {
        "symbol": symbol,
        "side": close_side,
        "type": "MARKET",
        "quantity": quantity,
        "reduceOnly": "true",
        "positionSide": "BOTH",
        "newClientOrderId": f"v4uiclose_{symbol}_{datetime.now(timezone.utc).strftime('%H%M%S')}"[:36],
    }
    close_res = client.submit_order(request_payload)
    result.update({
        "ok": bool(close_res.get("ok")),
        "status": "manual_close_submitted" if close_res.get("ok") else "manual_close_failed",
        "position": {
            "symbol": symbol,
            "positionAmt": position.get("positionAmt"),
            "entryPrice": position.get("entryPrice"),
            "markPrice": position.get("markPrice"),
            "unRealizedProfit": position.get("unRealizedProfit"),
        },
        "request": request_payload,
        "close_response": close_res,
    })
    if close_res.get("ok"):
        result["cancelled_v4_reduce_orders"] = cancel_v4_reduce_orders(client, symbol)
    append_jsonl(runtime / "manual_close_events.jsonl", result)
    atomic_write_json(runtime / "manual_close_result.json", result)
    return result


def read_jsonl(path: Path, limit: int = 500) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            lines = handle.readlines()
        target_lines = lines[-limit:]
        rows: list[dict[str, Any]] = []
        for line in target_lines:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
                if isinstance(item, dict):
                    rows.append(item)
            except Exception:
                continue
        return rows
    except Exception:
        return []


def read_jsonl_tail(path: Path, limit: int = 500) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        size = path.stat().st_size
        if size == 0:
            return []
        if size < 100 * 1024:
            return read_jsonl(path, limit)
        
        lines: list[str] = []
        block_size = 1024 * 64
        with path.open("rb") as f:
            f.seek(0, 2)
            pos = f.tell()
            data = bytearray()
            newlines_found = 0
            while pos > 0 and newlines_found <= limit + 1:
                to_read = min(block_size, pos)
                pos -= to_read
                f.seek(pos, 0)
                chunk = f.read(to_read)
                data = chunk + data
                newlines_found += chunk.count(b'\n')
            
            text = data.decode("utf-8", errors="ignore")
            lines = text.splitlines()
            if len(lines) > 1 and not text.startswith('\n'):
                lines = lines[1:]
                
        target_lines = lines[-limit:]
        rows: list[dict[str, Any]] = []
        for line in target_lines:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
                if isinstance(item, dict):
                    rows.append(item)
            except Exception:
                continue
        return rows
    except Exception:
        return read_jsonl(path, limit)


def read_jsonl_head(path: Path, limit: int = 500) -> list[dict[str, Any]]:
    if not path.exists() or limit <= 0:
        return []
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except Exception:
                    continue
                if isinstance(item, dict):
                    rows.append(item)
                    if len(rows) >= limit:
                        break
    except Exception:
        return []
    return rows


def read_jsonl_all(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except Exception:
                    continue
                if isinstance(item, dict):
                    rows.append(item)
    except Exception:
        return []
    return rows


def dec(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None or value == "":
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def as_float(value: Any) -> float | None:
    try:
        return float(dec(value))
    except Exception:
        return None


def file_age_seconds(path: Path) -> float | None:
    try:
        return round(time.time() - path.stat().st_mtime, 3)
    except Exception:
        return None


def file_newer_than(left: Path, right: Path, min_delta_seconds: float = 1.0) -> bool:
    try:
        return left.exists() and right.exists() and (left.stat().st_mtime - right.stat().st_mtime) > min_delta_seconds
    except Exception:
        return False


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def closed_event_ts(row: dict[str, Any]) -> datetime | None:
    return parse_ts(row.get("binance_closed_at") or row.get("closed_at"))


# Successor risk stabilization Faz 1+2 went live at this instant (new
# per_trade_risk_ceiling_usdt sizing + strategy_health circuit breaker +
# auto_quarantine_unresolved_resets, successor_demo_consumer_v2 PID 1642947
# started_at_ms=1792582009761). Display-only marker: never filters, hides,
# or otherwise changes which rows are shown - purely labels existing data.
POST_RISK_STABILIZATION_CUTOFF = datetime(2026, 10, 21, 11, 26, 49, 761000, tzinfo=timezone.utc)


def tag_post_risk_stabilization(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for row in rows:
        event_ts = closed_event_ts(row)
        row["post_risk_stabilization"] = bool(event_ts and event_ts >= POST_RISK_STABILIZATION_CUTOFF)
    return rows


def seconds_between(start: Any, end: Any) -> float | None:
    start_dt = parse_ts(start)
    end_dt = parse_ts(end)
    if not start_dt or not end_dt:
        return None
    return round((end_dt - start_dt).total_seconds(), 3)


def pct_slippage(plan_entry: Any, actual_entry: Any, side: str) -> float | None:
    plan = dec(plan_entry)
    actual = dec(actual_entry)
    if plan <= 0 or actual <= 0:
        return None
    if str(side).lower() == "short":
        return float(((plan - actual) / plan) * Decimal("100"))
    return float(((actual - plan) / plan) * Decimal("100"))


def fetch_public_price_map(symbols: list[str], settings: dict[str, Any]) -> dict[str, str]:
    if not symbols:
        return {}
    base_url = str(settings.get("base_url") or settings.get("public_base_url") or "https://fapi.binance.com").rstrip("/")
    out: dict[str, str] = {}
    try:
        url = f"{base_url}/fapi/v1/ticker/price"
        with urllib.request.urlopen(url, timeout=2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, list):
            target_symbols = {str(s).upper() for s in symbols if s}
            for item in data:
                sym = str(item.get("symbol") or "").upper()
                if sym in target_symbols:
                    out[sym] = str(item.get("price"))
    except Exception:
        pass
    return out


def estimated_open_pnl_usdt(side: str, qty: Any, entry: Any, mark: Any) -> float | None:
    q = dec(qty)
    e = dec(entry)
    m = dec(mark)
    if q <= 0 or e <= 0 or m <= 0:
        return None
    pnl = (m - e) * q if str(side).lower() == "long" else (e - m) * q
    return float(pnl)


def current_r(plan: dict[str, Any], position: dict[str, Any]) -> float | None:
    side = str(plan.get("side") or position.get("side") or "").lower()
    entry = dec(position.get("entryPrice") or plan.get("entry"))
    mark = dec(position.get("markPrice"))
    stop = dec(plan.get("initial_stop") or plan.get("stop"))
    if entry <= 0 or mark <= 0 or stop <= 0:
        return None
    risk = entry - stop if side == "long" else stop - entry
    if risk <= 0:
        return None
    move = mark - entry if side == "long" else entry - mark
    return float(move / risk)


def source_label_from_plan(plan: dict[str, Any], row: dict[str, Any] | None = None) -> tuple[str, str]:
    row = row if isinstance(row, dict) else {}
    source = str(plan.get("v4_mirror_source") or row.get("v4_mirror_source") or "").lower()
    producer = str(plan.get("producer") or row.get("producer") or "").lower()
    strategy = str(plan.get("strategy_source") or row.get("strategy_source") or "").lower()
    source_layer = str(plan.get("source_layer") or row.get("source_layer") or "").lower()
    identity = str(
        plan.get("execution_identity")
        or row.get("execution_identity")
        or row.get("v4_execution_identity")
        or row.get("execution_identity_version")
        or ""
    ).lower()
    reason_blob = json.dumps(
        {
            "reason": plan.get("reason") or row.get("reason"),
            "policy_reasons": plan.get("policy_reasons") or row.get("policy_reasons"),
            "source_signal": plan.get("source_signal") or row.get("source_signal"),
            "llm_telemetry": plan.get("llm_telemetry") or row.get("llm_telemetry"),
        },
        ensure_ascii=False,
        default=str,
    ).lower()
    if (
        source_layer == "cpc_portfolio_v2"
        or producer == "cpc_portfolio_runtime_once"
        or identity.startswith("cpc_v2:")
        or strategy == "coordinated_participation_continuation_v1"
    ):
        return "CPC", source_layer or producer or strategy or identity
    if (
        "llm" in source
        or "llm" in producer
        or "llm" in strategy
        or "llm" in source_layer
        or identity.startswith("llm_v4:")
        or "llm_v4" in identity
        or "llm_signal_trader" in reason_blob
        or "lab_exploration" in reason_blob
    ):
        return "LLM", source or producer or strategy or source_layer or identity or "llm_inferred"
    if "shadow" in source or "shadow" in producer or "shadow" in source_layer or "shadow" in identity:
        return "Shadow", source or producer or source_layer or identity
    return "Signal", source or producer or strategy or source_layer or "-"


def normalize_position(
    row: dict[str, Any],
    profit_lock_row: dict[str, Any] | None = None,
    intent_row: dict[str, Any] | None = None,
    fill_row: dict[str, Any] | None = None,
    public_mark_price: Any = None,
) -> dict[str, Any]:
    plan = row.get("plan_snapshot") if isinstance(row.get("plan_snapshot"), dict) else {}
    pos = row.get("position") if isinstance(row.get("position"), dict) else {}
    intent = intent_row if isinstance(intent_row, dict) else {}
    fill = fill_row if isinstance(fill_row, dict) else {}
    protection = row.get("protection") if isinstance(row.get("protection"), dict) else {}
    side = str(row.get("side") or pos.get("side") or plan.get("side") or intent.get("side") or "")
    actual_entry = pos.get("entryPrice")
    entry_source = "positionRisk"
    if dec(actual_entry) <= 0 and dec(fill.get("price")) > 0:
        actual_entry = fill.get("price")
        entry_source = "recent_fills"
    qty = pos.get("positionAmt")
    qty_source = "positionRisk"
    if dec(qty) == 0 and fill.get("qty") is not None:
        qty = fill.get("qty")
        qty_source = "recent_fills"
    leverage = (pos.get("leverage") or intent.get("effective_leverage")
                or intent.get("leverage") or plan.get("leverage"))
    leverage_source = ("positionRisk" if pos.get("leverage") else
                       "order_intent_target" if intent.get("effective_leverage") or intent.get("leverage") else
                       "plan_snapshot" if plan.get("leverage") is not None else None)
    margin_type = pos.get("marginType") or intent.get("margin_type") or plan.get("margin_type")
    margin_source = ("positionRisk" if pos.get("marginType") else
                     "order_intent_target" if intent.get("margin_type") else
                     "plan_snapshot" if plan.get("margin_type") else None)
    notional = pos.get("notional") or intent.get("effective_notional_usdt") or intent.get("notional_usdt")
    if not notional and dec(qty) > 0 and dec(actual_entry) > 0:
        notional = str(dec(qty) * dec(actual_entry))
    mark_price = pos.get("markPrice")
    mark_source = "positionRisk"
    if dec(mark_price) <= 0 and dec(public_mark_price) > 0:
        mark_price = public_mark_price
        mark_source = "public_ticker_estimate"
    pnl_usdt = pos.get("unRealizedProfit")
    pnl_source = "positionRisk" if pnl_usdt not in (None, "None", "") else None
    if pnl_source is None:
        estimate = estimated_open_pnl_usdt(side, qty, actual_entry, mark_price)
        if estimate is not None:
            pnl_usdt = estimate
            pnl_source = "public_ticker_estimate"
    pos_for_calc = dict(pos)
    pos_for_calc["entryPrice"] = actual_entry
    pos_for_calc["markPrice"] = mark_price
    pl = profit_lock_row.get("profit_lock") if isinstance(profit_lock_row, dict) and isinstance(profit_lock_row.get("profit_lock"), dict) else {}
    usdt_pl = pl.get("usdt_profit_lock") if isinstance(pl.get("usdt_profit_lock"), dict) else {}
    loss_lock = pl.get("loss_stop_lock") if isinstance(pl.get("loss_stop_lock"), dict) else {}
    recommendation = pl.get("recommended_stop_update") if isinstance(pl.get("recommended_stop_update"), dict) else None
    source_label, source_detail = source_label_from_plan(plan, row)
    return {
        "symbol": row.get("symbol"),
        "source_label": source_label,
        "source_detail": source_detail,
        "state": row.get("state"),
        "state_reasons": row.get("state_reasons") or [],
        "stale_exchange_read": bool(row.get("stale_exchange_read")),
        "read_health": row.get("read_health") if isinstance(row.get("read_health"), dict) else {},
        "side": side,
        "engine": row.get("engine") or plan.get("engine"),
        "timeframe": row.get("timeframe") or plan.get("timeframe"),
        "qty": qty,
        "notional": notional,
        "leverage": leverage,
        "margin_type": margin_type,
        "entry_plan": plan.get("entry"),
        "entry_actual": actual_entry,
        "stop_plan": plan.get("stop"),
        "stop_actual": protection.get("current_stop"),
        "tp1_plan": plan.get("tp1"),
        "tp2_plan": plan.get("tp2"),
        "target_count": plan.get("target_count"),
        "target_r": plan.get("target_r"),
        "target_model": plan.get("target_model"),
        "target_quantity": plan.get("target_quantity"),
        "tp_order_count": protection.get("tp_count", 0),
        "stop_order_count": protection.get("stop_count", 0),
        "mark": mark_price,
        "pnl_usdt": pnl_usdt,
        "r": current_r(plan, pos_for_calc),
        "slippage_pct": pct_slippage(plan.get("entry"), actual_entry, side),
        "data_sources": {
            "entry": entry_source,
            "qty": qty_source,
            "leverage": leverage_source,
            "margin_type": margin_source,
            "notional": "positionRisk" if pos.get("notional") else ("order_intent_target" if notional else None),
            "mark": mark_source,
            "pnl": pnl_source,
        },
        "profit_lock": {
            "break_even_after_tp1": plan.get("break_even_after_tp1"),
            "trailing_enabled": plan.get("trailing_enabled"),
            "trailing_mode": plan.get("trailing_mode"),
            "recommended": recommendation,
            "usdt": usdt_pl,
            "loss": loss_lock,
            "profile": usdt_pl.get("profile") or loss_lock.get("profile"),
            "current_stop": profit_lock_row.get("current_stop") if isinstance(profit_lock_row, dict) else None,
            "open_profit_net_usdt": usdt_pl.get("open_profit_net_usdt"),
            "open_profit_usdt": usdt_pl.get("open_profit_usdt"),
            "lock_profit_net_usdt": usdt_pl.get("lock_profit_net_usdt"),
            "next_trigger_usdt": usdt_pl.get("first_trigger_profit_usdt"),
            "loss_trigger_usdt": loss_lock.get("trigger_loss_usdt"),
            "loss_lock_usdt": loss_lock.get("lock_loss_usdt"),
            "loss_open_pnl_usdt": loss_lock.get("open_pnl_usdt"),
        },
        "updated_at": row.get("updated_at"),
    }


def normalize_order(row: dict[str, Any]) -> dict[str, Any]:
    client_id = str(row.get("clientOrderId") or row.get("clientAlgoId") or "")
    is_v4 = client_id.startswith("v4")
    is_cpc = client_id.startswith(("cpc_", "cpcsl_", "cpctp_", "cpcec_"))
    return {
        "symbol": row.get("symbol"),
        "client_order_id": client_id or None,
        "order_id": row.get("orderId") or row.get("algoId"),
        "side": row.get("side"),
        "type": row.get("type") or row.get("origType") or row.get("orderType"),
        "status": row.get("status") or row.get("algoStatus"),
        "price": row.get("price"),
        "stop_price": row.get("stopPrice") or row.get("triggerPrice"),
        "orig_qty": row.get("origQty") or row.get("quantity"),
        "executed_qty": row.get("executedQty") or row.get("actualQty"),
        "reduce_only": row.get("reduceOnly"),
        "close_position": row.get("closePosition"),
        "working_type": row.get("workingType"),
        "update_time": row.get("updateTime"),
        "is_v4": is_v4,
        "is_cpc": is_cpc,
        "owner": "V4" if is_v4 else "CPC" if is_cpc else "external",
    }


def normalize_closed_trade(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    plan = out.get("source_plan") if isinstance(out.get("source_plan"), dict) else {}
    if not plan and isinstance(out.get("plan_snapshot"), dict):
        plan = out.get("plan_snapshot")
    successor = (out.get('engine') == 'cpc_successor_entry_v2'
                 or out.get('reporting_cohort_id') == 'cpc_successor_v1'
                 or plan.get('engine') == 'cpc_successor_entry_v2')
    if successor:
        # This publisher's net is realized PnL minus commission, not an
        # authenticated income-ledger settlement. Algebra cannot verify funding.
        out['funding_data_status'] = 'NOT_RECONCILED'
        out['net_pnl_basis'] = 'EXCLUDING_FUNDING'
        project_root = str(Path(__file__).resolve().parents[2])
        if project_root not in sys.path:
            sys.path.insert(0, project_root)
        from execution_layer_v4.src.successor_funding_projection import display_evidence
        funding = display_evidence(out, int(datetime.now(timezone.utc).timestamp()*1000))
        if funding:
            out['funding_reconciliation'] = funding
            out['funding_fee_usdt'] = funding['funding_fee_usdt']
            out['funding_data_status'] = funding['status']
        else:
            out.pop('funding_reconciliation', None)
    if (
        not successor and out.get("funding_fee_usdt") in (None, "")
        and out.get("net_pnl_usdt") not in (None, "")
        and out.get("realized_pnl_usdt") not in (None, "")
        and out.get("commission_usdt") not in (None, "")
    ):
        out["funding_fee_usdt"] = str(
            dec(out.get("net_pnl_usdt"))
            - dec(out.get("realized_pnl_usdt"))
            + dec(out.get("commission_usdt"))
        )
    # Reporting lineage must be explicit, not inferred from close time, symbol
    # or the generic Signal/CPC label shared by retired versions.
    row_cohort, plan_cohort = out.get("reporting_cohort_id"), plan.get("reporting_cohort_id")
    out["reporting_cohort_id"] = (
        None if row_cohort and plan_cohort and row_cohort != plan_cohort
        else row_cohort or plan_cohort
    )
    source_label, source_detail = source_label_from_plan(plan, out)
    if source_label in {"LLM", "Shadow"} or not out.get("source_label") or out.get("source_label") == "Signal":
        out["source_label"] = source_label
        out["source_detail"] = source_detail
    else:
        out["source_label"] = out.get("source_label")
        out["source_detail"] = out.get("source_detail") or source_detail
    outcome_order = out.get("outcome_order") if isinstance(out.get("outcome_order"), dict) else {}
    binance_closed_at = out.get("closed_at") or outcome_order.get("triggerTime")
    synced_at = out.get("updated_at")
    # Migration-time DB stamps are NOT historical first-availability evidence.
    # Only new publisher-versioned rows may use the stable DB commit-ready time.
    db_at = out.get('db_materialized_at')
    db_time, publish_time = parse_ts(db_at), parse_ts(synced_at)
    if (out.get('publication_timing_version') == 2 and db_time and publish_time
            and db_time >= publish_time):
        synced_at = db_at
        out['sync_timing_source'] = 'duckdb_commit_ready'
    else:
        out['sync_timing_source'] = 'legacy_projection'
    out["binance_closed_at"] = binance_closed_at
    out["v4_synced_at"] = synced_at
    out["sync_delay_seconds"] = seconds_between(binance_closed_at, synced_at)
    return out


def compact_closed_trade(row: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "id",
        "plan_hash",
        "symbol",
        "source_label",
        "source_detail",
        "reporting_cohort_id",
        "opened_at",
        "evaluation_id",
        "evaluation_eligible",
        "evaluation_reason",
        "operator_intervention",
        "funding_reconciliation",
        "pnl_class",
        "engine",
        "timeframe",
        "side",
        "status",
        "outcome",
        "outcome_display",
        "entry_price",
        "exit_price",
        "last_price",
        "qty",
        "realized_pnl_usdt",
        "net_pnl_usdt",
        "commission_usdt",
        "funding_fee_usdt",
        "funding_data_status",
        "net_pnl_basis",
        "realized_r",
        "trigger_profit_usdt",
        "trigger_profit_r",
        "trigger_pnl_usdt",
        "trigger_r",
        "locked_profit_usdt",
        "locked_profit_r",
        "locked_pnl_usdt",
        "locked_r",
        "latency_seconds",
        "binance_closed_at",
        "v4_synced_at",
        "sync_delay_seconds",
        "sync_timing_source",
        "db_materialized_at",
        "publication_timing_version",
        "closed_at",
        "updated_at",
    ]
    return {key: row.get(key) for key in keys if key in row}


def suppress_canonically_closed_stale_positions(
    positions: list[dict[str, Any]],
    closed_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Remove only stale UI rows whose exact plan already closed canonically.

    Lifecycle deliberately preserves the previous open state across a bounded
    number of successful-but-empty exchange reads. Closed-trade sync can finish
    during that safety window, so the dashboard used to show the same plan as
    both open and closed. The lifecycle guard remains authoritative; this only
    reconciles the bounded read projection when the exact plan hash is present
    in the canonical closed ledger.
    """
    closed_plan_hashes = {
        str(row.get("plan_hash") or "")
        for row in closed_rows
        if isinstance(row, dict) and row.get("plan_hash")
    }
    visible: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []
    for row in positions:
        plan = row.get("plan_snapshot") if isinstance(row.get("plan_snapshot"), dict) else {}
        plan_hash = str(plan.get("plan_hash") or "")
        if bool(row.get("stale_exchange_read")) and plan_hash and plan_hash in closed_plan_hashes:
            suppressed.append({
                "symbol": row.get("symbol"),
                "plan_hash": plan_hash,
                "reason": "canonical_close_matches_stale_open_projection",
            })
            continue
        visible.append(row)
    return visible, suppressed


def closed_sort_key(row: dict[str, Any]) -> float:
    dt = parse_ts(row.get("binance_closed_at") or row.get("closed_at") or row.get("updated_at"))
    return dt.timestamp() if dt else 0


def load_trusted_closed_cutoff() -> tuple[dict[str, Any], datetime | None, bool]:
    payload = read_json(TRUSTED_CLOSED_CUTOFF, {})
    if not isinstance(payload, dict):
        payload = {}
    cutoff = parse_ts(payload.get("cutoff_utc"))
    enabled = bool(payload.get("enabled", True) and cutoff)
    return payload, cutoff, enabled


def apply_trusted_closed_cutoff(
    rows: list[dict[str, Any]],
    cutoff: datetime | None,
    enabled: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not enabled or cutoff is None:
        return rows, {
            "enabled": False,
            "raw_count": len(rows),
            "trusted_count": len(rows),
            "hidden_pre_cutoff_count": 0,
            "hidden_unknown_time_count": 0,
        }
    trusted: list[dict[str, Any]] = []
    hidden_pre_cutoff = 0
    hidden_unknown_time = 0
    for row in rows:
        event_ts = closed_event_ts(row)
        if event_ts is None:
            hidden_unknown_time += 1
            continue
        if event_ts >= cutoff:
            trusted.append(row)
        else:
            hidden_pre_cutoff += 1
    return trusted, {
        "enabled": True,
        "cutoff_utc": cutoff.isoformat(),
        "raw_count": len(rows),
        "trusted_count": len(trusted),
        "hidden_pre_cutoff_count": hidden_pre_cutoff,
        "hidden_unknown_time_count": hidden_unknown_time,
    }


def apply_closed_milestone(rows: list[dict[str, Any]], symbol: str = "VVVUSDT") -> tuple[list[dict[str, Any]], dict[str, Any]]:
    matches = [row for row in rows if str(row.get("symbol") or "").upper() == symbol]
    if not matches:
        return rows, {"enabled": False, "symbol": symbol, "reason": "milestone_symbol_not_found"}
    milestone = min(matches, key=closed_sort_key)
    cutoff = closed_sort_key(milestone)
    filtered = [row for row in rows if closed_sort_key(row) >= cutoff]
    return filtered, {
        "enabled": True,
        "symbol": symbol,
        "id": milestone.get("id"),
        "closed_at": milestone.get("binance_closed_at") or milestone.get("closed_at"),
        "synced_at": milestone.get("v4_synced_at") or milestone.get("updated_at"),
        "hidden_before_count": max(0, len(rows) - len(filtered)),
    }


def db_closed_read_model_rows() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    report = read_json(V4_CLOSED_TRADES_DB_READ_MODEL, {})
    parity = report.get("parity") if isinstance(report.get("parity"), dict) else {}
    diff = parity.get("diff") if isinstance(parity.get("diff"), dict) else {}
    summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
    rows = report.get("closed_trades") if isinstance(report.get("closed_trades"), list) else []
    expected_count = int(summary.get("closed_count") or 0)
    usable = (
        bool(report.get("ok"))
        and str(report.get("status") or "").lower() == "ok"
        and bool(parity.get("ok"))
        and bool(diff.get("count_match"))
        and bool(diff.get("outcome_match"))
        and bool(diff.get("latest_20_match"))
        and bool(diff.get("net_pnl_match"))
        and bool(rows)
        and len(rows) >= expected_count
    )
    return rows if usable else [], {
        "source": "db" if usable else "file",
        "db_usable": usable,
        "db_status": report.get("status"),
        "db_updated_at": report.get("updated_at"),
        "db_rows_available": len(rows),
        "db_expected_count": expected_count,
        "parity": parity,
        "fallback_reason": None if usable else "db_read_model_missing_or_parity_not_ok",
    }


def latest_files() -> dict[str, Path]:
    return {
        "settings": ROOT / "config" / "settings.json",
        "telemetry": ROOT / "reports" / "latest_telemetry_audit.json",
        "decision": ROOT / "reports" / "latest_decision_report.json",
        "lifecycle": ROOT / "reports" / "latest_lifecycle_reconcile.json",
        "exchange_ui_snapshot": ROOT / "runtime" / "exchange_ui_snapshot.json",
        "exchange_ui_snapshot_status": ROOT / "runtime" / "exchange_ui_snapshot_status.json",
        "profit_lock": ROOT / "reports" / "latest_profit_lock_mirror.json",
        "positions_state": ROOT / "runtime" / "positions_state.json",
        "submit": ROOT / "runtime" / "entry_submit_result.json",
        "protect": ROOT / "runtime" / "protect_position_result.json",
        "cancel_stale": ROOT / "runtime" / "cancel_stale_entry_orders_result.json",
        "cancel_orphan": ROOT / "runtime" / "cancel_orphan_algo_orders_result.json",
        "intent": ROOT / "runtime" / "latest_order_intent.json",
        "recent_fills": ROOT / "runtime" / "recent_fills.json",
        "symbol_settings_state": ROOT / "runtime" / "symbol_settings_state.json",
        "symbol_settings_result": ROOT / "runtime" / "symbol_settings_reconcile_result.json",
        "position_margin_result": ROOT / "runtime" / "position_margin_reconcile_result.json",
        "chain_latency_report": ROOT / "reports" / "chain_latency_report_latest.json",
        "chain_telemetry": ROOT / "runtime" / "chain_telemetry.jsonl",
        "order_intents": ROOT / "runtime" / "order_intents.jsonl",
        "closed_trades": ROOT / "runtime" / "closed_trades.jsonl",
    }


def compact_decision_adjustment(name: str, payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"name": name, "enabled": False, "reason": "missing"}
    return {
        "name": name,
        "enabled": payload.get("enabled"),
        "reason": payload.get("reason"),
        "multiplier": str(payload.get("multiplier")) if payload.get("multiplier") is not None else None,
        "matched_section": payload.get("matched_section"),
        "action": payload.get("action"),
        "scope": (payload.get("matched") or {}).get("scope") if isinstance(payload.get("matched"), dict) else payload.get("scope"),
        "key": (payload.get("matched") or {}).get("key") if isinstance(payload.get("matched"), dict) else payload.get("key"),
        "market_bias": payload.get("market_bias"),
        "primary_market_anchor": payload.get("primary_market_anchor"),
        "btc_context": payload.get("btc_context"),
        "eth_context": payload.get("eth_context"),
        "anchor_context": payload.get("anchor_context"),
    }


def decision_lab_payload() -> dict[str, Any]:
    files = latest_files()
    intent = read_json(files["intent"], {})
    advice = read_json(files["policy_advice"], {})
    effectiveness = read_json(V4_EFFECTIVENESS_REPORT, {})
    shadow_cmp = read_json(SHADOW_V4_COMPARISON, {})
    fp_adj = intent.get("fingerprint_risk_adjustment") or intent.get("risk_adjustment") or {}
    fp = fp_adj.get("fingerprint") if isinstance(fp_adj.get("fingerprint"), dict) else {}
    risk_stack = [
        compact_decision_adjustment("fingerprint", fp_adj),
        compact_decision_adjustment("sentiment", intent.get("sentiment_risk_adjustment")),
        compact_decision_adjustment("unknown_sentiment", intent.get("unknown_sentiment_overlay_adjustment")),
        compact_decision_adjustment("market_shock", intent.get("market_shock_overlay_adjustment")),
        compact_decision_adjustment("shadow_context", intent.get("shadow_context_overlay_adjustment")),
        compact_decision_adjustment("max_loss_cap", intent.get("max_loss_cap_adjustment")),
    ]
    context_scopes = {
        "top_positive_anchor": effectiveness.get("top_positive_anchor") or [],
        "top_negative_anchor": effectiveness.get("top_negative_anchor") or [],
        "risk_reductions": [
            row for row in (advice.get("risk_reductions") or [])
            if str(row.get("scope") or "") in {
                "primary_market_anchor_x_engine",
                "primary_market_anchor_x_side",
                "btc_context_x_engine",
                "btc_context_x_side",
                "eth_context_x_engine",
                "eth_context_x_side",
            }
        ],
        "allow_normal": [
            row for row in (advice.get("allow_normal") or [])
            if str(row.get("scope") or "") in {
                "primary_market_anchor_x_engine",
                "primary_market_anchor_x_side",
                "btc_context_x_engine",
                "btc_context_x_side",
                "eth_context_x_engine",
                "eth_context_x_side",
            }
        ],
    }
    return {
        "ok": True,
        "updated_at": utc_now(),
        "intent": {
            "created_at": intent.get("created_at"),
            "symbol": intent.get("symbol"),
            "engine": intent.get("engine"),
            "timeframe": intent.get("timeframe"),
            "side": intent.get("side"),
            "plan_hash": intent.get("plan_hash"),
            "entry_type": intent.get("entry_type"),
            "base_margin_usdt": intent.get("base_margin_usdt"),
            "effective_margin_usdt": intent.get("effective_margin_usdt"),
            "base_leverage": intent.get("base_leverage"),
            "effective_leverage": intent.get("effective_leverage"),
            "risk_multiplier": intent.get("risk_multiplier"),
            "raw_risk_multiplier": intent.get("raw_risk_multiplier"),
            "positive_fingerprint_boost": intent.get("positive_fingerprint_boost"),
        },
        "fingerprint": fp,
        "risk_stack": risk_stack,
        "shadow_context_adjustment": intent.get("shadow_context_adjustment") or {},
        "context_scopes": context_scopes,
        "advice_summary": advice.get("summary") or {},
        "effectiveness_summary": effectiveness.get("summary") or {},
        "effectiveness_baseline": effectiveness.get("baseline") or {},
        "shadow_vs_v4": {
            "updated_at": shadow_cmp.get("updated_at"),
            "counts": shadow_cmp.get("counts") or {},
            "engine_counts": shadow_cmp.get("engine_counts") or {},
            "recent_rows": (shadow_cmp.get("recent_rows") or [])[:80],
            "match_policy": shadow_cmp.get("match_policy") or {},
        },
    }


def _research_age_seconds(ms_value: Any) -> float | None:
    try:
        ms = float(ms_value)
    except (TypeError, ValueError):
        return None
    return max(0.0, time.time() - ms / 1000.0)


def _bounded_symbol_rows(symbol_rows: dict[str, Any], limit: int = 12) -> dict[str, Any]:
    return {
        str(symbol): (rows or [])[-limit:]
        for symbol, rows in (symbol_rows or {}).items()
        if isinstance(rows, list)
    }


def research_overview_payload() -> dict[str, Any]:
    """Bounded, read-only measurement-layer overview for the monitoring UI.

    This aggregates the retained bounded research reports (development
    readiness, completed 15m liquidation bins, OI destruction measurements,
    and stabilization/reclaim telemetry) for display only. It carries no
    setup, signal, order, or execution authority, and it never invents a value
    the underlying report did not already produce.
    """
    readiness = read_json(DEVELOPMENT_READINESS_REPORT, {})
    liquidation_bins = read_json(LIQUIDATION_BINS_REPORT, {})
    oi_destruction = read_json(OI_DESTRUCTION_REPORT, {})
    stabilization = read_json(STABILIZATION_REPORT, {})

    return {
        "ok": True,
        "research_only": True,
        "runtime_authority": "NONE",
        "updated_at": utc_now(),
        "readiness": {
            "available": bool(readiness),
            "overall_status": readiness.get("overall_status"),
            "reason_codes": readiness.get("reason_codes") or [],
            "as_of_ms": readiness.get("as_of_ms"),
            "age_seconds": _research_age_seconds(readiness.get("as_of_ms")),
            "symbols": readiness.get("symbols") or {},
        },
        "liquidation_bins_15m": {
            "available": bool(liquidation_bins),
            "as_of_ms": liquidation_bins.get("as_of_ms"),
            "age_seconds": _research_age_seconds(liquidation_bins.get("as_of_ms")),
            "symbols": _bounded_symbol_rows(liquidation_bins.get("symbols") or {}),
        },
        "oi_destruction": {
            "available": bool(oi_destruction),
            "as_of_ms": oi_destruction.get("as_of_ms"),
            "age_seconds": _research_age_seconds(oi_destruction.get("as_of_ms")),
            "symbols": _bounded_symbol_rows(oi_destruction.get("symbols") or {}),
        },
        "stabilization": {
            "available": bool(stabilization),
            "as_of_ms": stabilization.get("as_of_ms"),
            "age_seconds": _research_age_seconds(stabilization.get("as_of_ms")),
            "symbols": _bounded_symbol_rows(stabilization.get("symbols") or {}),
        },
    }


def cpc_overview_payload() -> dict[str, Any]:
    """Return the bounded CPC observer projection; never read heavy snapshots."""
    monitoring = read_json(CPC_MONITORING_SNAPSHOT, {})
    service = read_json(CPC_SNAPSHOT_SERVICE_STATUS, {})
    runtime = read_json(CPC_RUNTIME_STATUS, {})
    portfolio_monitoring = read_json(CPC_PORTFOLIO_MONITORING_SNAPSHOT, {})
    portfolio_runtime = read_json(CPC_PORTFOLIO_RUNTIME_STATUS, {})
    raw_events = read_jsonl_tail(CPC_EXECUTION_JOURNAL, 40)

    least_blocked = monitoring.get("least_blocked")
    reason_counts = monitoring.get("rejection_reason_counts")
    feature_counts = monitoring.get("feature_counts")
    status_counts = monitoring.get("diagnostic_status_counts")
    decision = monitoring.get("decision")
    bounded_events = []
    for event in raw_events[-40:]:
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        bounded_events.append({
            "execution_id": event.get("execution_id"),
            "sequence": event.get("sequence"),
            "state": event.get("state"),
            "event_id": event.get("event_id"),
            "payload": {
                key: payload.get(key)
                for key in (
                    "symbol", "side", "status", "reason", "candidate_id",
                    "intent_id", "client_order_id", "order_id", "filled_qty",
                    "entry_price", "stop_price", "tp1_price", "tp2_price",
                )
                if key in payload
            },
        })

    return {
        "ok": bool(monitoring or portfolio_monitoring),
        "read_only": True,
        "research_only": True,
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "updated_at": utc_now(),
        "monitoring": {
            "available": bool(monitoring),
            "schema_version": monitoring.get("schema_version"),
            "snapshot_id": monitoring.get("snapshot_id"),
            "as_of_ms": monitoring.get("as_of_ms"),
            "age_seconds": _research_age_seconds(monitoring.get("as_of_ms")),
            "decision_time": monitoring.get("decision_time"),
            "universe_count": monitoring.get("universe_count"),
            "feature_counts": dict(feature_counts) if isinstance(feature_counts, dict) else {},
            "diagnostics_count": monitoring.get("diagnostics_count"),
            "decision": dict(decision) if isinstance(decision, dict) else {},
            "diagnostic_status_counts": dict(status_counts) if isinstance(status_counts, dict) else {},
            "rejection_reason_counts": reason_counts[:12] if isinstance(reason_counts, list) else [],
            "least_blocked": least_blocked[:12] if isinstance(least_blocked, list) else [],
        },
        "service": {
            "available": bool(service),
            "health_state": service.get("health_state"),
            "last_error": service.get("last_error"),
            "last_success_age_ms": service.get("last_success_age_ms"),
            "last_tick_duration_ms": service.get("last_tick_duration_ms"),
            "last_rebuild_duration_ms": service.get("last_rebuild_duration_ms"),
            "tick_count": service.get("tick_count"),
            "rebuild_count": service.get("rebuild_count"),
        },
        "runtime": {
            "available": bool(runtime),
            "status": runtime.get("status"),
            "reason": runtime.get("reason"),
            "candidate": runtime.get("candidate") if isinstance(runtime.get("candidate"), dict) else None,
            "artifact": runtime.get("artifact"),
        },
        "portfolio": _bounded_cpc_portfolio_projection(
            portfolio_monitoring, portfolio_runtime),
        "journal": {
            "available": CPC_EXECUTION_JOURNAL.exists(),
            "returned_event_count": len(bounded_events),
            "latest_state": bounded_events[-1].get("state") if bounded_events else None,
            "events": bounded_events,
        },
    }


def _telemetry_metric(observation: dict[str, Any], name: str) -> dict[str, Any]:
    metrics = observation.get("metrics") if isinstance(observation.get("metrics"), dict) else {}
    metric = metrics.get(name) if isinstance(metrics.get(name), dict) else {}
    return {
        "value": metric.get("value"),
        "quality": metric.get("quality"),
        "source_ref": metric.get("source_ref"),
    }


def telemetry_overview_payload() -> dict[str, Any]:
    """Retirement metadata only: never read retired telemetry snapshots/ledgers."""
    return {
        "ok": True,
        "read_only": True,
        "research_only": True,
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "updated_at": utc_now(),
        "funding_no_variation": {
            "health_state": "RETIRED",
            "collection_enabled": False,
            "retired_on": "2026-10-01",
            "reason": "Funding null ayrimi tamamlandi; eski CPC arastirmasi arsivlendi.",
            "latest_path": "research_lab/runtime/cpc_funding_no_variation_telemetry.json",
            "status_path": "research_lab/runtime/cpc_funding_telemetry_status.json",
            "ledger_path": "data_lake/research/cpc_funding_no_variation_forward/ledger.json",
        },
        "entry_quality": {
            "health_state": "RETIRED",
            "collection_enabled": False,
            "retired_on": "2026-10-01",
            "reason": "Eski CPC aday/rota sozlesmesine bagli; successor olcumleri ayri.",
            "latest_path": "research_lab/runtime/cpc_entry_quality_telemetry_latest.json",
            "status_path": "research_lab/runtime/cpc_entry_quality_telemetry_status.json",
            "ledger_path": "data_lake/research/cpc_entry_quality_forward/ledger.json",
        },
    }


_EXPLOSION_SIGNAL_KEYS = (
    "symbol", "observation_id", "decision_time", "trigger_status", "total_score",
    "score_upper_bound", "direction", "eligibility", "eligibility_reasons",
    "public_exchange_state", "demo_compat_state",
    "late_entry_risk", "extension_atr", "run_up_60m_atr", "liquidity_divergence",
    "normal_30d_failed", "current_liquidity_accel_passed", "median_daily_quote_30d",
    "rolling_1h_quote", "missing_components", "components", "spread_bps", "outcomes",
)


def _read_bounded_explosion_json(
    path: Path, max_bytes: int = CPC_EXPLOSION_MAX_BYTES
) -> tuple[dict[str, Any] | None, str | None]:
    try:
        if path.stat().st_size > max_bytes:
            return None, "oversized"
    except OSError:
        return None, "missing"
    value = read_json(path, None)
    return (value, None) if isinstance(value, dict) else (None, "unreadable")


_TARGET_COHORTS = ("ELIGIBLE", "INELIGIBLE")
# Outcomes are conditional on the observed full closed 1m bars (blind prefix/suffix are never observed),
# so no state or rate carries a bare "TARGET_FIRST"/"STOP_FIRST"/"NEITHER_AT_HORIZON" label.
_TARGET_BUCKET_KEYS = (
    "hypotheses", "OBSERVED_TARGET_FIRST_AFTER_PREFIX", "OBSERVED_STOP_FIRST_AFTER_PREFIX", "AMBIGUOUS_SAME_BAR",
    "OBSERVED_NEITHER_THROUGH_LAST_FULL_BAR", "OPEN", "EXPIRED_INCOMPLETE", "DATA_UNAVAILABLE", "path_observed",
    "unavailable", "observed_decided_n", "observed_target_first_rate", "observed_target_first_wilson95",
    "observed_target_first_share_of_path_observed",
)
_TARGET_CONTRACT = {
    "outcome_claim": "CONDITIONAL_ON_OBSERVED_FULL_1M_BARS",
    "not_absolute_first_hit": True,
    "blind_prefix": "entry-containing partial minute (0 < x <= 60 s) is never observed",
    "blind_suffix": "final partial horizon minute is never observed",
}
_TARGET_ROW_KEYS = (
    "hypothesis_id", "symbol", "direction", "cohort", "late_entry_risk", "total_score", "decision_time",
    "hypothesis_state", "entry_price", "entry_time_ms", "entry_side_basis", "stop_price", "target_price",
    "r_distance", "horizon_end_ms", "spread_bps", "bbo_age_ms", "triggers_in_episode", "status",
    "first_observed_hit_level", "first_observed_hit_bar_close_ms", "observed_hit_offset_ms_max",
    "observed_hit_offset_ms_min", "blind_prefix_ms", "blind_suffix_ms",
    "realized_r_gross", "mark_r_gross_at_last_full_bar", "mfe_r", "mae_r", "reason",
)
_TARGET_JOB_SECTIONS = {
    "episodes": ("triggers_seen", "opened", "attached", "duplicates", "deferred_by_cap", "eligible_triggers",
                 "ineligible_triggers"),
    "entry_bbo": ("requested", "error", "quotes", "frozen", "unavailable", "pending"),
    "entry_pending": ("pending_before", "retried", "frozen_after_retry", "new_pending", "exhausted",
                      "still_pending", "deferred_late"),
    "repair": ("opened_events_restored",),
    "tracking": ("open", "not_started", "due", "polled", "backlog", "requests", "deadline_hit", "rate_limited",
                 "terminal_written", "still_pending"),
}


def _target_scalar(value: Any) -> Any:
    """Only flat JSON scalars (or a two-number interval) may pass the allowlist."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:160]
    if isinstance(value, list) and len(value) == 2 and all(isinstance(v, (int, float)) for v in value):
        return list(value)
    return None


def _target_pick(source: Any, keys: tuple[str, ...]) -> dict[str, Any]:
    source = source if isinstance(source, dict) else {}
    return {key: _target_scalar(source[key]) for key in keys if key in source}


def _target_counter(value: Any, limit: int = 8) -> dict[str, int]:
    value = value if isinstance(value, dict) else {}
    return {str(k)[:60]: v for k, v in list(value.items())[:limit] if isinstance(v, int)}


def cpc_explosion_target_payload() -> dict[str, Any]:
    """Bounded read model of the forward target-path research lane (ADR-006).

    One small sidecar file, never ledger history, never the V4 or CPC snapshots.  Every
    level is allowlisted and flat; the research/gross/no-authority labels are constants
    of this projection, not values taken from the file.  Not an execution signal.
    """
    latest, reason = _read_bounded_explosion_json(CPC_EXPLOSION_TARGET_LATEST)
    latest = latest or {}
    age = _research_age_seconds(latest.get("updated_at_ms"))
    stale = age is None or age > CPC_EXPLOSION_STALE_SECONDS
    raw_cohorts = latest.get("cohorts") if isinstance(latest.get("cohorts"), dict) else {}
    cohorts: dict[str, Any] = {}
    for name in _TARGET_COHORTS:
        body = raw_cohorts.get(name) if isinstance(raw_cohorts.get(name), dict) else {}
        by_direction = body.get("by_direction") if isinstance(body.get("by_direction"), dict) else {}
        by_risk = body.get("by_late_entry_risk") if isinstance(body.get("by_late_entry_risk"), dict) else {}
        cohorts[name] = {
            "total": _target_pick(body.get("total"), _TARGET_BUCKET_KEYS),
            "by_direction": {key: _target_pick(by_direction.get(key), _TARGET_BUCKET_KEYS)
                             for key in ("long", "short")},
            "by_late_entry_risk": {key: _target_pick(by_risk.get(key), _TARGET_BUCKET_KEYS)
                                   for key in ("FRESH", "EXTENDED", "MATURE", "UNKNOWN")},
            "episodes": _target_scalar(body.get("episodes")),
            "attached_triggers": _target_scalar(body.get("attached_triggers")),
            "pending_entry": _target_scalar(body.get("pending_entry")),
        }
    recent = latest.get("recent") if isinstance(latest.get("recent"), list) else []
    rows = []
    for row in recent[:40]:
        if not isinstance(row, dict):
            continue
        item = _target_pick(row, _TARGET_ROW_KEYS)
        checkpoints = row.get("checkpoints") if isinstance(row.get("checkpoints"), dict) else {}
        item["checkpoints"] = {str(label)[:8]: _target_pick(cp, ("state", "mark_r", "realized_r"))
                               for label, cp in list(checkpoints.items())[:6]}
        rows.append(item)
    job_raw = latest.get("job") if isinstance(latest.get("job"), dict) else {}
    degraded = job_raw.get("degraded_reasons")
    job: dict[str, Any] = {
        "state": _target_scalar(job_raw.get("state")),
        "effective_state": "STALE" if stale and reason is None else _target_scalar(job_raw.get("state")),
        "degraded_reasons": [str(item)[:120] for item in degraded[:8]] if isinstance(degraded, list) else [],
        "duration_ms": _target_scalar(job_raw.get("duration_ms")),
    }
    for section, keys in _TARGET_JOB_SECTIONS.items():
        job[section] = _target_pick(job_raw.get(section), keys)
    tracking = job_raw.get("tracking") if isinstance(job_raw.get("tracking"), dict) else {}
    job["tracking"]["fetch_errors"] = _target_counter(tracking.get("fetch_errors"))
    geometry = latest.get("geometry") if isinstance(latest.get("geometry"), dict) else {}
    episode = latest.get("episode") if isinstance(latest.get("episode"), dict) else {}
    checkpoints_ms = latest.get("checkpoints_ms") if isinstance(latest.get("checkpoints_ms"), list) else []
    return {
        "ok": True,
        "read_only": True,
        "research_only": True,
        "experimental": True,
        "gross_only": True,
        "costs_proven": False,
        "not_an_execution_signal": True,
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "eligible_for_execution": False,
        "economic_validation": "NONE",
        "hypothesis_label": "EXPERIMENTAL_UNVALIDATED_OBSERVATION_HYPOTHESIS",
        "updated_at": utc_now(),
        "available": reason is None,
        "reason": reason,
        "stale": bool(stale and reason is None),
        "age_seconds": age,
        "updated_at_ms": _target_scalar(latest.get("updated_at_ms")),
        "decision_time": _target_scalar(latest.get("decision_time")),
        "config_sha256": _target_scalar(latest.get("config_sha256")),
        "window_days": _target_scalar(latest.get("window_days")),
        "knowledge_cutoff_ms": _target_scalar(latest.get("knowledge_cutoff_ms")),
        "knowledge_ready_ms": _target_scalar(latest.get("knowledge_ready_ms")),
        "contract": dict(_TARGET_CONTRACT),
        "geometry": _target_pick(geometry, ("version", "risk_atr_multiple", "stop_r", "target_r", "horizon_ms",
                                            "entry_basis", "path_bars", "notes")),
        "episode": _target_pick(episode, ("quiet_reset_ms", "track_ineligible")),
        "checkpoints_ms": [v for v in checkpoints_ms[:6] if isinstance(v, int)],
        "job": job,
        "cohorts": cohorts,
        "recent": rows,
    }


_V2_SCOPES = ("FORWARD_FROZEN", "HISTORICAL_DIAGNOSTIC")
_V2_ROLES = (
    "FRESH_DETECTION_COST_VIABLE",
    "FRESH_DETECTION_COST_INELIGIBLE",
    "EXTENDED_CONFIRMATION_COST_VIABLE",
    "EXTENDED_CONFIRMATION_COST_INELIGIBLE",
    "MATURE_NEGATIVE_CONTROL",
    "UNKNOWN_CONTROL",
)
_V2_DIRECTIONS = ("all", "long", "short")
_V2_METRIC_KEYS = (
    "hypotheses", "open_or_nondecided", "decided", "target_first", "stop_first",
    "cost_ready_n", "decision_boundaries", "target_first_rate", "gross_expectancy_r",
    "cost_stress_expectancy_r",
)


def cpc_explosion_v2_payload() -> dict[str, Any]:
    """Bounded projection of the zero-authority EXPLOSION V2 cohort evaluator.

    The source is a local, precomputed research read model.  This endpoint never
    reads ledgers or exchange state and stamps the authority/network contract as
    constants instead of trusting those fields from the source file.
    """
    latest, reason = _read_bounded_explosion_json(CPC_EXPLOSION_V2_LATEST)
    latest = latest or {}
    age = _research_age_seconds(latest.get("updated_at_ms"))
    stale = age is None or age > CPC_EXPLOSION_STALE_SECONDS

    source_counts = _target_pick(latest.get("source_counts"), ("read", "eligible", "window"))
    experiment = _target_pick(
        latest.get("experiment_contract"),
        ("fresh", "extended", "mature", "minimum_risk_bps", "cost_stress_total_bps",
         "historical_rows", "forward_rows"),
    )
    raw_cohorts = latest.get("cohorts") if isinstance(latest.get("cohorts"), dict) else {}
    cohorts: dict[str, Any] = {}
    for scope in _V2_SCOPES:
        raw_scope = raw_cohorts.get(scope) if isinstance(raw_cohorts.get(scope), dict) else {}
        roles: dict[str, Any] = {}
        for role in _V2_ROLES:
            raw_role = raw_scope.get(role) if isinstance(raw_scope.get(role), dict) else {}
            directions = {
                direction: _target_pick(raw_role.get(direction), _V2_METRIC_KEYS)
                for direction in _V2_DIRECTIONS
                if isinstance(raw_role.get(direction), dict)
            }
            if directions:
                roles[role] = directions
        cohorts[scope] = roles

    health = _target_scalar(latest.get("health_state"))
    return {
        "ok": True,
        "read_only": True,
        "research_only": True,
        "experimental": True,
        "not_an_execution_signal": True,
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "eligible_for_execution": False,
        "additional_exchange_requests": 0,
        "network_access": "NONE",
        "new_bbo_requests": 0,
        "new_kline_requests": 0,
        "updated_at": utc_now(),
        "available": reason is None,
        "reason": reason,
        "stale": bool(stale and reason is None),
        "age_seconds": age,
        "health_state": health,
        "effective_state": "STALE" if stale and reason is None and health != "DISABLED" else health,
        "updated_at_ms": _target_scalar(latest.get("updated_at_ms")),
        "activation_cutoff_ms": _target_scalar(latest.get("activation_cutoff_ms")),
        "config_sha256": _target_scalar(latest.get("config_sha256")),
        "source_counts": source_counts,
        "experiment_contract": experiment,
        "cohorts": cohorts,
    }


# ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007. Separate from _V2_* above: this
# projects the new experiment-matrix read models, never the single-cohort
# evaluator's own file. FRESH/EXTENDED are the only roles ever eligible for a
# winning label, and only for the "long"/"short" directions under the
# FORWARD_FROZEN scope; MATURE, UNKNOWN and the pooled "all" direction, and
# every HISTORICAL_DIAGNOSTIC row, are always diagnostic-only.
_V2_EXPERIMENT_SCOPES = ("FORWARD_FROZEN", "HISTORICAL_DIAGNOSTIC")
_V2_EXPERIMENT_ROLES = ("FRESH", "EXTENDED", "MATURE", "UNKNOWN")
_V2_EXPERIMENT_DIRECTIONS = ("all", "long", "short")
_V2_EXPERIMENT_GATED_ROLES = ("FRESH", "EXTENDED")
_V2_EXPERIMENT_GATED_DIRECTIONS = ("long", "short")
_V2_EXPERIMENT_PARAM_KEYS = ("minimum_risk_bps", "cost_stress_total_bps")
_V2_EXPERIMENT_GATES_CONFIG_KEYS = (
    "min_decision_boundaries", "min_forward_span_hours", "chronological_blocks",
    "max_negative_blocks", "bootstrap_resamples", "bootstrap_confidence",
)
_V2_EXPERIMENT_BUCKET_KEYS = (
    "hypotheses", "decided", "target_first", "stop_first",
    "target_first_rate", "gross_expectancy_r", "decision_boundaries",
)
_V2_EXPERIMENT_GATE_SCALAR_KEYS = (
    "eligibility", "cost_ready_decision_boundaries", "forward_span_hours",
    "negative_blocks", "cost_stress_expectancy_r", "passes_gates",
)
_V2_EXPERIMENT_BLOCK_KEYS = ("block", "start_ms", "end_ms", "boundaries", "n", "mean_r")
_V2_EXPERIMENT_REASON_CODES = {
    "insufficient_decision_boundaries", "insufficient_forward_span",
    "incomplete_chronological_blocks", "too_many_negative_blocks",
    "bootstrap_undefined", "bootstrap_ci_not_above_zero",
    "pooled_or_control_never_eligible",
}


def _v2_experiment_gate(raw: Any) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    result = _target_pick(raw, _V2_EXPERIMENT_GATE_SCALAR_KEYS)
    result["cost_stress_cluster_bootstrap95"] = _target_scalar(raw.get("cost_stress_cluster_bootstrap95"))
    blocks = raw.get("chronological_blocks")
    result["chronological_blocks"] = [
        _target_pick(block, _V2_EXPERIMENT_BLOCK_KEYS)
        for block in (blocks if isinstance(blocks, list) else [])[:6]
        if isinstance(block, dict)
    ]
    reasons = raw.get("reasons")
    result["reasons"] = [
        str(reason)[:80] for reason in (reasons if isinstance(reasons, list) else [])[:8]
        if isinstance(reason, str) and reason in _V2_EXPERIMENT_REASON_CODES
    ]
    return result


def _v2_experiment_bucket(raw: Any) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    bucket = _target_pick(raw, _V2_EXPERIMENT_BUCKET_KEYS)
    bucket["target_first_rate_wilson95"] = _target_scalar(raw.get("target_first_rate_wilson95"))
    bucket["gates"] = _v2_experiment_gate(raw.get("gates"))
    return bucket


def _v2_experiment_candidate_payload(experiment_id: str) -> dict[str, Any]:
    path = CPC_EXPLOSION_V2_EXPERIMENTS_DIR / f"{experiment_id}_latest.json"
    latest, reason = _read_bounded_explosion_json(path, CPC_EXPLOSION_V2_EXPERIMENTS_MAX_BYTES)
    latest = latest or {}
    age = _research_age_seconds(latest.get("updated_at_ms"))
    stale = age is None or age > CPC_EXPLOSION_STALE_SECONDS
    health = _target_scalar(latest.get("health_state"))

    raw_cohorts = latest.get("cohorts") if isinstance(latest.get("cohorts"), dict) else {}
    cohorts: dict[str, Any] = {}
    winning_slices: list[dict[str, str]] = []
    for scope in _V2_EXPERIMENT_SCOPES:
        raw_scope = raw_cohorts.get(scope) if isinstance(raw_cohorts.get(scope), dict) else {}
        roles: dict[str, Any] = {}
        for role in _V2_EXPERIMENT_ROLES:
            raw_role = raw_scope.get(role) if isinstance(raw_scope.get(role), dict) else {}
            directions: dict[str, Any] = {}
            for direction in _V2_EXPERIMENT_DIRECTIONS:
                raw_bucket = raw_role.get(direction)
                if not isinstance(raw_bucket, dict):
                    continue
                bucket = _v2_experiment_bucket(raw_bucket)
                is_gated = (
                    scope == "FORWARD_FROZEN" and role in _V2_EXPERIMENT_GATED_ROLES
                    and direction in _V2_EXPERIMENT_GATED_DIRECTIONS
                )
                if not is_gated:
                    # Hard-stamp this the same way authority/network fields are
                    # hard-stamped above, independent of whatever the source file
                    # says: MATURE, UNKNOWN, the pooled "all" direction, and every
                    # HISTORICAL_DIAGNOSTIC row are control-only/diagnostic-only
                    # and can never be a winner, even if a future regression in
                    # the local matrix module (or a corrupted file) claimed
                    # otherwise.
                    bucket["gates"]["eligibility"] = "DIAGNOSTIC_ONLY"
                    bucket["gates"]["passes_gates"] = False
                    bucket["gates"]["reasons"] = ["pooled_or_control_never_eligible"]
                directions[direction] = bucket
                if is_gated and bucket["gates"].get("passes_gates") is True:
                    winning_slices.append({"role": role, "direction": direction})
            if directions:
                roles[role] = directions
        cohorts[scope] = roles

    return {
        "experiment_id": experiment_id,
        "available": reason is None,
        "reason": reason,
        "stale": bool(stale and reason is None),
        "age_seconds": age,
        "health_state": health,
        "effective_state": "STALE" if stale and reason is None and health != "DISABLED" else health,
        "updated_at_ms": _target_scalar(latest.get("updated_at_ms")),
        "config_sha256": _target_scalar(latest.get("config_sha256")),
        "activation_cutoff_ms": _target_scalar(latest.get("activation_cutoff_ms")),
        "params": _target_pick(latest.get("params"), _V2_EXPERIMENT_PARAM_KEYS),
        "selection_gates": _target_pick(latest.get("selection_gates"), _V2_EXPERIMENT_GATES_CONFIG_KEYS),
        "cohorts": cohorts,
        "overall_state": "WINNER" if winning_slices else "NO_WINNER",
        "winning_slices": winning_slices,
    }


def cpc_explosion_v2_experiments_payload() -> dict[str, Any]:
    """Bounded projection of the zero-authority EXPLOSION V2 experiment matrix.

    ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007. Reads only the bounded index
    file and the fixed three candidate files that ADR's manifest names, each
    addressed by its exact experiment_id filename -- never by globbing the
    output directory. Never reads V1 or V2-cohort ledgers, never makes an
    exchange/network call, and never shares a path, module import, or output
    file with cpc_explosion_v2_cohort.py / /api/cpc/explosion/v2. Every field
    is allowlisted and the authority/network contract is stamped as constants,
    never trusted from the source files.
    """
    index_latest, index_reason = _read_bounded_explosion_json(
        CPC_EXPLOSION_V2_EXPERIMENTS_INDEX, CPC_EXPLOSION_V2_EXPERIMENTS_MAX_BYTES
    )
    index_latest = index_latest or {}
    index_age = _research_age_seconds(index_latest.get("updated_at_ms"))
    index_stale = index_age is None or index_age > CPC_EXPLOSION_STALE_SECONDS
    index_health = _target_scalar(index_latest.get("health_state"))

    candidates = {
        experiment_id: _v2_experiment_candidate_payload(experiment_id)
        for experiment_id in CPC_EXPLOSION_V2_EXPERIMENT_IDS
    }

    return {
        "ok": True,
        "read_only": True,
        "research_only": True,
        "experimental": True,
        "not_an_execution_signal": True,
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "eligible_for_execution": False,
        "additional_exchange_requests": 0,
        "network_access": "NONE",
        "new_bbo_requests": 0,
        "new_kline_requests": 0,
        "updated_at": utc_now(),
        "index_available": index_reason is None,
        "index_reason": index_reason,
        "index_stale": bool(index_stale and index_reason is None),
        "index_age_seconds": index_age,
        "index_health_state": index_health,
        "index_effective_state": (
            "STALE" if index_stale and index_reason is None and index_health != "DISABLED" else index_health
        ),
        "index_updated_at_ms": _target_scalar(index_latest.get("updated_at_ms")),
        "experiment_ids": list(CPC_EXPLOSION_V2_EXPERIMENT_IDS),
        "candidates": candidates,
    }


def cpc_explosion_payload() -> dict[str, Any]:
    """Bounded read model of the zero-authority EXPLOSION telemetry lane.

    Reads only two small sidecar artifacts (never history, never the V4 or CPC
    snapshots) and allowlists every field. Observation only: no candidate, no
    intent, no execution input.
    """
    latest, latest_reason = _read_bounded_explosion_json(CPC_EXPLOSION_LATEST)
    status, status_reason = _read_bounded_explosion_json(CPC_EXPLOSION_STATUS)
    latest, status = latest or {}, status or {}

    def rows(name: str, limit: int) -> list[dict[str, Any]]:
        value = latest.get(name)
        value = value if isinstance(value, list) else []
        return [{key: row[key] for key in _EXPLOSION_SIGNAL_KEYS if key in row}
                for row in value[:limit] if isinstance(row, dict)]

    reason_counts = latest.get("reason_counts")
    reason_counts = reason_counts if isinstance(reason_counts, dict) else {}
    counts = latest.get("counts")
    weights = latest.get("weights")
    summary = latest.get("outcome_summary_24h")
    age = _research_age_seconds(status.get("updated_at_ms"))
    stale = age is None or age > CPC_EXPLOSION_STALE_SECONDS
    health = status.get("health_state")
    errors = status.get("errors") if isinstance(status.get("errors"), list) else []
    exchange_status = status.get("exchange") if isinstance(status.get("exchange"), dict) else {}
    return {
        "ok": True,
        "read_only": True,
        "research_only": True,
        "experimental": True,
        "runtime_authority": "NONE",
        "execution_authority": "NONE",
        "eligible_for_execution": False,
        "hypothesis_label": "EXPERIMENTAL_UNVALIDATED_OBSERVATION_HYPOTHESIS",
        "updated_at": utc_now(),
        "job": {
            "available": status_reason is None,
            "reason": status_reason,
            "health_state": health,
            "effective_state": "STALE" if stale and health not in (None, "DISABLED") else health,
            "updated_at_ms": status.get("updated_at_ms"),
            "age_seconds": age,
            "stale": bool(stale and status_reason is None),
            "decision_time": status.get("decision_time"),
            "evaluation_complete": status.get("evaluation_complete"),
            "universe_count": status.get("universe_count"),
            "evaluated": status.get("evaluated"),
            "triggered": status.get("triggered"),
            "unavailable": status.get("unavailable"),
            "duration_ms": status.get("duration_ms"),
            "budget": status.get("budget") if isinstance(status.get("budget"), dict) else None,
            "exchange": {key: exchange_status.get(key) for key in (
                "public_error", "public_symbols", "demo_compat_error",
                "demo_compat_cache_age_ms", "demo_compat_counts")},
            "errors": [str(item)[:160] for item in errors[:5]],
        },
        "latest": {
            "available": latest_reason is None,
            "reason": latest_reason,
            "decision_time": latest.get("decision_time"),
            "knowledge_cutoff_ms": latest.get("knowledge_cutoff_ms"),
            "trigger_threshold": latest.get("trigger_threshold"),
            "weights": weights if isinstance(weights, dict) else None,
            "counts": counts if isinstance(counts, dict) else {},
            "reason_counts": dict(list(reason_counts.items())[:40]),
            "top_signals": rows("top_signals", 20),
            "recent_observations": rows("recent_observations", 40),
            "outcome_summary_24h": summary if isinstance(summary, dict) else {},
        },
    }


def _bounded_cpc_portfolio_projection(
    monitoring: Any, runtime: Any,
) -> dict[str, Any]:
    """Allowlist the bounded V2 observer and runtime artifacts for the UI."""
    monitoring = monitoring if isinstance(monitoring, dict) else {}
    runtime = runtime if isinstance(runtime, dict) else {}

    candidates = monitoring.get("candidates")
    candidate_rows = candidates if isinstance(candidates, list) else []
    bounded_candidates = []
    for row in candidate_rows[:20]:
        if not isinstance(row, dict):
            continue
        bounded_candidates.append({
            key: row.get(key)
            for key in (
                "candidate_id", "pool_rank", "symbol", "side",
                "selector_score", "snapshot_id", "decision_time", "as_of_ms",
            )
            if key in row
        })

    allocation_plan = runtime.get("allocation_plan")
    allocation_plan = allocation_plan if isinstance(allocation_plan, dict) else {}
    allocation = allocation_plan.get("allocation")
    allocation = allocation if isinstance(allocation, dict) else {}

    def allocation_rows(name: str) -> list[dict[str, Any]]:
        rows = allocation.get(name)
        rows = rows if isinstance(rows, list) else []
        bounded = []
        for row in rows[:20]:
            if not isinstance(row, dict):
                continue
            bounded.append({
                key: row.get(key)
                for key in (
                    "candidate_id", "pool_rank", "symbol", "side",
                    "selector_score", "risk_usdt", "allocation_reason",
                )
                if key in row
            })
        return bounded

    raw_results = runtime.get("results")
    result_rows = raw_results if isinstance(raw_results, list) else []
    bounded_results = []
    for row in result_rows[-20:]:
        if not isinstance(row, dict):
            continue
        bounded_results.append({
            key: row.get(key)
            for key in (
                "candidate_id", "symbol", "status", "stage", "reason",
                "reasons", "released",
            )
            if key in row
        })

    raw_execution_universe_rejected = runtime.get("execution_universe_rejected")
    raw_execution_universe_rejected = (
        raw_execution_universe_rejected
        if isinstance(raw_execution_universe_rejected, list) else []
    )
    bounded_execution_universe_rejected = []
    for row in raw_execution_universe_rejected[:20]:
        if not isinstance(row, dict):
            continue
        bounded_execution_universe_rejected.append({
            key: row.get(key)
            for key in (
                "candidate_id", "pool_rank", "symbol", "side", "status",
                "stage", "reason",
            )
            if key in row
        })

    raw_last_batch = runtime.get("last_batch")
    raw_last_batch = raw_last_batch if isinstance(raw_last_batch, dict) else {}
    raw_last_results = raw_last_batch.get("results")
    raw_last_results = raw_last_results if isinstance(raw_last_results, list) else []
    bounded_last_results = []
    for row in raw_last_results[-20:]:
        if not isinstance(row, dict):
            continue
        bounded_last_results.append({
            key: row.get(key)
            for key in (
                "candidate_id", "symbol", "status", "stage", "reason",
                "reasons", "released",
            )
            if key in row
        })

    portfolio_summary = allocation.get("portfolio")
    portfolio_summary = portfolio_summary if isinstance(portfolio_summary, dict) else {}
    return {
        "available": bool(monitoring),
        "schema_version": monitoring.get("schema_version"),
        "snapshot_id": monitoring.get("snapshot_id"),
        "decision_time": monitoring.get("decision_time"),
        "pool_status": monitoring.get("pool_status"),
        "pool_counts": (
            dict(monitoring.get("pool_counts"))
            if isinstance(monitoring.get("pool_counts"), dict) else {}
        ),
        "candidate_count": monitoring.get("candidate_count"),
        "candidate_list_truncated": bool(monitoring.get("candidate_list_truncated")),
        "candidates": bounded_candidates,
        "correlation": {
            "evidence_id": monitoring.get("correlation_evidence_id"),
            "lookback_hours": monitoring.get("correlation_lookback_hours"),
            "pair_count": monitoring.get("correlation_pair_count"),
            "unavailable_pair_count": monitoring.get(
                "correlation_unavailable_pair_count"),
            "context_symbol_count": monitoring.get(
                "correlation_context_symbol_count"),
        },
        "runtime": {
            "available": bool(runtime),
            "schema_version": runtime.get("schema_version"),
            "status": runtime.get("status"),
            "reason": runtime.get("reason"),
            "updated_at_ms": runtime.get("updated_at_ms"),
            "snapshot_id": runtime.get("snapshot_id"),
            "decision_time": runtime.get("decision_time"),
            "expires_at_ms": runtime.get("expires_at_ms"),
            "halt_reason": runtime.get("halt_reason"),
            "allocation_plan_id": allocation_plan.get("allocation_plan_id"),
            "allocation_status": allocation_plan.get("status"),
            "accepted": allocation_rows("accepted"),
            "rejected": allocation_rows("rejected"),
            "portfolio": {
                key: portfolio_summary.get(key)
                for key in (
                    "positions_after", "risk_usdt_after", "aggregate_cap_usdt",
                    "direction_cap_usdt", "cluster_cap_usdt",
                )
                if key in portfolio_summary
            },
            "results": bounded_results,
            "results_truncated": len(result_rows) > 20,
            "execution_universe_rejected": bounded_execution_universe_rejected,
            "execution_universe_rejected_truncated": (
                len(raw_execution_universe_rejected) > 20
            ),
            "last_batch": {
                "recorded_at_ms": raw_last_batch.get("recorded_at_ms"),
                "status": raw_last_batch.get("status"),
                "snapshot_id": raw_last_batch.get("snapshot_id"),
                "allocation_plan_id": raw_last_batch.get("allocation_plan_id"),
                "halt_reason": raw_last_batch.get("halt_reason"),
                "results": bounded_last_results,
                "results_truncated": len(raw_last_results) > 20,
            } if raw_last_batch else None,
        },
    }


def engine_performance(closed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in closed:
        grouped[str(row.get("engine") or "-")].append(row)
    out = []
    for engine, rows in sorted(grouped.items()):
        outcomes = Counter(str(r.get("outcome") or r.get("outcome_display") or "-").lower() for r in rows)
        total = len(rows)
        realized = sum(as_float(r.get("realized_pnl_usdt")) or 0 for r in rows)
        tp1 = outcomes.get("tp1", 0)
        tp2 = outcomes.get("tp2", 0)
        stop = outcomes.get("stop", 0)
        be_stop = outcomes.get("be_stop", 0) + outcomes.get("be", 0)
        profit_lock = sum(1 for row in rows if is_profit_lock_close(row))
        expired = outcomes.get("expired", 0)
        other = max(0, total - tp1 - tp2 - stop - be_stop - profit_lock - expired)
        out.append(
            {
                "engine": engine,
                "total": total,
                "tp1": tp1,
                "tp2": tp2,
                "stop": stop,
                "be_stop": be_stop,
                "profit_lock": profit_lock,
                "expired": expired,
                "other": other,
                "accounted_total": tp1 + tp2 + stop + be_stop + profit_lock + expired + other,
                "tp1_pct": round((tp1 / total) * 100, 2) if total else 0,
                "tp2_pct": round((tp2 / total) * 100, 2) if total else 0,
                "stop_pct": round((stop / total) * 100, 2) if total else 0,
                "be_pct": round((be_stop / total) * 100, 2) if total else 0,
                "profit_lock_pct": round((profit_lock / total) * 100, 2) if total else 0,
                "expectancy_pct": round(realized / total, 4) if total else 0,
            }
        )
    return out


def is_profit_lock_close(row: dict[str, Any]) -> bool:
    outcome = str(row.get("outcome") or row.get("outcome_display") or "").lower()
    order = row.get("outcome_order") if isinstance(row.get("outcome_order"), dict) else {}
    client_id = str(order.get("clientAlgoId") or "")
    if outcome in {"be", "be_stop"}:
        return False
    return "profit" in outcome or "lock" in outcome or client_id.startswith("v4pl_")


def trade_notional(row: dict[str, Any]) -> float:
    return abs((as_float(row.get("entry_price")) or 0) * (as_float(row.get("qty")) or 0))


def active_closed_trades(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in rows if str(row.get("source_label") or "") in ACTIVE_CLOSED_SOURCE_LABELS]


def load_ui_evaluation_epoch() -> dict[str, Any] | None:
    """Display-only start; never rewrites canonical evaluation or source decisions."""
    if not UI_EVALUATION_EPOCH.exists():
        return None
    if UI_EVALUATION_EPOCH.stat().st_size > 16384:
        raise ValueError('ui_evaluation_epoch_size')
    epoch = json.loads(UI_EVALUATION_EPOCH.read_text())
    if (not isinstance(epoch, dict) or epoch.get('schema') != 'V4UiEvaluationEpochV1'
            or type(epoch.get('entries_from_ms')) is not int or epoch['entries_from_ms'] <= 0
            or not isinstance(epoch.get('id'), str) or not epoch['id']):
        raise ValueError('invalid_ui_evaluation_epoch')
    return epoch


def current_lineage_closed_trades(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Current source cash scope, including incidents; not clean strategy proof."""
    current = [row for row in active_closed_trades(rows)
            if row.get("reporting_cohort_id") == CURRENT_REPORTING_COHORT_ID]
    epoch = load_ui_evaluation_epoch()
    policy = read_json(SUCCESSOR_EVALUATION_POLICY, {}) if SUCCESSOR_EVALUATION_POLICY.exists() else None
    if policy is None and epoch is None:
        return current
    boundary = policy.get('entries_from_ms') if policy else 0
    if policy is not None and (type(boundary) is not int or not policy.get('evaluation_id')):
        return []  # Invalid projection policy never claims clean performance.
    boundary = max(boundary, epoch['entries_from_ms'] if epoch else 0)
    result = []
    for row in current:
        try:
            opened = datetime.fromisoformat(str(row.get('opened_at')).replace('Z', '+00:00'))
            if opened.tzinfo is None:
                continue
            after = int(opened.timestamp() * 1000) >= boundary
        except (ValueError, TypeError, OverflowError):
            continue
        if after and (policy is None or row.get('evaluation_id') == policy['evaluation_id']):
            result.append(row)
    return result


def current_reporting_closed_trades(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    current = current_lineage_closed_trades(rows)
    if not SUCCESSOR_EVALUATION_POLICY.exists():
        return current
    return [row for row in current if row.get('evaluation_eligible') is True]


def closed_source_breakdown(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    breakdown: dict[str, dict[str, Any]] = {}
    for row in rows:
        source = str(row.get("source_label") or "Unknown")
        item = breakdown.setdefault(source, {"closed_count": 0, "net_pnl_usdt": Decimal("0")})
        item["closed_count"] += 1
        net = row.get("net_pnl_usdt")
        item["net_pnl_usdt"] += dec(net if net not in (None, "") else row.get("realized_pnl_usdt"))
    return {
        source: {
            "closed_count": values["closed_count"],
            "net_pnl_usdt": round(float(values["net_pnl_usdt"]), 6),
        }
        for source, values in sorted(breakdown.items())
    }


def milestone_performance(positions: list[dict[str, Any]], closed: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(closed)
    wins = sum(1 for row in closed if (as_float(row.get("net_pnl_usdt") or row.get("realized_pnl_usdt")) or 0) > 0)
    losses = sum(1 for row in closed if (as_float(row.get("net_pnl_usdt") or row.get("realized_pnl_usdt")) or 0) < 0)
    flat = total - wins - losses
    outcomes = Counter(str(row.get("outcome") or row.get("outcome_display") or "-").lower() for row in closed)
    profit_lock = sum(1 for row in closed if is_profit_lock_close(row))
    gross = sum(as_float(row.get("realized_pnl_usdt")) or 0 for row in closed)
    commission = sum(as_float(row.get("commission_usdt")) or 0 for row in closed)
    net = sum(as_float(row.get("net_pnl_usdt")) if as_float(row.get("net_pnl_usdt")) is not None else (as_float(row.get("realized_pnl_usdt")) or 0) for row in closed)
    notional = sum(trade_notional(row) for row in closed)
    return {
        "open_count": len(positions),
        "closed_count": total,
        "wins": wins,
        "losses": losses,
        "flat": flat,
        "winrate_pct": round((wins / total) * 100, 2) if total else 0,
        "tp1": outcomes.get("tp1", 0),
        "tp2": outcomes.get("tp2", 0),
        "profit_lock": profit_lock,
        "be_stop": outcomes.get("be_stop", 0) + outcomes.get("be", 0),
        "stop": outcomes.get("stop", 0),
        "closed_other": max(0, total - outcomes.get("tp1", 0) - outcomes.get("tp2", 0) - outcomes.get("stop", 0) - outcomes.get("be_stop", 0) - outcomes.get("be", 0) - profit_lock),
        "realized_pnl_usdt": round(gross, 6),
        "commission_usdt": round(commission, 6),
        "net_pnl_usdt": round(net, 6),
        "notional_usdt": round(notional, 6),
        "net_pnl_pct": round((net / notional) * 100, 6) if notional else None,
    }


def pnl_summary(positions: list[dict[str, Any]], closed: list[dict[str, Any]]) -> dict[str, Any]:
    open_pnl = sum(as_float(row.get("pnl_usdt")) or 0 for row in positions)
    realized_pnl = sum(as_float(row.get("realized_pnl_usdt")) or 0 for row in closed)
    commission = sum(as_float(row.get("commission_usdt")) or 0 for row in closed)
    net = sum(as_float(row.get("net_pnl_usdt")) if as_float(row.get("net_pnl_usdt")) is not None else (as_float(row.get("realized_pnl_usdt")) or 0) for row in closed)
    open_notional = sum(abs(as_float(row.get("notional")) or 0) for row in positions)
    winners = sum(1 for row in positions if (as_float(row.get("pnl_usdt")) or 0) > 0)
    losers = sum(1 for row in positions if (as_float(row.get("pnl_usdt")) or 0) < 0)
    return {
        "open_pnl_usdt": round(open_pnl, 6),
        "realized_pnl_usdt": round(realized_pnl, 6),
        "commission_usdt": round(commission, 6),
        "net_pnl_usdt": round(net, 6),
        "total_pnl_usdt": round(open_pnl + net, 6),
        "open_notional_usdt": round(open_notional, 6),
        "open_pnl_pct_of_notional": round((open_pnl / open_notional) * 100, 6) if open_notional else None,
        "winning_open_positions": winners,
        "losing_open_positions": losers,
    }


def build_db_read_model_comparison(
    file_perf: dict[str, Any],
    file_engine_perf: list[dict[str, Any]],
    trusted_closed_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    report = read_json(V4_CLOSED_TRADES_DB_READ_MODEL, {})
    summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
    parity = report.get("parity") if isinstance(report.get("parity"), dict) else {}
    db_engines = report.get("engine_performance") if isinstance(report.get("engine_performance"), list) else []
    raw_db_closed = report.get("closed_trades") if isinstance(report.get("closed_trades"), list) else []
    db_closed = trusted_closed_rows if trusted_closed_rows is not None else raw_db_closed
    
    if trusted_closed_rows is not None:
        db_engines = file_engine_perf  # Same evaluation scope, not archival totals.
        wins = sum(1 for x in db_closed if str(x.get("pnl_class") or "").lower() == "win")
        losses = sum(1 for x in db_closed if str(x.get("pnl_class") or "").lower() == "loss")
        flats = sum(1 for x in db_closed if str(x.get("pnl_class") or "").lower() == "flat")
        closed_count = len(db_closed)
        decided = wins + losses
        winrate_pct = round((wins / decided * 100), 2) if decided > 0 else 0.0
        
        net_pnl_usdt = float(sum(dec(x.get("net_pnl_usdt")) for x in db_closed))
        realized_pnl_usdt = float(sum(dec(x.get("realized_pnl_usdt")) for x in db_closed))
        commission_usdt = float(sum(dec(x.get("commission_usdt")) for x in db_closed))
        
        outcomes = {}
        for x in db_closed:
            outcome = x.get("outcome") or "unattributed_close"
            outcomes[outcome] = outcomes.get(outcome, 0) + 1
            
        summary = {
            "closed_count": closed_count,
            "wins": wins,
            "losses": losses,
            "flat": flats,
            "winrate_pct": winrate_pct,
            "net_pnl_usdt": net_pnl_usdt,
            "realized_pnl_usdt": realized_pnl_usdt,
            "commission_usdt": commission_usdt,
            "outcomes": outcomes
        }
    
    file_engine_total = sum(int(row.get("total") or 0) for row in file_engine_perf if isinstance(row, dict))
    return {
        "ok": bool(report.get("ok")),
        "status": report.get("status") or ("ok" if report.get("ok") else "missing"),
        "updated_at": report.get("updated_at"),
        "mode": report.get("mode"),
        "source": report.get("source") or {},
        "parity": parity,
        "summary": summary,
        "closed_trades_count": len(db_closed),
        "raw_closed_trades_count": len(raw_db_closed),
        "closed_trades": db_closed[:600],
        "engine_count": len(db_engines),
        "compare": {
            "file_milestone_closed_count": file_perf.get("closed_count"),
            "file_milestone_net_pnl_usdt": file_perf.get("net_pnl_usdt"),
            "file_milestone_winrate_pct": file_perf.get("winrate_pct"),
            "file_engine_total": file_engine_total,
            "db_closed_count": summary.get("closed_count"),
            "db_net_pnl_usdt": summary.get("net_pnl_usdt"),
            "db_winrate_pct": summary.get("winrate_pct"),
            "count_diff": (summary.get("closed_count") or 0) - (file_perf.get("closed_count") or 0),
            "net_pnl_diff_usdt": round(float(dec(summary.get("net_pnl_usdt")) - dec(file_perf.get("net_pnl_usdt"))), 8),
        },
    }


def build_snapshot() -> dict[str, Any]:
    files = latest_files()
    settings = read_json(files["settings"], {})
    telemetry = read_json(files["telemetry"], {})
    decision = read_json(files["decision"], {})
    lifecycle = read_json(files["lifecycle"], {})
    exchange_ui_snapshot = read_json(files["exchange_ui_snapshot"], {})
    exchange_ui_snapshot_status = read_json(files["exchange_ui_snapshot_status"], {})
    positions_state = read_json(files["positions_state"], {})
    profit_lock = read_json(files["profit_lock"], {})
    submit = read_json(files["submit"], {})
    protect = read_json(files["protect"], {})
    cancel_stale = read_json(files["cancel_stale"], {})
    cancel_orphan = read_json(files["cancel_orphan"], {})
    intent = read_json(files["intent"], {})
    recent_fills = read_json(files["recent_fills"], {})
    symbol_settings_state = read_json(files["symbol_settings_state"], {})
    symbol_settings_result = read_json(files["symbol_settings_result"], {})
    position_margin_result = read_json(files["position_margin_result"], {})
    chain_latency = read_json(files["chain_latency_report"], {})
    order_intents: list[dict[str, Any]] = read_jsonl_tail(files["order_intents"], 500)
    intent_by_symbol = {
        str(row.get("symbol") or "").upper(): row
        for row in order_intents
        if isinstance(row, dict) and row.get("symbol")
    }
    fill_by_symbol: dict[str, dict[str, Any]] = {}
    for trade in recent_fills.get("trades") or []:
        if not isinstance(trade, dict) or not trade.get("symbol"):
            continue
        symbol = str(trade.get("symbol") or "").upper()
        current = fill_by_symbol.get(symbol)
        if current is None or (parse_ts(trade.get("time")) or datetime.min.replace(tzinfo=timezone.utc)) >= (parse_ts(current.get("time")) or datetime.min.replace(tzinfo=timezone.utc)):
            fill_by_symbol[symbol] = trade
    cutoff_payload, closed_cutoff, cutoff_enabled = load_trusted_closed_cutoff()
    db_closed_rows_raw, closed_source = db_closed_read_model_rows()
    db_stale_behind_closed_ledger = file_newer_than(files["closed_trades"], V4_CLOSED_TRADES_DB_READ_MODEL)
    if db_closed_rows_raw and db_stale_behind_closed_ledger:
        # OPERATIONAL LAW: the UI must show a freshly closed trade as soon as
        # the live closed ledger has it. DB read-model is preferred only while
        # it is at least as fresh as the closed ledger.
        closed_source = {
            **closed_source,
            "source": "file",
            "db_usable": False,
            "fallback_reason": "closed_ledger_newer_than_db_read_model",
            "db_stale_behind_closed_ledger": True,
        }
        db_closed_rows_raw = []
    db_closed_rows, db_cutoff_meta = apply_trusted_closed_cutoff(db_closed_rows_raw, closed_cutoff, cutoff_enabled)
    if db_closed_rows_raw:
        closed_all = [compact_closed_trade(normalize_closed_trade(x)) for x in db_closed_rows]
    else:
        # closed_trades.jsonl is atomically rewritten newest-first by the sync
        # job. Reading its tail drops the newest rows until the DB model catches
        # up, which makes recent closes disappear and later reappear in the UI.
        # The fallback must cover the full bounded ledger, otherwise retired
        # lineages can crowd older active Signal rows out of the live totals.
        raw_file_closed = [compact_closed_trade(normalize_closed_trade(x)) for x in read_jsonl_head(files["closed_trades"], limit=5000)]
        closed_all, file_cutoff_meta = apply_trusted_closed_cutoff(raw_file_closed, closed_cutoff, cutoff_enabled)
    if db_closed_rows_raw:
        file_cutoff_meta = {
            "enabled": cutoff_enabled,
            "raw_count": None,
            "trusted_count": None,
            "hidden_pre_cutoff_count": None,
            "hidden_unknown_time_count": None,
            "reason": "db_read_model_used",
        }
    closed_all_sorted = tag_post_risk_stabilization(sorted(closed_all, key=closed_sort_key, reverse=True))
    closed_sorted = current_reporting_closed_trades(closed_all_sorted)
    lineage_closed = current_lineage_closed_trades(closed_all_sorted)
    evaluation_excluded = [row for row in lineage_closed if row.get('evaluation_eligible') is not True]
    milestone_closed, milestone = apply_closed_milestone(closed_sorted, "VVVUSDT")

    profit_lock_positions = profit_lock.get("positions") if isinstance(profit_lock.get("positions"), list) else []
    profit_lock_by_symbol = {
        str(row.get("symbol") or "").upper(): row
        for row in profit_lock_positions
        if isinstance(row, dict) and row.get("status") == "mirrored"
    }
    lifecycle_positions = lifecycle.get("positions") if isinstance(lifecycle.get("positions"), list) else []
    exchange_ui_age = file_age_seconds(files["exchange_ui_snapshot"])
    exchange_ui_usable = (
        isinstance(exchange_ui_snapshot, dict)
        and exchange_ui_snapshot.get("schema_version") == "execution_v4_exchange_ui_snapshot_v1"
        and exchange_ui_snapshot.get("read_complete") is True
        and exchange_ui_age is not None
        and exchange_ui_age <= 15
        and isinstance(exchange_ui_snapshot.get("positions"), list)
        and isinstance(exchange_ui_snapshot.get("open_orders"), list)
    )
    positions_source = "lifecycle_report"
    if exchange_ui_usable:
        lifecycle_by_identity: dict[tuple[str, str], dict[str, Any]] = {}
        for row in lifecycle_positions:
            if not isinstance(row, dict):
                continue
            identity = (str(row.get("symbol") or "").upper(), str(row.get("side") or "").lower())
            lifecycle_by_identity[identity] = row
        merged_positions: list[dict[str, Any]] = []
        for raw_position in exchange_ui_snapshot.get("positions") or []:
            if not isinstance(raw_position, dict):
                continue
            amount = dec(raw_position.get("positionAmt"))
            side = "long" if amount > 0 else "short" if amount < 0 else ""
            symbol = str(raw_position.get("symbol") or "").upper()
            if not symbol or not side:
                continue
            existing = lifecycle_by_identity.get((symbol, side))
            merged = dict(existing) if isinstance(existing, dict) else {
                "symbol": symbol,
                "side": side,
                "engine": None,
                "timeframe": None,
                "state": "UNMATCHED_EXCHANGE_POSITION",
                "state_reasons": ["fast_exchange_snapshot_before_lifecycle_reconcile"],
                "plan_snapshot": {},
                "protection": {},
            }
            merged["updated_at"] = exchange_ui_snapshot.get("updated_at")
            merged["position_open"] = True
            merged["position"] = dict(raw_position)
            merged["stale_exchange_read"] = False
            merged_positions.append(merged)
        lifecycle_positions = merged_positions
        positions_source = "exchange_ui_snapshot"
    need_public_prices = False
    for x in lifecycle_positions:
        if isinstance(x, dict):
            pos_dict = x.get("position") if isinstance(x.get("position"), dict) else {}
            if dec(pos_dict.get("markPrice")) <= 0:
                need_public_prices = True
                break

    public_prices = {}
    if need_public_prices:
        public_prices = fetch_public_price_map([str(x.get("symbol") or "").upper() for x in lifecycle_positions if isinstance(x, dict)], settings)
    if not lifecycle_positions:
        # A fresh, complete exchange snapshot with zero positions is
        # authoritative.  Do not resurrect stale lifecycle positions.
        if not exchange_ui_usable:
            state_positions = positions_state.get("positions") if isinstance(positions_state.get("positions"), list) else []
            if state_positions:
                lifecycle_positions = state_positions
                positions_source = "positions_state_fallback"
    lifecycle_positions, suppressed_closed_stale_positions = suppress_canonically_closed_stale_positions(
        [x for x in lifecycle_positions if isinstance(x, dict)],
        closed_all_sorted,
    )
    positions = [
        normalize_position(
            x,
            profit_lock_by_symbol.get(str(x.get("symbol") or "").upper()),
            intent_by_symbol.get(str(x.get("symbol") or "").upper()),
            fill_by_symbol.get(str(x.get("symbol") or "").upper()),
            public_prices.get(str(x.get("symbol") or "").upper()),
        )
        for x in lifecycle_positions
    ]
    open_order_source = exchange_ui_snapshot if exchange_ui_usable else lifecycle
    open_orders = [normalize_order(x) for x in open_order_source.get("open_orders") or [] if isinstance(x, dict)]
    # The live dashboard represents the active strategy lineage. Retired LLM
    # and Shadow rows remain available as explicit historical audit scopes.
    pnl = pnl_summary(positions, closed_sorted)
    historical_pnl = pnl_summary([], closed_all_sorted)
    perf_summary = milestone_performance(positions, milestone_closed)
    total_perf_summary = milestone_performance(positions, closed_all_sorted)
    perf_rows = engine_performance(closed_sorted)
    historical_perf_rows = engine_performance(closed_all_sorted)
    db_read_model = build_db_read_model_comparison(
        milestone_performance([], closed_sorted), perf_rows,
        current_reporting_closed_trades(db_closed_rows))
    candidates = decision.get("execution_candidates") or []
    rejections = decision.get("execution_rejections") or []
    safety = telemetry.get("write_safety") or {}
    counts = {
        "accepted": (decision.get("decision") or {}).get("accepted", 0),
        "rejected": (decision.get("decision") or {}).get("rejected", 0),
        "positions": len(positions),
        "open_orders": open_order_source.get("open_order_count", len(open_orders)),
        "protected": telemetry.get("execution_telemetry", {}).get("protected_count", 0),
        "unprotected": telemetry.get("execution_telemetry", {}).get("unprotected_count", 0),
        "candidates": len(candidates),
        "closed": len(closed_sorted),
        "closed_all": len(closed_all),
        "milestone_closed": len(milestone_closed),
    }
    return {
        "ok": True,
        "version": APP_VERSION,
        "updated_at": utc_now(),
        "root": str(ROOT),
        "mode": settings.get("mode"),
        "environment": settings.get("environment"),
        "entry_mode": settings.get("entry_mode"),
        "risk": settings.get("risk") or {},
        "pnl": pnl,
        "closed_evaluation_scopes": {
            "source_cash": milestone_performance([], lineage_closed),
            "clean_diagnostic": milestone_performance([], closed_sorted),
            "excluded_diagnostic": milestone_performance([], evaluation_excluded),
            "excluded_reasons": dict(Counter(str(row.get('evaluation_reason') or 'UNCLASSIFIED')
                                              for row in evaluation_excluded)),
            "funding_basis": "EXCLUDING_SEPARATELY_RECONCILED_FUNDING",
            "incident_eligibility_unchanged": True,
            "excluded_rows_limit": 128,
        },
        "historical_pnl": historical_pnl,
        "milestone": milestone,
        "performance_summary": perf_summary,
        "historical_performance_summary": total_perf_summary,
        "safety": safety,
        "ages": {name: file_age_seconds(path) for name, path in files.items() if name != "order_intents"},
        "counts": counts,
        "gaps": telemetry.get("gaps") or [],
        "signal": {
            "source": decision.get("source") or telemetry.get("sources", {}).get("raw_signal_source") or {},
            "latency": decision.get("latency_summary") or {},
        },
        "decision": decision.get("decision") or {},
        "policy": decision.get("policy") or {},
        "sanitizer": decision.get("sanitizer") or {},
        "pro_scalp_sanitizer": decision.get("pro_scalp_sanitizer") or {},
        "submit": submit,
        "protect": protect,
        "cancel_stale": cancel_stale,
        "cancel_orphan": cancel_orphan,
        "lifecycle": {
            "exchange_status": open_order_source.get("exchange_status") or lifecycle.get("exchange_status") or {},
            "plan_count": lifecycle.get("plan_count", 0),
            "open_position_count": open_order_source.get("open_position_count", len(positions)),
            "open_order_count": open_order_source.get("open_order_count", len(open_orders)),
            "positions_source": positions_source,
            "exchange_ui_snapshot_updated_at": exchange_ui_snapshot.get("updated_at"),
            "exchange_ui_snapshot_age_seconds": exchange_ui_age,
            "exchange_ui_snapshot_usable": exchange_ui_usable,
            "exchange_ui_snapshot_status": exchange_ui_snapshot_status,
            "positions_state_updated_at": positions_state.get("updated_at"),
            "lifecycle_report_updated_at": lifecycle.get("updated_at"),
            "state_write_skipped": lifecycle.get("state_write_skipped"),
            "state_write_skip_reason": lifecycle.get("state_write_skip_reason"),
            "suppressed_closed_stale_position_count": len(suppressed_closed_stale_positions),
            "suppressed_closed_stale_positions": suppressed_closed_stale_positions,
        },
        "profit_lock": profit_lock,
        "intent": intent,
        "recent_fills": {"updated_at": recent_fills.get("updated_at"), "count": recent_fills.get("count")},
        "symbol_settings": {
            "state_updated_at": symbol_settings_state.get("updated_at") if isinstance(symbol_settings_state, dict) else None,
            "result_updated_at": symbol_settings_result.get("updated_at") if isinstance(symbol_settings_result, dict) else None,
            "summary": symbol_settings_result.get("summary") if isinstance(symbol_settings_result, dict) else {},
            "recent_targets": (symbol_settings_result.get("targets") or [])[:40] if isinstance(symbol_settings_result, dict) else [],
        },
        "position_margin": {
            "updated_at": position_margin_result.get("updated_at") if isinstance(position_margin_result, dict) else None,
            "enabled": position_margin_result.get("enabled") if isinstance(position_margin_result, dict) else None,
            "apply_enabled": position_margin_result.get("apply_enabled") if isinstance(position_margin_result, dict) else None,
            "summary": position_margin_result.get("summary") if isinstance(position_margin_result, dict) else {},
            "positions": (position_margin_result.get("positions") or [])[:40] if isinstance(position_margin_result, dict) else [],
        },
        "chain_latency": {
            "updated_at": chain_latency.get("generated_at") if isinstance(chain_latency, dict) else None,
            "event_count": chain_latency.get("event_count") if isinstance(chain_latency, dict) else 0,
            "chain_count": chain_latency.get("chain_count") if isinstance(chain_latency, dict) else 0,
            "unassigned_event_count": chain_latency.get("unassigned_event_count") if isinstance(chain_latency, dict) else 0,
            "chains": (chain_latency.get("chains") or [])[:20] if isinstance(chain_latency, dict) else [],
            "source_path": chain_latency.get("source_path") if isinstance(chain_latency, dict) else None,
            "age_seconds": file_age_seconds(files["chain_latency_report"]),
            "telemetry_age_seconds": file_age_seconds(files["chain_telemetry"]),
        },
        "order_intents_meta": {
            "loaded_count": len(order_intents),
            "source_path": str(files["order_intents"]),
            "age_seconds": file_age_seconds(files["order_intents"]),
            "omitted_from_snapshot": True,
            "reason": "raw_order_intents_are_large_and_not_used_by_dashboard_rendering",
        },
        "closed_trades_source": {
            **closed_source,
            "file_path": str(files["closed_trades"]),
            "file_age_seconds": file_age_seconds(files["closed_trades"]),
            "loaded_count": len(closed_all),
            "raw_loaded_count": db_cutoff_meta.get("raw_count") if db_closed_rows_raw else file_cutoff_meta.get("raw_count"),
            "trust_filter_enabled": cutoff_enabled,
            "trust_cutoff_utc": closed_cutoff.isoformat() if closed_cutoff else None,
            "hidden_pre_cutoff_count": db_cutoff_meta.get("hidden_pre_cutoff_count") if db_closed_rows_raw else file_cutoff_meta.get("hidden_pre_cutoff_count"),
            "hidden_unknown_time_count": db_cutoff_meta.get("hidden_unknown_time_count") if db_closed_rows_raw else file_cutoff_meta.get("hidden_unknown_time_count"),
            "milestone_count": len(milestone_closed),
            "default_scope": "current",
            "reporting_cohort_id": CURRENT_REPORTING_COHORT_ID,
            "current_count": len(closed_sorted),
            "current_source_cash_count": len(lineage_closed),
            "current_evaluation_excluded_count": len(evaluation_excluded),
            "archived_other_cohort_count": len(closed_all_sorted)-len(lineage_closed),
            "active_source_labels": sorted(ACTIVE_CLOSED_SOURCE_LABELS),
            "source_breakdown": closed_source_breakdown(closed_all_sorted),
        },
        "closed_trades_trust_filter": {
            "enabled": cutoff_enabled,
            "cutoff_utc": closed_cutoff.isoformat() if closed_cutoff else None,
            "reason": cutoff_payload.get("reason"),
            "created_at": cutoff_payload.get("created_at"),
            "source_path": str(TRUSTED_CLOSED_CUTOFF),
            "db": db_cutoff_meta,
            "file": file_cutoff_meta,
            "source_files_preserved": cutoff_payload.get("source_files_preserved") or [],
        },
        "positions": positions,
        "reporting_cohort": {
            "id": CURRENT_REPORTING_COHORT_ID,
            "label": "Yeni motor · CPC successor v1",
            "mode": "DEMO_EVALUATION",
            "execution_authority": "SEE_SUCCESSOR_CONSUMER_STATUS",
            "note": "Temiz strateji örneklemi. Aynı kaynağın teknik/manuel olayları değerlendirme dışı görünümünde; kaynak kapanış toplamı bunları da içerir. Funding ayrı gösterilir.",
            "evaluation": read_json(SUCCESSOR_EVALUATION_POLICY, {}),
            "archive_preserved": True,
            "ui_epoch": load_ui_evaluation_epoch(),
            "ui_epoch_entry_time_not_close_time": True,
            "matching": "EXPLICIT_REPORTING_COHORT_ID_ONLY",
        },
        "open_orders": open_orders,
        "candidates": candidates,
        "rejections": rejections[:250],
        "closed_trades_all": closed_all_sorted[:600],
        "closed_trades": closed_sorted[:600],
        "closed_trades_evaluation_excluded": evaluation_excluded[:128],
        "milestone_closed_trades": milestone_closed[:600],
        "engine_performance": perf_rows,
        "db_read_model": db_read_model,
    }


def live_snapshot_payload(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Transport projection only; accounting/ownership and legacy API stay intact."""
    out = dict(snapshot)
    out['latest_closed_trade'] = next(iter(snapshot.get('closed_trades') or []), None)
    for name in ('closed_trades', 'closed_trades_all', 'closed_trades_evaluation_excluded',
                 'milestone_closed_trades'):
        out.pop(name, None)
    out['db_read_model'] = {k: v for k, v in (snapshot.get('db_read_model') or {}).items()
                            if k != 'closed_trades'}
    out['transport'] = dict(schema='v4_live_transport_v1', history_included=False,
                            history_endpoint='/api/closed-trades', accounting_unchanged=True)
    return out


def closed_page_payload(snapshot: dict[str, Any], args: Any) -> dict[str, Any]:
    """Filter BEFORE paging the existing bounded read window, never mutate history."""
    scope = args.get('scope', 'current')
    scopes = {'current': 'closed_trades', 'current_excluded': 'closed_trades_evaluation_excluded',
              'all': 'closed_trades_all'}
    if scope not in scopes:
        raise ValueError('invalid_scope')
    try:
        offset = int(args.get('offset', 0))
        limit = int(args.get('limit', 50))
    except (TypeError, ValueError):
        raise ValueError('invalid_pagination') from None
    if not 0 <= offset <= 5000 or not 1 <= limit <= 50:
        raise ValueError('invalid_pagination')
    rows = snapshot.get(scopes[scope]) or []
    options = {key: sorted({str(r.get(key)) for r in rows if r.get(key)})
               for key in ('engine', 'side', 'outcome')}
    query = str(args.get('q', '')).strip().upper()[:64]
    selected = [r for r in rows if (not query or query in str(r.get('symbol', '')).upper())
                and all(not args.get(key) or str(r.get(key) or '') == args.get(key)
                        for key in ('engine', 'side', 'outcome'))]
    # Audit details remain in canonical storage; table gets only displayed fields.
    keys = ('id', 'plan_hash', 'symbol', 'source_label', 'engine', 'side', 'status',
            'outcome', 'outcome_display', 'entry_price', 'last_price', 'realized_pnl_usdt',
            'realized_r', 'commission_usdt', 'funding_fee_usdt', 'funding_data_status',
            'net_pnl_usdt', 'net_pnl_basis', 'binance_closed_at', 'closed_at', 'updated_at',
            'v4_synced_at', 'synced_at', 'sync_delay_seconds', 'evaluation_reason',
            'evaluation_eligible', 'operator_intervention', 'funding_reconciliation',
            'post_risk_stabilization')
    page = [{key: row[key] for key in keys if key in row} for row in selected[offset:offset+limit]]
    def exact_total(key):
        values = []
        for row in selected:
            try:
                value = Decimal(str(row[key]))
                if not value.is_finite():
                    return None
                values.append(value)
            except (KeyError, ValueError, TypeError, ArithmeticError):
                return None
        return str(sum(values, Decimal('0')))
    totals = dict(closed_count=len(selected), realized_pnl_usdt=exact_total('realized_pnl_usdt'),
                  commission_usdt=exact_total('commission_usdt'), net_pnl_usdt=exact_total('net_pnl_usdt'),
                  basis='EXCLUDING_SEPARATELY_RECONCILED_FUNDING', scope='FILTERED_BOUNDED_WINDOW',
                  page_independent=True)
    return dict(schema='v4_closed_page_v1', updated_at=snapshot.get('updated_at'),
                scope=scope, rows=page, total=len(selected), available_rows=len(rows),
                offset=offset, limit=limit, has_more=offset+limit < len(selected),
                options=options, source=snapshot.get('closed_trades_source'), totals=totals,
                bounded_window=True, window_limit=128 if scope=='current_excluded' else 600,
                accounting_unchanged=True)


def create_app() -> Flask:
    app = Flask(__name__)
    auth = load_admin_auth()
    app.secret_key = str(auth.get("session_secret") or os.environ.get("EXECUTION_V4_ADMIN_SESSION_SECRET") or os.urandom(32).hex())
    app.config.update(
        SESSION_COOKIE_NAME="v4_admin_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
    )

    @app.before_request
    def bound_read_response_socket() -> None:
        # Sync Gunicorn otherwise blocks in sendall until its 90s worker kill.
        # Bound read-only response I/O, not engine work or admin order POSTs.
        if request.method not in {"GET", "HEAD"}:
            return
        connection = request.environ.get("gunicorn.socket")
        if connection is not None:
            connection.settimeout(8.0)

    @app.get("/")
    def index() -> Response:
        response = app.make_response(render_template("index.html", version=APP_VERSION))
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.after_request
    def compress_operator_reads(response: Response) -> Response:
        # No compression of authenticated admin pages or any order-write response.
        if (request.method == 'GET' and request.path in {'/api/snapshot', '/api/closed-trades'}
                and response.status_code == 200):
            response.vary.add('Accept-Encoding')
            if request.accept_encodings['gzip'] > 0 and not response.headers.get('Content-Encoding'):
                raw = response.get_data()
                if len(raw) >= 1024:
                    response.set_data(gzip.compress(raw, compresslevel=5, mtime=0))
                    response.headers['Content-Encoding'] = 'gzip'
        return response

    @app.get("/admin")
    @require_admin
    def admin() -> str:
        return render_template("admin.html", version=APP_VERSION)

    @app.get("/telemetry")
    def telemetry() -> Response:
        response = app.make_response(render_template("telemetry_paused.html", version=APP_VERSION))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/admin/login")
    def admin_login() -> str:
        return render_template("admin_login.html", version=APP_VERSION, error=None)

    @app.post("/admin/login")
    def admin_login_post():
        auth = load_admin_auth()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        expected_user = str(auth.get("username") or "admin")
        expected_hash = str(auth.get("password_hash") or "")
        if username == expected_user and expected_hash and check_password_hash(expected_hash, password):
            session.clear()
            session["v4_admin_authenticated"] = True
            session["v4_admin_user"] = expected_user
            return redirect(request.args.get("next") or url_for("admin"))
        return render_template("admin_login.html", version=APP_VERSION, error="Kullanici adi veya sifre hatali."), 401

    @app.post("/admin/logout")
    @require_admin
    def admin_logout():
        session.clear()
        return redirect(url_for("admin_login"))

    @app.get("/api/health")
    def health() -> Response:
        return jsonify({"ok": True, "version": APP_VERSION, "root": str(ROOT), "updated_at": utc_now()})

    @app.get("/api/snapshot")
    def snapshot() -> Response:
        payload = build_snapshot()
        response = jsonify(live_snapshot_payload(payload) if request.args.get('view') == 'live' else payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get('/api/closed-trades')
    def closed_trades_page() -> Response:
        try:
            response = jsonify(closed_page_payload(build_snapshot(), request.args))
        except ValueError as error:
            return jsonify(ok=False, error=str(error)), 400
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get("/api/research/overview")
    def research_overview() -> Response:
        response = jsonify(research_overview_payload())
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/cpc/overview")
    def cpc_overview() -> Response:
        response = jsonify(cpc_overview_payload())
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/cpc/successor/overview")
    def successor_overview() -> Response:
        response = jsonify(successor_overview_payload())
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get("/api/cpc/coverage/overview")
    def coverage_overview() -> Response:
        try:
            offset=max(0,int(request.args.get('offset','0')))
            limit=int(request.args['limit']) if 'limit' in request.args else None
        except (ValueError,TypeError):
            return jsonify(error='invalid_coverage_page'),400
        response = jsonify(coverage_overview_payload(offset=offset,limit=limit,
            symbol_filter=request.args.get('symbol','')[:40]))
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get("/api/cpc/explosion")
    def cpc_explosion() -> Response:
        response = jsonify(dict(cpc_explosion_payload(), collection_state="PAUSED"))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/cpc/explosion/targets")
    def cpc_explosion_targets() -> Response:
        response = jsonify(dict(cpc_explosion_target_payload(), collection_state="PAUSED"))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/cpc/explosion/v2")
    def cpc_explosion_v2() -> Response:
        response = jsonify(dict(cpc_explosion_v2_payload(), collection_state="PAUSED"))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/cpc/explosion/v2/experiments")
    def cpc_explosion_v2_experiments() -> Response:
        response = jsonify(dict(cpc_explosion_v2_experiments_payload(), collection_state="PAUSED"))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/telemetry/overview")
    def telemetry_overview() -> Response:
        response = jsonify(telemetry_overview_payload())
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/admin/config")
    @require_admin
    def admin_config() -> Response:
        response = jsonify(build_admin_config())
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/api/admin/config")
    @require_admin
    def admin_config_update() -> Response:
        payload = request.get_json(silent=True) or {}
        try:
            result = update_admin_config(payload)
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        response = jsonify(result)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/api/admin/password")
    @require_admin
    def admin_password_update() -> Response:
        payload = request.get_json(silent=True) or {}
        result = update_admin_password(str(payload.get("current_password") or ""), str(payload.get("new_password") or ""))
        status = 200 if result.get("ok") else 400
        return jsonify(result), status

    @app.post("/api/admin/positions/close")
    @require_admin
    def admin_position_close() -> Response:
        payload = request.get_json(silent=True) or {}
        result = manual_close_position(str(payload.get("symbol") or ""), str(payload.get("reason") or "ui_manual_close"))
        status = 200 if result.get("ok") else 400
        response = jsonify(result)
        response.headers["Cache-Control"] = "no-store"
        return response, status

    @app.get("/api/raw/<name>")
    def raw(name: str) -> Response:
        files = latest_files()
        if name not in files or name in {"order_intents", "closed_trades"}:
            return jsonify({"ok": False, "error": "unknown_raw_file", "name": name}), 404
        return jsonify(read_json(files[name], {}))

    return app


app = create_app()


if __name__ == "__main__":
    host = os.environ.get("UI_HOST", "0.0.0.0")
    port = int(os.environ.get("UI_PORT", "8094"))
    app.run(host=host, port=port)

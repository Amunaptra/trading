"""Manual one-symbol/one-close live proof. No service, V1 ledger or V4 writes."""
from __future__ import annotations

import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import time
import urllib.parse
import urllib.request
import urllib.error

from research_lab.alpha_program_v1.cpc_v4_gateway import build_cpc_v4_gateway
from .causal_structure import HOUR_MS
from .entry_market_join_v2 import join_entry_market
from .public_5m_feed_v2 import bootstrap_receipts, closed_ws_receipt, public_stream_url, _identity
from .run_live_liquidity_probe import _public_depth
from .run_structure_sweep import _atomic_json
from .worker_runtime import WriterLock
from .entry_context_v2 import capture_closed_context as _context


def _now():
    return time.time_ns()//1_000_000


def _bootstrap(symbol, decision, counters):
    requested = _now()
    params = urllib.parse.urlencode({'symbol': symbol, 'interval': '5m',
        'startTime': decision-11*300000-299999, 'limit': 25})
    counters['public_klines_get_attempts'] += 1
    try:
        with urllib.request.urlopen('https://fapi.binance.com/fapi/v1/klines?'+params,
                timeout=8) as response:
            raw = response.read(1000001)
    except urllib.error.URLError as exc:
        # The public-only bootstrap carries no credential. Persist only a
        # classified cause, never raw signed URLs or exception strings.
        reason = type(exc.reason).__name__ if hasattr(exc,'reason') else type(exc).__name__
        raise ValueError('public_rest_bootstrap_'+reason) from exc
    if len(raw) > 1000000:
        raise ValueError('bootstrap_response_bound')
    received = _now()
    return bootstrap_receipts(json.loads(raw), symbol=symbol,
        requested_at_ms=requested, received_at_ms=received)


async def collect_one_close(root, symbol, wait_seconds, max_delay, report, *, connect_factory=None):
    if connect_factory is None:
        from websockets.asyncio.client import connect
        connect_factory=connect
    started = _now()
    decision = (started//HOUR_MS)*HOUR_MS-1
    report.update(symbol=symbol, started_at_ms=started, decision_time=decision,
        context_receipt_cutoff_ms=started, context_clock='ACTUAL_READ_VISIBILITY_NOT_HISTORICAL_RECEIPT_REPLAY')
    structures, barriers = await asyncio.to_thread(_context,root,symbol,decision,started)
    # Connect before REST bootstrap so a close during the GET is not missed.
    report['request_counts']['public_ws_connections'] += 1
    report['public_stream_url']=public_stream_url(symbol)
    async with connect_factory(report['public_stream_url'],
            open_timeout=8, ping_interval=20, ping_timeout=20, max_size=65536,
            max_queue=16, close_timeout=2) as socket:
        # Match shared-Public's explicit subscription protocol; a TCP/WS
        # handshake alone is not proof that the requested stream is active.
        await socket.send(json.dumps({'method':'SUBSCRIBE',
            'params':[symbol.lower()+'@kline_5m'],'id':1}))
        report['subscription_acknowledged']=False
        report['market_frames_received']=0
        report['idle_intervals']=0
        receipts = await asyncio.to_thread(_bootstrap,symbol,decision,report['request_counts'])
        report['bootstrap_receipt_count'] = len(receipts)
        expires = asyncio.get_running_loop().time()+wait_seconds
        for _ in range(1600):
            remaining = expires-asyncio.get_running_loop().time()
            if remaining <= 0:
                raise ValueError('closed_5m_wait_timeout')
            try:
                raw = await asyncio.wait_for(socket.recv(),timeout=min(remaining,10))
            except asyncio.TimeoutError as exc:
                if report['market_frames_received']:
                    # A sparse intrabar interval is not a missing closed bar.
                    # The close-age/deadline contract still forbids late entry.
                    report['idle_intervals']+=1
                    continue
                raise ValueError('public_kline_stream_no_frames_10s') from exc
            message=json.loads(raw)
            report['ws_frames_received'] += 1
            if isinstance(message,dict) and message.get('id') == 1:
                if message.get('result','MISSING') is not None:
                    raise ValueError('public_kline_subscription_rejected')
                report['subscription_acknowledged']=True
                continue
            row = closed_ws_receipt(message,symbol=symbol,received_at_ms=_now())
            report['market_frames_received']+=1
            if row is not None:
                if not report['subscription_acknowledged']:
                    raise ValueError('public_kline_subscription_ack_missing')
                receipts.append(row)
                report['live_closed_receipt'] = row
                break
        else:
            raise ValueError('ws_frame_resource_bound')
    report['source_receipts'] = receipts
    report['structures'] = structures
    # Reuse existing Demo read-only commission and Public bounded depth.
    settings = json.loads((root/'execution_layer_v4/config/settings.json').read_text())
    gateway = build_cpc_v4_gateway(settings)
    def capture_market():
        with ThreadPoolExecutor(max_workers=2) as pool:
            report['request_counts']['demo_commission_read_calls'] += 1
            fee = pool.submit(gateway.capture_execution_commission,symbol)
            report['request_counts']['public_depth_get_attempts'] += 1
            book = pool.submit(_public_depth,symbol)
            commission = fee.result()
            quote,depth = book.result()
            return quote,depth,commission
    quote,depth,commission = await asyncio.to_thread(capture_market)
    at = _now()
    report['raw_market_receipts'] = {'quote':quote,'depth':depth,'commission':commission}
    policy = json.loads((root/'research_lab/config/cpc_successor_entry_window_v2.json').read_text())
    report['policy_sha256'] = hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest()
    report['joins'] = {side:join_entry_market(structure=structures[side],receipts=receipts,
        barriers=barriers[side],policy=policy,quote=quote,depth=depth,commission=commission,
        as_of_ms=at,max_close_delay_ms=max_delay,notional_usdt=100.0) for side in structures}
    # Functional source proof is distinct from a natural pattern or accepted entry.
    report['status'] = 'SOURCE_AND_MARKET_CAPTURED' if all(
        row['status'] != 'UNAVAILABLE' for row in report['joins'].values()) else 'UNAVAILABLE'
    report['completed_at_ms'] = at
    report['diagnostic_notional_usdt'] = 100.0
    return report


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--symbol',required=True)
    parser.add_argument('--max-wait-seconds',type=int,required=True)
    parser.add_argument('--max-close-delay-ms',type=int,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    _identity(args.symbol)
    if not 1 <= args.max_wait_seconds <= 330 or not 1 <= args.max_close_delay_ms <= 30000:
        raise ValueError('probe_resource_budget_invalid')
    root=args.root.resolve()
    output=args.output.resolve()
    runtime=(root/'research_lab/runtime').resolve()
    if output.parent != runtime or not output.name.startswith('cpc_successor_entry_market_probe_v2_'):
        raise ValueError('probe_output_must_be_dated_dedicated_runtime_file')
    report={'schema_version':'CPCSuccessorEntryMarketLiveProbeV2',
        'runtime_authority':'NONE','execution_authority':'NONE','eligible_for_execution':False,
        'economic_validation':False,'cohort':'MANUAL_SOURCE_PROOF_NOT_V1_FORWARD_COHORT',
        'exchange_writes':0,'max_close_delay_ms':args.max_close_delay_ms,
        'request_counts':{'public_klines_get_attempts':0,'public_depth_get_attempts':0,
            'demo_commission_read_calls':0,'public_ws_connections':0},'ws_frames_received':0}
    # Separate lock: never contends with the live V1 capture writer.
    with WriterLock(runtime/'cpc_successor_entry_market_probe_v2.lock'):
        if output.exists():
            raise ValueError('probe_output_already_exists')
        try:
            asyncio.run(collect_one_close(root,args.symbol,args.max_wait_seconds,
                args.max_close_delay_ms,report))
        except Exception as exc:
            report.update(status='UNAVAILABLE',error_type=type(exc).__name__,
                completed_at_ms=_now())
            if isinstance(exc, ValueError) and str(exc).replace('_','').isalnum():
                report['error_code']=str(exc)
        _atomic_json(output,report)
    print(json.dumps({k:report.get(k) for k in ('status','error_type','error_code',
        'symbol','completed_at_ms','request_counts','exchange_writes')},sort_keys=True),flush=True)
    return 0 if report['status']=='SOURCE_AND_MARKET_CAPTURED' else 1


if __name__=='__main__':
    raise SystemExit(main())

"""Isolated 12-symbol Public closed-5m pilot. No fee/depth/order capabilities.

Reader/core are single-event-loop owned; context and cold audit IO run off the
WS path. No V1 shortlist, historical JSONL decision input or private mounts.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
from collections import Counter, OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import gzip
import json
import logging
import math
from pathlib import Path
try:
    import resource
except ImportError:  # Functional Windows tests; deployment is Linux.
    resource = None
import signal
import time
import urllib.error
import urllib.parse
import urllib.request

from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
from research_lab.alpha_program_v1.liquidation_stabilization_forward_capture import DailyHashChainWriter
from .entry_admission_v2 import AdmissionBounds, ClosedBarAdmission, evaluate_closed_work
from .entry_context_v2 import capture_closed_context
from .public_5m_feed_v2 import bootstrap_receipts, closed_ws_receipt, public_stream_url
from .run_structure_sweep import _atomic_json
from .worker_runtime import WriterLock

HOUR = 3600000
FIVE = 300000
LOG = logging.getLogger('entry-feed-v2')


def now_ms():
    return time.time_ns()//1000000


def encode_barrier_archive(barriers):
    raw=json.dumps(barriers,sort_keys=True,allow_nan=False).encode()
    if len(raw)>2000000:raise ValueError('feed_context_archive_resource_bound')
    return dict(barriers_sha256=hashlib.sha256(raw).hexdigest(),
        barriers_gzip_base64=base64.b64encode(gzip.compress(raw,mtime=0)).decode(),
        barrier_counts={side:len(rows) for side,rows in barriers.items()},
        archive_role='COLD_REPLAY_ONLY_NEVER_HOT_DECISION_INPUT')


def validate_policy(policy):
    if policy.get('schema_version') != 'CPCSuccessorEntryFeedPilotPolicyV2' or any(
            policy.get(key) != 'NONE' for key in ('runtime_authority','execution_authority')):
        raise ValueError('feed_policy_authority_or_schema_invalid')
    if any(policy.get(key) is not False for key in (
            'eligible_for_execution','orders_enabled')):
        raise ValueError('feed_policy_capability_invalid')
    if type(policy.get('market_reads_enabled')) is not bool:raise ValueError('feed_market_capability_invalid')
    if type(policy.get('pilot_symbols')) is not int or not 1 <= policy['pilot_symbols'] <= 12:
        raise ValueError('feed_pilot_symbol_bound')
    if policy.get('selection') != 'BTC_ETH_PLUS_LEXICOGRAPHIC_QUANTILES_NOT_V1_SHORTLIST':
        raise ValueError('feed_selection_invalid')
    bounds = {'max_close_delay_ms':(1,30000),'rest_request_interval_seconds':(5.1,60),
        'rest_requests_per_rolling_minute':(1,12),'host_weight_headroom_fraction':(.1,.7),
        'context_retry_seconds':(5,60),'publish_seconds':(2,30),'ws_idle_seconds':(10,60),
        'max_audit_queue':(12,128),'max_audit_file_bytes':(1048576,67108864)}
    for key,(low,high) in bounds.items():
        value=policy.get(key)
        if type(value) not in (int,float) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError('feed_policy_resource_bound_'+key)
    for key in ('max_close_delay_ms','max_audit_queue','max_audit_file_bytes','rest_requests_per_rolling_minute'):
        if type(policy[key]) is not int:raise ValueError('feed_policy_integer_'+key)


def select_pilot(universe, count, at):
    if universe.get('schema_version') != 'SharedPublicUniverseV1' or universe.get('market_environment') != 'binance_usdm_public':
        raise ValueError('feed_universe_schema_environment_invalid')
    receipt=universe.get('received_at_ms')
    if type(receipt) is not int or not 0 <= at-receipt <= 86400000:
        raise ValueError('feed_universe_receipt_stale_or_future')
    names=universe.get('symbols')
    if not isinstance(names,list) or not count <= len(names) <= 600 or names != sorted(set(names)):
        raise ValueError('feed_universe_bound_or_duplicate')
    # Symbol validator and hard bound are reused without importing V1 selection.
    ClosedBarAdmission(names,AdmissionBounds())
    chosen=[name for name in ('BTCUSDT','ETHUSDT') if name in names][:count]
    rest=[name for name in names if name not in chosen]
    needed=count-len(chosen)
    if needed:
        chosen += [rest[min(len(rest)-1,int(i*len(rest)/needed))] for i in range(needed)]
    limits=[row['limit'] for row in universe.get('raw_payload',{}).get('rateLimits',[])
        if row.get('rateLimitType')=='REQUEST_WEIGHT' and row.get('interval')=='MINUTE'
        and row.get('intervalNum')==1 and type(row.get('limit')) is int and row['limit']>0]
    if len(limits)!=1:raise ValueError('feed_host_weight_limit_unknown')
    return tuple(sorted(chosen)),limits[0]


class PublicBackoff(ValueError):
    def __init__(self,code,seconds):
        super().__init__(code)
        self.seconds=max(1,min(86400,float(seconds))) if math.isfinite(float(seconds)) else 60


def capture_history(symbol):
    """One fixed-host public GET, limit25 (no private URL or generic transport)."""
    requested=now_ms()
    params=urllib.parse.urlencode({'symbol':symbol,'interval':'5m','limit':25})
    try:
        with urllib.request.urlopen('https://fapi.binance.com/fapi/v1/klines?'+params,timeout=8) as response:
            raw=response.read(1000001)
            weight=response.headers.get('X-MBX-USED-WEIGHT-1M')
    except urllib.error.HTTPError as exc:
        if exc.code in (418,429):
            try:delay=float(exc.headers.get('Retry-After','60'))
            except (ValueError,TypeError):delay=60
            raise PublicBackoff('public_http_'+str(exc.code),delay) from exc
        raise ValueError('public_http_'+str(exc.code)) from exc
    except urllib.error.URLError as exc:
        raise ValueError('public_history_'+type(exc.reason).__name__) from exc
    if len(raw)>1000000:raise ValueError('feed_history_response_bound')
    received=now_ms()
    if weight is None or not weight.isdigit():raise PublicBackoff('public_host_weight_header_unknown',60)
    return dict(receipts=bootstrap_receipts(json.loads(raw),symbol=symbol,
        requested_at_ms=requested,received_at_ms=received),host_weight_used=int(weight),
        requested_at_ms=requested,received_at_ms=received)


class EntryFeedPilot:
    def __init__(self,root,policy,entry_policy,symbols,weight_limit,*,clock=now_ms,
                 context_reader=capture_closed_context,history_reader=capture_history,connect_factory=None,
                 market_policy=None,market_capture=None):
        validate_policy(policy)
        if (entry_policy.get('schema_version') != 'CPCSuccessorEntryWindowPolicyV2'
            or any(entry_policy.get(key) != 'NONE' for key in ('runtime_authority','execution_authority'))
            or entry_policy.get('eligible_for_execution') is not False):
            raise ValueError('feed_entry_policy_authority_or_schema_invalid')
        self.root=Path(root);self.policy=policy;self.entry_policy=entry_policy
        self.symbols=tuple(symbols)
        if len(self.symbols)!=policy['pilot_symbols']:raise ValueError('feed_pilot_membership_mismatch')
        self.clock=clock;self.context_reader=context_reader;self.history_reader=history_reader
        self.connect_factory=connect_factory;self.weight_limit=weight_limit
        self.core=ClosedBarAdmission(symbols,AdmissionBounds(max_symbols=12,
            max_close_delay_ms=policy['max_close_delay_ms']))
        self.started=self.clock();self.counts=Counter();self.stop=asyncio.Event()
        self.contexts={};self.context_errors={};self.context_retry_at={}
        self.repairs=OrderedDict((symbol,'STARTUP_HISTORY') for symbol in self.symbols)
        self.seeded=set();self.last_frames={};self.last_closes={};self.last_results={}
        self.connected=False;self.acked=False;self.connected_at=None
        self.last_error=None;self.rest_error=None;self.weight_used=None
        self.request_starts=deque(maxlen=12);self.rest_retry_until=0.;self.rest_next=0.
        self.audit_queue=asyncio.Queue(maxsize=policy['max_audit_queue'])
        self.runtime=self.root/'research_lab/runtime/entry_v2_pilot'
        self.lake=self.root/'data_lake/cpc_successor/entry_v2_pilot'
        self.writer=DailyHashChainWriter(self.lake,'events.jsonl')
        self.policy_hash=hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest()
        self.entry_policy_hash=hashlib.sha256(json.dumps(entry_policy,sort_keys=True).encode()).hexdigest()
        self.market=None
        if policy['market_reads_enabled']:
            if market_policy is None or market_capture is None:raise ValueError('feed_market_owner_required')
            from .entry_market_scheduler_v2 import MarketScheduler
            self.market=MarketScheduler(market_policy,entry_policy,symbols=self.symbols,weight_limit=weight_limit,
                headroom_fraction=policy['host_weight_headroom_fraction'],capture=market_capture,
                clock=self.clock,audit=self.audit,source_budget=self.shared_budget_available,
                max_delay_ms=policy['max_close_delay_ms'])

    def audit(self,kind,**data):
        row=dict(schema_version='CPCSuccessorEntryFeedAuditV2',kind=kind,recorded_at_ms=self.clock(),
            runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
            policy_sha256=self.policy_hash,entry_policy_sha256=self.entry_policy_hash,**data)
        try:self.audit_queue.put_nowait(row)
        except asyncio.QueueFull:raise RuntimeError('feed_audit_backpressure_stop')

    def shared_budget_available(self):
        try:
            path=self.root/'research_lab/runtime/shared_public_capture_status.json'
            if path.stat().st_size>65536:return False
            row=json.loads(path.read_text())
            return (row.get('schema_version')=='SharedPublicCaptureStatusV1'
                and row.get('source_environment')=='binance_usdm_public'
                and row.get('health_state')=='HEALTHY'
                and 0 <= self.clock()-row['generated_at_ms'] <= 15000
                and row['bounds']['shared_backoff_remaining_seconds']==0
                and row['websocket']['queued_repairs']==0)
        except (OSError,ValueError,KeyError,TypeError):return False

    def process_closed(self,row):
        at=self.clock();symbol=row['symbol']
        outcome=self.core.ingest(row,as_of_ms=at)
        self.last_closes[symbol]=max(self.last_closes.get(symbol,0),row['close_time'])
        self.counts['closed_events']+=1
        self.audit('LIVE_CLOSED_RECEIPT',receipt=row,admission=outcome)
        if outcome['status']=='UNAVAILABLE':self.repairs[symbol]='CONFLICT_OR_GAP'
        for work in self.core.take_batch(as_of_ms=self.clock()):
            symbol=work['symbol']
            if work['status']!='CLOSED_BAR_WORK_READY':
                result={'source':work}
                self.repairs[symbol]='SOURCE_UNAVAILABLE'
            else:
                context=self.contexts.get((symbol,work['decision_time']))
                structures,barriers=context if context else ({},{})
                try:
                    result=evaluate_closed_work(work,structures=structures,barriers=barriers,
                        policy=self.entry_policy,as_of_ms=self.clock(),
                        max_close_delay_ms=self.policy['max_close_delay_ms'])
                except ValueError as exc:
                    result={'source':dict(status='UNAVAILABLE',reason_codes=[str(exc)])}
                self.counts['closed_work_evaluated']+=1
            admission=self.market.enqueue(work,structures,barriers,result) if (
                self.market and work['status']=='CLOSED_BAR_WORK_READY') else 'MARKET_OWNER_DISABLED_OR_SOURCE_UNAVAILABLE'
            self.last_results[symbol]=dict(close_time=work['close_time'],evaluated_at_ms=self.clock(),
                results=result,market_admission=admission)
            self.audit('PATTERN_EVALUATION',symbol=symbol,**self.last_results[symbol])
            for side in ('long','short'):
                status=result.get(side,{}).get('status')
                if status:self.counts[side+'_'+status]+=1

    async def contexts_loop(self):
        while not self.stop.is_set():
            at=self.clock();decision=(at//HOUR)*HOUR-1
            self.contexts={key:value for key,value in self.contexts.items() if key[1]>=decision-HOUR}
            for symbol in self.symbols:
                key=(symbol,decision)
                if key in self.contexts or self.context_retry_at.get(symbol,0)>self.clock():continue
                cutoff=self.clock()
                try:
                    value=await asyncio.to_thread(self.context_reader,self.root,symbol,decision,cutoff)
                    archive=await asyncio.to_thread(encode_barrier_archive,value[1])
                    self.audit('CONTEXT_FROZEN',symbol=symbol,decision_time=decision,
                        receipt_cutoff_ms=cutoff,structures=value[0],**archive)
                    self.contexts[key]=value;self.context_errors.pop(symbol,None)
                    self.counts['contexts_captured']+=1
                except (ValueError,OSError) as exc:
                    self.context_errors[symbol]=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
                    self.context_retry_at[symbol]=self.clock()+int(self.policy['context_retry_seconds']*1000)
            await self.pause(1)

    async def history_loop(self):
        while not self.stop.is_set():
            mono=time.monotonic()
            while self.request_starts and mono-self.request_starts[0]>=60:self.request_starts.popleft()
            if (not self.repairs or mono<max(self.rest_next,self.rest_retry_until)
                or len(self.request_starts)>=self.policy['rest_requests_per_rolling_minute']
                or not self.shared_budget_available()):
                await self.pause(.25);continue
            symbol,reason=self.repairs.popitem(last=False)
            self.request_starts.append(mono);self.rest_next=mono+self.policy['rest_request_interval_seconds']
            self.counts['public_history_get_attempts']+=1
            try:
                observation=await asyncio.to_thread(self.history_reader,symbol)
                self.weight_used=observation['host_weight_used']
                if self.weight_used>=self.weight_limit*self.policy['host_weight_headroom_fraction']:
                    self.rest_retry_until=time.monotonic()+60
                    self.rest_error='host_weight_headroom_low'
                else:self.rest_error=None
                self.audit('REST_HISTORY_OBSERVATION',symbol=symbol,reason=reason,**observation)
                self.core.seed(symbol,observation['receipts'],as_of_ms=self.clock())
                self.seeded.add(symbol)
            except (ValueError,OSError) as exc:
                self.rest_error=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
                self.rest_retry_until=time.monotonic()+(exc.seconds if isinstance(exc,PublicBackoff) else 60)
                self.repairs[symbol]=reason
                self.audit('HISTORY_UNAVAILABLE',symbol=symbol,error_code=self.rest_error)
            await self.pause(.05)

    async def websocket_loop(self):
        factory=self.connect_factory
        if factory is None:
            from websockets.asyncio.client import connect
            factory=connect
        delay=1
        while not self.stop.is_set():
            try:
                self.counts['ws_connection_attempts']+=1
                async with factory(public_stream_url(self.symbols[0]),open_timeout=8,close_timeout=2,
                    ping_interval=20,ping_timeout=20,max_size=65536,max_queue=16) as socket:
                    self.connected=True;self.acked=False;self.connected_at=self.clock()
                    await socket.send(json.dumps({'method':'SUBSCRIBE',
                        'params':[symbol.lower()+'@kline_5m' for symbol in self.symbols],'id':1}))
                    ack_deadline=time.monotonic()+10
                    self.audit('CONNECTION_OPENED',symbols=self.symbols)
                    while not self.stop.is_set():
                        timeout=self.policy['ws_idle_seconds'] if self.acked else max(.01,ack_deadline-time.monotonic())
                        raw=await asyncio.wait_for(socket.recv(),timeout=timeout)
                        self.counts['ws_frames']+=1
                        message=json.loads(raw)
                        if not isinstance(message,dict):raise ValueError('feed_ws_payload_not_object')
                        if message.get('id')==1:
                            if message.get('result','MISSING') is not None or 'code' in message:
                                raise ValueError('feed_subscription_rejected')
                            self.acked=True;self.last_error=None
                            self.audit('SUBSCRIPTION_ACK');continue
                        data=message.get('data',message);symbol=data.get('s')
                        if symbol not in self.symbols:raise ValueError('feed_ws_symbol_outside_pilot')
                        row=closed_ws_receipt(message,symbol=symbol,received_at_ms=self.clock())
                        if not self.acked and time.monotonic()>ack_deadline:raise ValueError('feed_ack_timeout')
                        self.last_frames[symbol]=self.clock()
                        if row:
                            if not self.acked:raise ValueError('feed_close_before_ack')
                            self.process_closed(row)
                            delay=1
            except asyncio.CancelledError:raise
            except (ValueError,OSError,asyncio.TimeoutError) as exc:
                self.connected=False;self.acked=False
                self.last_error=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
                self.counts['ws_reconnects']+=1
                self.audit('CONNECTION_LOST',error_code=self.last_error)
                await self.pause(delay);delay=min(60,delay*2)
            except Exception as exc:
                # Transport-specific disconnect classes, not credential strings.
                if isinstance(exc,RuntimeError):raise
                self.connected=False;self.acked=False
                self.last_error=type(exc).__name__;self.counts['ws_reconnects']+=1
                self.audit('CONNECTION_LOST',error_code=self.last_error)
                await self.pause(delay);delay=min(60,delay*2)
            finally:self.connected=False;self.acked=False

    def snapshot(self):
        at=self.clock();latest=((at+1)//FIVE)*FIVE-1;decision=(at//HOUR)*HOUR-1
        missing=[symbol for symbol in self.symbols if self.last_closes.get(symbol)!=latest]
        missing_context=[symbol for symbol in self.symbols if (symbol,decision) not in self.contexts]
        stale_frames=[symbol for symbol in self.symbols if at-self.last_frames.get(symbol,0)>30000]
        reasons=[]
        if not self.connected or not self.acked:reasons.append('connection_not_confirmed')
        if len(self.seeded)!=len(self.symbols) or self.repairs:reasons.append('history_warming_or_repair')
        if missing_context:reasons.append('context_warming_or_unavailable')
        if missing:reasons.append('current_closed_event_not_observed_for_all_symbols')
        # Illiquid symbols may emit no forming updates between actual closes.
        # Current validated closed coverage is required; forming age is reported
        # separately, never mistaken for closed-feed loss. Global socket idle
        # and missing/current-close checks still detect actual transport loss.
        if self.core.snapshot()['conflicted_symbols']:reasons.append('conflicting_source_quarantined')
        if self.rest_error:reasons.append(self.rest_error)
        # Never equate forming frames or bootstrap with complete closed coverage.
        health='HEALTHY_SOURCE' if not reasons else ('WARMING' if not self.last_closes else 'DEGRADED')
        return dict(schema_version='CPCSuccessorEntryFeedPilotStatusV2',generated_at_ms=at,
            started_at_ms=self.started,health_state=health,health_reasons=reasons,
            runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
            orders_enabled=False,market_reads_enabled=self.market is not None,economic_validation=False,
            market_scheduler=self.market.snapshot() if self.market else None,
            pilot_symbols=self.symbols,policy_sha256=self.policy_hash,
            entry_policy_sha256=self.entry_policy_hash,connected=self.connected,
            subscription_acknowledged=self.acked,counters=dict(self.counts),
            transport_installed=True,transport_scope='TWELVE_SYMBOL_PUBLIC_CLOSED_5M_PILOT',
            admission=dict(self.core.snapshot(),transport_installed=True,core_is_pure_no_io=True),
            history_seeded_count=len(self.seeded),missing_current_closed_symbols=missing,
            missing_context_symbols=missing_context,stale_frame_symbols=stale_frames,
            forming_frame_age_role='INFORMATIONAL_WHEN_CURRENT_CLOSED_COVERAGE_CONFIRMED',
            latest_results=self.last_results,last_close_time_by_symbol=self.last_closes,
            context_errors=self.context_errors,rest_error=self.rest_error,last_ws_error=self.last_error,
            pending_history_repairs=dict(self.repairs),audit_queue_size=self.audit_queue.qsize(),
            observed_host_weight=self.weight_used,host_weight_limit=self.weight_limit,
            host_budget_scope='OBSERVED_IP_WEIGHT_NOT_RESERVATION_OF_OTHER_PROCESS_BUDGET',
            peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if resource else None,
            exchange_writes=0,private_exchange_requests=(self.market.counts['demo_commission_get_attempts']
                if self.market else 0))

    async def audit_loop(self):
        while True:
            row=await self.audit_queue.get()
            day=datetime.fromtimestamp(row['recorded_at_ms']/1000,timezone.utc).date().isoformat()
            path=self.lake/('date='+day)/'events.jsonl'
            encoded_size=len(json.dumps(row,sort_keys=True).encode())+256
            if (path.stat().st_size if path.exists() else 0)+encoded_size>self.policy['max_audit_file_bytes']:
                raise RuntimeError('feed_daily_audit_budget_stop')
            await asyncio.to_thread(self.writer.append,row,row['recorded_at_ms'])
            self.counts['audit_rows_written']+=1
            self.audit_queue.task_done()

    async def publish_loop(self):
        while not self.stop.is_set():
            await asyncio.to_thread(_atomic_json,self.runtime/'status.json',self.snapshot())
            await self.pause(self.policy['publish_seconds'])

    async def pause(self,seconds):
        try:await asyncio.wait_for(self.stop.wait(),timeout=seconds)
        except asyncio.TimeoutError:pass

    async def run(self):
        tasks=[asyncio.create_task(fn()) for fn in (self.audit_loop,self.contexts_loop,
            self.history_loop,self.websocket_loop,self.publish_loop)]
        if self.market:
            tasks += [asyncio.create_task(self.market.loop(self.stop)) for _ in range(self.market.policy['max_inflight'])]
        self.audit('PILOT_STARTED',symbols=self.symbols,policy=self.policy,
            entry_policy=self.entry_policy,market_policy=self.market.policy if self.market else None,
            capabilities='PUBLIC_SOURCE_AND_BOUNDED_READONLY_MARKET_JOIN_NO_ORDERS' if self.market
                else 'PUBLIC_SOURCE_PATTERN_ONLY_NO_MARKET_JOIN_NO_ORDERS')
        stopper=asyncio.create_task(self.stop.wait())
        try:
            done,_=await asyncio.wait([*tasks,stopper],return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                if task is not stopper:task.result();raise RuntimeError('feed_task_stopped_unexpectedly')
        finally:
            self.stop.set()
            for task in tasks[1:]:task.cancel()
            await asyncio.gather(*tasks[1:],return_exceptions=True)
            if not tasks[0].done():
                try:await asyncio.wait_for(self.audit_queue.join(),timeout=3)
                except asyncio.TimeoutError:pass
            for task in [*tasks,stopper]:task.cancel()
            await asyncio.gather(*tasks,stopper,return_exceptions=True)
            snapshot=self.snapshot();snapshot.update(health_state='STOPPED',connected=False,
                subscription_acknowledged=False,unflushed_audit_rows=self.audit_queue.qsize())
            await asyncio.to_thread(_atomic_json,self.runtime/'status.json',snapshot)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    args=parser.parse_args();root=args.root.resolve()
    config=root/'research_lab/config'
    policy=json.loads((config/'cpc_successor_entry_feed_pilot_v2.json').read_text())
    validate_policy(policy)
    with SharedPublicStore(root,readonly=True) as store:universe=store.state_get('public_universe')
    symbols,limit=select_pilot(universe,policy['pilot_symbols'],now_ms())
    entry_policy=json.loads((config/'cpc_successor_entry_window_v2.json').read_text())
    market_policy=market_capture=None
    if policy['market_reads_enabled']:
        from .entry_market_capture_v2 import ReadOnlyMarketCapture
        market_policy=json.loads((config/'cpc_successor_market_scheduler_v2.json').read_text())
        market_capture=ReadOnlyMarketCapture.from_root(root)
    worker=EntryFeedPilot(root,policy,entry_policy,symbols,limit,
        market_policy=market_policy,market_capture=market_capture)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    LOG.info('starting no-order Public5m pilot symbols=%s',','.join(symbols))
    async def run():
        loop=asyncio.get_running_loop()
        loop.set_default_executor(ThreadPoolExecutor(max_workers=4 if worker.market else 2,thread_name_prefix='entry-pilot-io'))
        for sig in (signal.SIGTERM,signal.SIGINT):loop.add_signal_handler(sig,worker.stop.set)
        await worker.run()
    with WriterLock(root/'research_lab/runtime/entry_v2_pilot/writer.lock'):
        asyncio.run(run())


if __name__=='__main__':main()

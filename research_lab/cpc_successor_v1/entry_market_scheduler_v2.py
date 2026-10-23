"""Event-loop-owned bounded market join; no V1 gates, retries or orders."""
import asyncio
from collections import Counter, OrderedDict, deque
from copy import deepcopy
import hashlib
import json
import math
import time

from .entry_market_join_v2 import join_entry_market
from .entry_market_capture_v2 import MarketReadFailure

def validate_market_policy(policy):
    full = policy.get('schema_version') == 'CPCSuccessorMarketSchedulerPolicyV2FullUniverse'
    capacity64 = policy.get('schema_version') == 'CPCSuccessorMarketSchedulerPolicyV2Capacity64'
    if (policy.get('schema_version') not in ('CPCSuccessorMarketSchedulerPolicyV2', 'CPCSuccessorMarketSchedulerPolicyV2Capacity64', 'CPCSuccessorMarketSchedulerPolicyV2FullUniverse')
        or any(policy.get(k)!='NONE' for k in ('runtime_authority','execution_authority'))
        or policy.get('eligible_for_execution') is not False or policy.get('orders_enabled') is not False):
        raise ValueError('market_policy_authority_invalid')
    bounds = ([('max_inflight',4,4),('max_pending',1024,1024),('max_captures_per_minute',64,64)] if full else
              [('max_inflight',4,4),('max_pending',64,64),('max_captures_per_minute',16,16)] if capacity64 else
              [('max_inflight',1,2),('max_pending',1,12),('max_captures_per_minute',1,6)])
    for key,low,high in bounds:
        if type(policy.get(key)) is not int or not low<=policy[key]<=high:raise ValueError('market_policy_bound_'+key)
    value=policy.get('diagnostic_notional_usdt')
    if type(value) not in (int,float) or not math.isfinite(value) or not 0<value<=100:
        raise ValueError('market_diagnostic_notional_bound')

class MarketScheduler:
    def __init__(self,policy,entry_policy,*,symbols,weight_limit,headroom_fraction,
                 capture,clock,audit,source_budget,max_delay_ms,monotonic=time.monotonic):
        validate_market_policy(policy)
        self.policy=policy;self.entry_policy=entry_policy;self.capture=capture;self.clock=clock
        self.audit=audit;self.source_budget=source_budget;self.max_delay_ms=max_delay_ms;self.monotonic=monotonic
        self.pending=OrderedDict();self.seen={};self.latest={};self.counts=Counter();self.inflight=0
        self.starts=deque(maxlen=6);self.backoff_until=0
        self.symbols=frozenset(symbols)
        if not 1<=len(self.symbols)<=12:raise ValueError('market_symbol_bound')
        self.weight_ceiling=weight_limit*headroom_fraction
        self.policy_hash=hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest()
    def enqueue(self,work,structures,barriers,results):
        if work.get('symbol') not in self.symbols:raise ValueError('market_symbol_outside_pilot')
        sides=[side for side in ('long','short') if results.get(side,{}).get('status')=='ENTRY_WINDOW_OBSERVED'
            and results[side].get('pattern_observed') is True]
        if not sides:return 'NO_STRUCTURALLY_ADMISSIBLE_WINDOW'
        symbol=work['symbol'];end=work['close_time']
        if self.seen.get(symbol,0)>=end:return 'DUPLICATE_OR_OLDER_CLOSE'
        if not 0<=self.clock()-end<=self.max_delay_ms:return 'STALE_BEFORE_MARKET_QUEUE'
        if symbol not in self.pending and len(self.pending)>=self.policy['max_pending']:return 'MARKET_QUEUE_RESOURCE_BOUND'
        if symbol in self.pending:self.finish(self.pending[symbol],status='SUPERSEDED',reasons=['newer_current_close'])
        self.seen[symbol]=end
        job=deepcopy(dict(symbol=symbol,close_time=end,sides=sides,receipts=work['receipts'],
            structures={side:structures[side] for side in sides},barriers={side:barriers[side] for side in sides}))
        job['job_id']=hashlib.sha256(json.dumps([symbol,end,work['source']['source_evidence_id'],
            self.policy_hash],sort_keys=True).encode()).hexdigest()
        self.pending[symbol]=job;self.counts['queued']+=1
        self.audit('MARKET_JOB_QUEUED',job=job,market_policy_sha256=self.policy_hash)
        return 'QUEUED'
    def finish(self,job,*,status,reasons,**extra):
        row=dict(symbol=job['symbol'],close_time=job['close_time'],job_id=job['job_id'],
            status=status,reason_codes=reasons,completed_at_ms=self.clock(),runtime_authority='NONE',
            execution_authority='NONE',eligible_for_execution=False,diagnostic_notional_usdt=self.policy['diagnostic_notional_usdt'],
            market_policy_sha256=self.policy_hash,**extra)
        self.latest[job['symbol']]=row;self.counts[status]+=1
        self.audit('MARKET_JOB_RESULT',result=row)
    async def consume_one(self):
        at=self.clock()
        for symbol,job in list(self.pending.items()):
            if not 0<=at-job['close_time']<=self.max_delay_ms:
                self.pending.pop(symbol);self.finish(job,status='UNAVAILABLE',reasons=['original_close_deadline_expired'])
        mono=self.monotonic()
        while self.starts and mono-self.starts[0]>=60:self.starts.popleft()
        if (not self.pending or self.inflight>=self.policy['max_inflight'] or mono<self.backoff_until
            or len(self.starts)>=self.policy['max_captures_per_minute'] or not self.source_budget()):return False
        _,job=self.pending.popitem(last=False);self.starts.append(mono);self.inflight+=1
        self.counts['capture_pairs_started']+=1
        try:
            market=await asyncio.to_thread(self.capture,job['symbol'])
            counts=market.get('request_counts',{})
            for key in ('public_depth_get_attempts','demo_commission_get_attempts'):self.counts[key]+=counts.get(key,0)
            if any(counts.get(key,0)>=self.weight_ceiling for key in ('public_host_weight_used','demo_host_weight_used')):
                self.backoff_until=self.monotonic()+60
            at=self.clock()
            if not 0<=at-job['close_time']<=self.max_delay_ms:
                self.finish(job,status='UNAVAILABLE',reasons=['original_close_deadline_expired_after_capture'],market=market)
                return True
            joins={side:join_entry_market(structure=job['structures'][side],receipts=job['receipts'],
                barriers=job['barriers'][side],policy=self.entry_policy,quote=market['quote'],depth=market['depth'],
                commission=market['commission'],as_of_ms=at,max_close_delay_ms=self.max_delay_ms,
                notional_usdt=self.policy['diagnostic_notional_usdt']) for side in job['sides']}
            for side,result in joins.items():self.counts[side+'_'+result['status']]+=1
            self.finish(job,status='CURRENT_MARKET_EVALUATED',reasons=['current_market_join_completed'],
                market=market,joins=joins,close_to_join_ms=at-job['close_time'])
        except asyncio.CancelledError:
            self.finish(job,status='UNAVAILABLE',reasons=['shutdown_cancelled_capture_not_completed'])
            raise
        except Exception as exc:
            code=str(exc) if isinstance(exc,MarketReadFailure) else 'market_join_'+type(exc).__name__
            self.backoff_until=self.monotonic()+max(getattr(exc,'retry_after',0),1)
            for key in ('public_depth_get_attempts','demo_commission_get_attempts'):
                self.counts[key]+=getattr(exc,'request_counts',{}).get(key,0)
            if any(getattr(exc,'request_counts',{}).get(key,0)>=self.weight_ceiling
                for key in ('public_host_weight_used','demo_host_weight_used')):
                self.backoff_until=max(self.backoff_until,self.monotonic()+60)
            self.finish(job,status='UNAVAILABLE',reasons=[code],
                market_read_failures=getattr(exc,'details',[]))
        finally:self.inflight-=1
        return True
    async def loop(self,stop):
        while not stop.is_set():
            if not await self.consume_one():
                try:await asyncio.wait_for(stop.wait(),timeout=.05)
                except asyncio.TimeoutError:pass
    def snapshot(self):
        latest={symbol:{**{key:value for key,value in row.items() if key not in ('market','joins')},
            'joins':{side:{key:value for key,value in join.items() if key in (
                'status','reason_codes','current_geometry','cost','evidence_id')}
                for side,join in row.get('joins',{}).items()}} for symbol,row in self.latest.items()}
        return dict(schema_version='CPCSuccessorMarketSchedulerStatusV2',market_policy_sha256=self.policy_hash,
            pending=len(self.pending),inflight=self.inflight,counters=dict(self.counts),latest_results=latest,
            backoff_remaining_seconds=max(0,self.backoff_until-self.monotonic()),
            diagnostic_notional_usdt=self.policy['diagnostic_notional_usdt'],not_account_allocation=True,
            execution_authority='NONE',eligible_for_execution=False,exchange_writes=0)

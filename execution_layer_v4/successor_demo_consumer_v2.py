"""Real V4 Demo consumer. Singleton + existing V4 shared write lock.

Source is immutable research/NONE; this owner alone wraps sealed plans with
operator-authorized Demo execution. No old CPC allocator or history hot read.
"""
import argparse
from contextlib import contextmanager
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import time

from research_lab.cpc_successor_v1.signal_plan_v2 import digest,validate_signal_plan
from research_lab.cpc_successor_v1.signal_outbox_v2 import read_current
from .src.successor_allocation_v2 import prepare_allocated_binding,account_facts
from .src.successor_risk_sizing_v1 import compute_capped_notional
from .src.successor_strategy_health_gate_v1 import strategy_health_state
from .src.successor_reservations_v2 import SuccessorReservations
from .src.successor_dispatch_v2 import DemoDispatcher,validate_activation
from .successor_demo_gateway_v2 import DemoGateway,milliseconds,InitialConfigurationReadUnavailable
from .src.successor_attempts_v2 import Attempts
from .src.successor_emergency_recovery_v1 import rejection_resolved
from research_lab.cpc_successor_v1.coverage_survivor63_contract import validate_survivor63
from research_lab.cpc_successor_v1.full_universe_contract_v2 import (
    FULL_SCHEMA, FULL_OUTBOX_PLANS, FULL_OUTBOX_BYTES, validate_full_universe)


def load(path): return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def read_failure_code(exc):
    """Retain a bounded gateway error code, never arbitrary request/error text."""
    prefix='demo_read_or_write_failed:'
    value=str(exc)
    code=value[len(prefix):] if isinstance(exc,ValueError) and value.startswith(prefix) else ''
    return code if 0<len(code)<=64 and all(c.isascii() and (c.isalnum() or c in '_-') for c in code) else None


def read_observation_ms():
    """Evidence clock only: never used for expiry, freshness or authority."""
    return time.time_ns()//1000000


def observed_read(call,timing,*args,**kwargs):
    """Observe the existing outer GET job, preserving its result/exception."""
    timing['worker_started_at_ms']=read_observation_ms()
    try:
        result=call(*args,**kwargs)
    except BaseException:
        timing['completion']='FAILED'
        raise
    else:
        timing['completion']='RESULT'
        return result
    finally:
        # Set before Future becomes done; no asynchronous callback race.
        timing['read_ready_at_ms']=read_observation_ms()


def read_timing_snapshot(future,dispatch_at):
    raw=getattr(future,'successor_read_timing',None)
    if not isinstance(raw,dict):return None
    keys=('queued_at_ms','worker_started_at_ms','read_ready_at_ms','completion',
        'facts_started_at_ms','facts_finished_at_ms','account_wait_started_at_ms','account_wait_finished_at_ms')
    value={k:raw.get(k) for k in keys}
    value['dispatch_started_at_ms']=dispatch_at
    value['clock_basis']='OUTER_PREPARATION_JOB_NOT_HTTP_ENDPOINT_REQUEST_START'
    for name,left,right in [('queue_wait_ms','queued_at_ms','worker_started_at_ms'),
        ('outer_read_duration_ms','worker_started_at_ms','read_ready_at_ms'),
        ('ready_to_dispatch_ms','read_ready_at_ms','dispatch_started_at_ms')]:
        a,b=value.get(left),value.get(right)
        value[name]=b-a if type(a) is int and type(b) is int and b>=a else None
    shared=raw.get('shared_account')
    if isinstance(shared,dict):
        value['shared_account']={k:shared.get(k) for k in ('queued_at_ms','worker_started_at_ms','read_ready_at_ms','completion')}
    return value


def unsafe_reservation(row):
    return (row['state'] in ('SUBMITTING','OUTCOME_UNKNOWN') or
        row['state']=='FILLED' and (not row.get('verified_protection') or
            row.get('protection_verification_failed') or row.get('emergency_exit_attempted') and not rejection_resolved(row)))


def atomic(path,payload):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    pending=path.with_suffix('.pending')
    with pending.open('w',encoding='utf-8') as stream:
        json.dump(payload,stream,sort_keys=True,allow_nan=False); stream.flush(); os.fsync(stream.fileno())
    os.replace(pending,path)


@contextmanager
def write_lock(path='/tmp/execution-layer-v4-write.lock'):
    import fcntl
    with open(path,'a') as stream:
        try: fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            yield False; return
        try: yield True
        finally: fcntl.flock(stream,fcntl.LOCK_UN)


class Consumer:
    def __init__(self,root):
        self.root=Path(root); self.runtime=self.root/'execution_layer_v4/runtime'
        self.settings=load(self.root/'execution_layer_v4/config/settings.json')
        self.limits=load(self.root/'research_lab/config/cpc_successor_operator_limits_v2.json')
        activation=self.activation()
        membership_path=activation.get('membership_path','research_lab/config/cpc_successor_coverage_membership_v2_1.json')
        if membership_path not in ('research_lab/config/cpc_successor_coverage_membership_v2_1.json',
                                  'research_lab/config/cpc_successor_coverage_membership_capacity64.json',
                                  'research_lab/config/cpc_successor_coverage_membership_survivors63.json',
                                  'research_lab/config/cpc_successor_coverage_membership_full_universe.json'):
            raise ValueError('approved_membership_path_required')
        membership=load(self.root/membership_path)
        body={k:v for k,v in membership.items() if k!='membership_sha256'}
        # Membership uses the existing source manifest serialization; plan and
        # candidate IDs use compact digest(). They are different contracts.
        manifest_hash=hashlib.sha256(json.dumps(body,sort_keys=True,allow_nan=False).encode()).hexdigest()
        self.full_universe = membership.get('schema_version') == FULL_SCHEMA
        self.parallel_batch=self.full_universe
        if self.full_universe:
            validate_full_universe(membership)
        if (manifest_hash!=membership.get('membership_sha256') or
                any(membership.get(k)!='NONE' for k in ('runtime_authority','execution_authority'))
                or membership.get('orders_enabled') is not False
                or membership.get('eligible_for_execution') is not False
                or not self.full_universe and len(membership.get('symbols',[])) not in (32,63,64)
                or len(set(membership['symbols']))!=len(membership['symbols'])):
            raise ValueError('approved_membership_seal_required')
        if not self.full_universe and len(membership['symbols']) == 63:
            validate_survivor63(membership)
        self.membership=membership['membership_sha256']; self.symbols=set(membership['symbols'])
        policy=load(self.root/'research_lab/config/cpc_successor_entry_window_v2.json')
        self.source_policy=policy
        self.entry_policy=hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest()
        self.gateway=DemoGateway(self.settings)
        # A sealed optional Demo subset is quote scope only, never order
        # authorization. Fresh Demo rules/account/final quote still decide.
        quote_symbols=set(membership.get('demo_compatible_symbols',self.symbols))
        if not quote_symbols or not quote_symbols.issubset(self.symbols):
            raise ValueError('approved_demo_quote_scope_required')
        self.gateway.start_quotes(quote_symbols)
        self.attempts=Attempts(self.runtime/'successor_attempts_v2.sqlite3')
        self.attempt_identity_limit=max(128,2*len(self.symbols))
        recorded_attempts=self.attempts.recent(self.attempt_identity_limit,
            max_limit=self.attempt_identity_limit)
        self.recent_attempts=recorded_attempts[:32]
        self.last_trace={}
        self.process_attempt_count=0
        self.process_protected_open_count=0
        self.process_started_at_ms=milliseconds()
        self.ledger=SuccessorReservations(self.runtime/'successor_reservations_v2.sqlite3')
        self.dispatcher=DemoDispatcher(self.ledger,self.gateway,self.runtime/'order_intents.jsonl',milliseconds)
        # At most two candidate identities per symbol/5m close. Restore bounded attempt
        # tombstones too, so a child refresh cannot silently retry a rejection.
        self.seen={r['candidate_id'] for r in recorded_attempts}; self.last_recovery=0
        self.last_result=self.recent_attempts[0] if self.recent_attempts else None
        self.published_ms=0; self.recovery_cursor=0
        self.outbox_seen=(self.root/'research_lab/runtime/entry_v2_coverage/signal_plans.json').is_file()
        self.handoff_state='PUBLISHED_OUTBOX_NOT_YET_READ' if self.outbox_seen else 'WAITING_FIRST_PUBLISHED_PLAN'
        self.strategy_health={'state':'NORMAL','reasons':[]}

    def activation(self):
        return load(self.root/'execution_layer_v4/config/successor_demo_activation_v2.json')

    def prepare_and_dispatch(self,plan,*,policy,synthetic_test=False,initial_reads=None,
                             batch_admission=None,intent_lock=None):
        self.last_trace=dict(started_at_ms=milliseconds(),stages=[])
        def measured(stage, call):
            began=milliseconds()
            self.last_trace['current_stage']=stage
            try:return call()
            finally:self.last_trace['stages'].append(dict(stage=stage,duration_ms=milliseconds()-began))
        validate_activation(policy,self.limits,self.membership,self.entry_policy)
        if (plan['symbol'] not in self.symbols or plan['membership_sha256']!=self.membership
                or plan['entry_policy_sha256']!=self.entry_policy
                or bool(plan.get('synthetic_test')) != synthetic_test):
            raise ValueError('source_membership_policy_or_test_boundary')
        if synthetic_test and policy.get('mode')!='CONTROLLED_DEMO_TEST':
            raise ValueError('synthetic_test_authority_missing')
        if not synthetic_test and policy.get('mode')!='ACTIVE_DEMO':
            raise ValueError('natural_entry_not_enabled')
        if validate_signal_plan(plan,now_ms=milliseconds()): return dict(status='PLAN_EXPIRED')
        # All seven GETs start after this plan; immutable rules and account
        # facts are independent. No stale pre-plan account cache is introduced.
        try:
            facts,account=measured('initial_facts_and_account',lambda:initial_reads.result(
                timeout=max(.001,(plan['expires_at_ms']-milliseconds()-1000)/1000))
                if initial_reads is not None else self.gateway.preparation(
                    plan['symbol'],deadline_ms=plan['expires_at_ms']-1000))
            occupied,available=account_facts(account,milliseconds(),not_before_ms=plan['prepared_at_ms'])
        except (TimeoutError,ValueError,OSError,KeyError,TypeError,ArithmeticError) as exc:
            # Only GET preparation has occurred here. A failed read rejects this
            # candidate, not its siblings. Never catch a configure/submit/fill/
            # protection timeout here: unknown write outcomes must still stop
            # the batch and enter the established reconciliation path.
            return dict(status='INITIAL_READ_UNAVAILABLE',
                reason='initial_read_deadline_exhausted' if isinstance(exc,TimeoutError) else 'initial_read_failed_or_invalid',
                error_type=type(exc).__name__,read_error_code=read_failure_code(exc),
                exchange_write_attempted=False)
        finally:
            timing=read_timing_snapshot(initial_reads,self.last_trace['started_at_ms'])
            if timing is not None:self.last_trace['initial_read_timing']=timing
        if plan['symbol'] in occupied or len(occupied)>=self.limits['max_open_positions']:
            return dict(status='ACCOUNT_SYMBOL_OR_CAPACITY_BLOCKED')
        notional=compute_capped_notional(policy['selected_notional_usdt'],
            plan['entry_reference'],plan['stop_price'],policy['per_trade_risk_ceiling_usdt'])
        entry=Decimal(plan['entry_reference']); stop=Decimal(plan['stop_price']); target=Decimal(plan['target_price'])
        # Actual account fee, two legs at worst geometric notional, plus
        # explicitly declared IOC/exit slippage allowance. No fixture fee.
        fee=Decimal(facts['taker_rate'])*notional*(1+max(stop,target)/entry)
        cost=fee+notional*Decimal(policy['round_trip_slippage_allowance_bp'])/10000
        binding_policy=dict(mode='PREPARATION_ONLY',environment='binance_futures_demo',orders_enabled=False,
            **{k:policy[k] for k in ('max_quote_age_ms','max_entry_adverse_band_bp',
                'max_demo_spread_bp','max_public_demo_basis_r')})
        if 'tp_order_type' in policy:
            binding_policy['tp_order_type']=policy['tp_order_type']
        def prepare():
            now=milliseconds()
            if now-facts['commission_at_ms']>60000: return dict(status='REJECTED',reason='commission_stale')
            try:
                quote=measured('demo_quote',lambda:self.gateway.market(plan['symbol'],
                    not_before_ms=plan['prepared_at_ms'],deadline_ms=plan['expires_at_ms'],
                    max_age_ms=policy['max_quote_age_ms']))
            except (TimeoutError,ValueError,OSError,KeyError,TypeError,ArithmeticError) as exc:
                return dict(status='DEMO_QUOTE_READ_UNAVAILABLE',reason='fresh_demo_quote_unavailable',
                    error_type=type(exc).__name__,read_error_code=read_failure_code(exc),entry_write_attempted=False)
            now=milliseconds()
            self.last_trace['quote']=dict(transport=quote.get('quote_transport','DEMO_REST'),
                age_ms=now-quote['observed_at_ms'],observed_at_ms=quote['observed_at_ms'],
                best_bid=quote['best_bid'],best_ask=quote['best_ask'],
                spread_bp=str((Decimal(quote['best_ask'])-Decimal(quote['best_bid']))/
                    ((Decimal(quote['best_bid'])+Decimal(quote['best_ask']))/2)*10000),
                spread_limit_bp=policy['max_demo_spread_bp'],
                recovery_reason=quote.get('stream_recovery_reason'))
            return prepare_allocated_binding(signal_plan=plan,limits=self.limits,bracket_facts=facts['brackets'],
                requested_notional_usdt=str(notional),available_usdt=str(available),cost_allowance_usdt=str(cost),
                liquidation_buffer_r=policy['liquidation_buffer_r'],quote=quote,rules=facts['rules'],
                compatibility=dict(environment='binance_futures_demo',symbol=plan['symbol'],tradeable=True,
                    position_mode='ONE_WAY',observed_at_ms=quote['observed_at_ms']),policy=binding_policy,now_ms=now)
        prepared=prepare()
        if prepared['status']!='ALLOCATION_BINDING_PREPARED': return prepared
        leverage=prepared['allocation']['leverage']
        if not self.entry_authority_current(policy,synthetic_test):
            return dict(status='OPERATOR_POLICY_CHANGED_NO_SUBMIT')
        dispatcher=None
        if batch_admission is not None:
            dispatcher=DemoDispatcher(self.ledger,self.gateway,self.runtime/'order_intents.jsonl',milliseconds,
                batch_admission=batch_admission,intent_lock=intent_lock)
            dispatcher.begin_entry_preflight(prepared['binding']['entry_request'])
        try:
            measured('configure',lambda:self.gateway.configure(plan['symbol'],leverage,
                deadline_ms=plan['expires_at_ms']-1000))
        except InitialConfigurationReadUnavailable as exc:
            # This typed boundary exists ONLY before any settings/entry POST.
            # A read-only candidate failure must not abort unrelated siblings.
            return dict(status='INITIAL_CONFIGURATION_READ_UNAVAILABLE',
                reason='initial_symbol_config_read_failed',error_type=type(exc).__name__,
                read_error_code=read_failure_code(exc),configuration_write_attempted=False,
                entry_write_attempted=False)
        try:
            account=measured('final_account',lambda:self.gateway.account(deadline_ms=plan['expires_at_ms']-1000))
            occupied,available=account_facts(account,milliseconds(),not_before_ms=plan['prepared_at_ms'])
        except (TimeoutError,ValueError,OSError,KeyError,TypeError,ArithmeticError) as exc:
            # configure completed and was verified BEFORE this GET-only region.
            # No entry has been reserved/sent. Never include configure, reserve,
            # submit, reconciliation or protection in this rejection boundary.
            return dict(status='FINAL_ACCOUNT_READ_UNAVAILABLE',reason='final_account_read_failed_or_invalid',
                error_type=type(exc).__name__,read_error_code=read_failure_code(exc),
                configuration_verified=True,entry_write_attempted=False)
        if plan['symbol'] in occupied or len(occupied)>=self.limits['max_open_positions']:
            return dict(status='FINAL_ACCOUNT_SYMBOL_OR_CAPACITY_BLOCKED')
        if not self.entry_authority_current(policy,synthetic_test):
            return dict(status='OPERATOR_POLICY_CHANGED_NO_SUBMIT')
        def reserve_fresh():
            # Settings/other candidates may consume time: renew QUOTE inside
            # admission, NEVER original signal TTL. Recheck operator here too.
            prepared=prepare()
            if prepared['status']!='ALLOCATION_BINDING_PREPARED': return prepared
            if prepared['allocation']['leverage']!=leverage:return dict(status='ALLOCATION_CHANGED_NO_SUBMIT')
            request=prepared['binding']['entry_request']
            quantity,price=Decimal(request['quantity']),Decimal(request['price'])
            risk=quantity*abs(price-stop)
            reward=quantity*(target-price if plan['side']=='long' else price-target)
            if cost/risk>Decimal(str(self.source_policy['max_cost_r'])) or (reward-cost)/risk<Decimal(str(self.source_policy['min_net_target_r'])):
                return dict(status='DEMO_COST_OUTSIDE_ORIGINAL_SOURCE_POLICY')
            if not self.entry_authority_current(policy,synthetic_test):
                return dict(status='OPERATOR_POLICY_CHANGED_NO_SUBMIT')
            self.last_trace['current_stage']='reservation_and_submit'
            return self.ledger.reserve(signal_plan=plan,prepared=prepared,limits=self.limits,account=account,now_ms=milliseconds())
        if batch_admission is not None:
            try:
                return measured('batch_admission_dispatch_and_protection',lambda:dispatcher.dispatch_after_prepare(
                    reserve_fresh,entry_identity=prepared['binding']['entry_request']))
            finally:
                self.last_trace['entry_identity_preflight']=dispatcher.last_preflight
        reserved=reserve_fresh()
        if reserved['status']!='RESERVED':return reserved
        return measured('dispatch_and_protection',lambda:self.dispatcher.dispatch_reserved(reserved['reservation']))

    def record_attempt(self, plan, result, *, finished_at_ms=None,trace=None):
        finished=milliseconds() if finished_at_ms is None else finished_at_ms
        self.process_attempt_count=getattr(self,'process_attempt_count',0)+1
        self.process_protected_open_count=getattr(self,'process_protected_open_count',0)+int(result.get('status')=='PROTECTED_OPEN')
        self.last_result=dict(result,symbol=plan['symbol'],candidate_id=plan['candidate_id'],
            plan_hash=plan.get('plan_hash'),finished_at_ms=finished,
            original_expires_at_ms=plan.get('expires_at_ms'),
            preparation_trace=getattr(self,'last_trace',{}) if trace is None else trace)
        if getattr(self,'attempts',None) is not None:
            # Evidence is flushed only AFTER preparation/dispatch/protection,
            # never inserted ahead of a time-critical reservation or entry.
            self.attempts.record(self.last_result)
            self.recent_attempts=[self.last_result]+getattr(self,'recent_attempts',[])[:31]

    def dispatch_ready_batch(self,plans,policy,initial_reads,*,synthetic_test=False,ready_frontier=None):
        """Caller owns V4 write lock. Traces/evidence stay on coordinator thread."""
        # Controlled engineering capability is explicit, never inferred from a
        # plan field. The natural cycle never passes this flag.
        if synthetic_test and (policy.get('mode')!='CONTROLLED_DEMO_TEST'
                or policy.get('orders_enabled') is not True
                or self.activation().get('orders_enabled') is not False):
            raise ValueError('paused_controlled_batch_authority_required')
        from threading import RLock
        from .src.successor_batch_v2 import run_distinct_batch,run_ready_cohort
        chosen=[];symbols=set()
        for plan in plans:
            if plan['symbol'] in symbols:continue
            chosen.append(plan);symbols.add(plan['symbol'])
            if len(chosen)>=self.limits['max_open_positions']:break
        continuous=ready_frontier is not None and not synthetic_test
        if not continuous:self.seen.update(plan['candidate_id'] for plan in chosen)
        journal_lock=RLock();traces={};finished={};by_id={p['candidate_id']:p for p in chosen};inflight=set()
        def started(plan):
            # Coordinator-owned state; never mark a frontier tail not submitted
            # to a worker as seen. Durable reservation remains authoritative.
            by_id[plan['candidate_id']]=plan;self.seen.add(plan['candidate_id']);inflight.add(plan['candidate_id'])
        def worker(plan,admission):
            clone=Consumer.__new__(Consumer);clone.__dict__=dict(self.__dict__);clone.last_trace={}
            try:
                options={'initial_reads':initial_reads[plan['candidate_id']]} if plan['candidate_id'] in initial_reads else {}
                result=clone.prepare_and_dispatch(plan,policy=policy,batch_admission=admission,
                    intent_lock=journal_lock,synthetic_test=synthetic_test,**options)
                if any(r.get('candidate_id')==plan['candidate_id'] and unsafe_reservation(r) for r in self.ledger.active()):
                    admission.stop()
                return result
            finally:
                traces[plan['candidate_id']]=clone.last_trace
                finished[plan['candidate_id']]=milliseconds()
        def completed(item):
            key=item['candidate_id'];exc=item.get('exception')
            inflight.discard(key)
            result=item.get('result') if exc is None else dict(status='PREPARATION_OR_DISPATCH_ERROR',
                reason='unexpected_candidate_error',error_type=type(exc).__name__)
            self.record_attempt(by_id[key],result,finished_at_ms=finished[key],trace=traces[key])
        def ready():
            if not self.entry_authority_current(policy,False):return []
            # An in-flight worker still owns its ordinary reconciliation/
            # protection. A pre-existing/unowned unsafe state is not ignored.
            if any(unsafe_reservation(r) and r.get('candidate_id') not in inflight for r in self.ledger.active()):return []
            refreshed,reads=ready_frontier(max(0,self.limits['max_open_positions']-len(inflight)))
            initial_reads.update(reads)
            return [p for p in refreshed if p['candidate_id'] not in self.seen]
        if continuous:
            outcomes,stopped=run_ready_cohort(chosen,worker,ready,max_workers=self.limits['max_open_positions'],
                max_known=FULL_OUTBOX_PLANS,on_started=started,on_completed=completed)
        else:
            outcomes,stopped=run_distinct_batch(chosen,worker,max_workers=self.limits['max_open_positions'],on_completed=completed)
        self.last_batch=dict(candidates=len(outcomes),admission_stopped=stopped,continuous_ready=continuous,
            completed=len(outcomes),generated_at_ms=milliseconds())
        failure=next((r['exception'] for r in outcomes if r.get('exception') is not None),None)
        if failure is not None:raise failure  # All started protection already drained.

    def entry_authority_current(self, policy, synthetic_test):
        # Controlled probe's temporary capability is not natural activation.
        # Natural entries require unchanged live policy immediately before writes.
        if synthetic_test:
            return policy.get('mode')=='CONTROLLED_DEMO_TEST' and policy.get('orders_enabled') is True
        current=self.activation()
        return (current==policy and current.get('mode')=='ACTIVE_DEMO' and current.get('orders_enabled') is True
            and getattr(self,'strategy_health',{}).get('state')!='QUARANTINED')

    def start_initial_reads(self, pending, *, max_jobs=None):
        """Overlap GETs only; account allocation and every write retain V4 lock.

        Up to ten bounded candidate jobs share the existing seven HTTP workers.
        One extra outer slot carries the cohort account read; rules use the HTTP
        pool directly. Outer jobs only wait/validate and cannot write exchange.
        Re-read activation/account/quote under the write lock before reserving.
        This cannot grant authority, extend expiry or retry an exchange write.
        """
        if not getattr(self,'full_universe',False):
            return {}
        from concurrent.futures import ThreadPoolExecutor
        if not hasattr(self,'initial_read_jobs'):
            self.initial_read_jobs={}
        now=milliseconds()
        current_ids={p['candidate_id'] for p in pending}
        for identity,(plan,future) in list(self.initial_read_jobs.items()):
            if identity not in current_ids or plan['expires_at_ms']<=now:
                if plan['expires_at_ms']<=now and identity not in getattr(self,'seen',set()):
                    self.prefetch_expired_count=getattr(self,'prefetch_expired_count',0)+1
                future.cancel()  # Never cancel or repeat a POST: these jobs only GET.
                del self.initial_read_jobs[identity]
        eligible=[p for p in pending if p['candidate_id'] not in self.initial_read_jobs and p['expires_at_ms']>now]
        if eligible:
            limit=self.limits['max_open_positions']
            if max_jobs is not None:
                if type(max_jobs)is not int or not 0<=max_jobs<=limit:raise ValueError('prefetch_credit_invalid')
                limit=max_jobs
            eligible=eligible[:max(0,limit-len(self.initial_read_jobs))]
        shared=None;shared_rules=None
        if eligible:
            if not hasattr(self,'initial_read_pool'):
                self.initial_read_pool=ThreadPoolExecutor(max_workers=self.limits['max_open_positions']+1,
                    thread_name_prefix='successor-initial-reads')
            latest_prepared=max(p['prepared_at_ms'] for p in eligible)
            earliest_expiry=min(p['expires_at_ms'] for p in eligible)
            previous=getattr(self,'initial_account_job',None)
            if previous and previous[0]>=latest_prepared and previous[1]==earliest_expiry:
                shared=previous[2]
                shared_rules=previous[3]
            else:
                # One authenticated initial account read for this cohort,
                # launched AFTER every included immutable plan was prepared.
                # Final per-entry account verification remains unchanged.
                account_timing=dict(queued_at_ms=read_observation_ms(),worker_started_at_ms=None,
                    read_ready_at_ms=None,completion='PENDING')
                shared=self.initial_read_pool.submit(observed_read,self.gateway.account,account_timing,
                    deadline_ms=earliest_expiry-1000)
                shared.successor_read_timing=account_timing
                shared_rules=self.gateway.start_shared_rules(not_before_ms=latest_prepared,
                    deadline_ms=earliest_expiry-1000)
                self.initial_account_job=(now,earliest_expiry,shared,shared_rules)
        def read(plan,account_job,rules_job,timing):
            if validate_signal_plan(plan,now_ms=milliseconds()):
                raise ValueError('prefetch_original_plan_expired')
            timing['facts_started_at_ms']=read_observation_ms()
            try:
                facts=self.gateway.prerequisites(plan['symbol'],deadline_ms=plan['expires_at_ms']-1000,
                    shared_rules=rules_job)
            finally:timing['facts_finished_at_ms']=read_observation_ms()
            timing['account_wait_started_at_ms']=read_observation_ms()
            try:
                account=account_job.result(timeout=max(.001,(plan['expires_at_ms']-milliseconds()-1000)/1000))
            finally:timing['account_wait_finished_at_ms']=read_observation_ms()
            return facts,account
        for plan in eligible:
            identity=plan['candidate_id']
            if identity in self.initial_read_jobs or plan['expires_at_ms']<=now:
                continue
            if len(self.initial_read_jobs)>=limit:
                break
            timing=dict(queued_at_ms=read_observation_ms(),worker_started_at_ms=None,
                read_ready_at_ms=None,completion='PENDING',
                shared_account=getattr(shared,'successor_read_timing',None))
            future=self.initial_read_pool.submit(observed_read,read,timing,plan,shared,shared_rules,timing)
            future.successor_read_timing=timing
            self.initial_read_jobs[identity]=(plan,future)
        return {identity:future for identity,(_,future) in self.initial_read_jobs.items()}

    def cycle(self):
        policy=self.activation(); active=policy.get('orders_enabled') is True and policy.get('mode')=='ACTIVE_DEMO'
        unsafe=any(unsafe_reservation(r) for r in self.ledger.active())
        configured_active=active
        active=active and not unsafe
        current=[]
        if active:
            validate_activation(policy,self.limits,self.membership,self.entry_policy)
            try:
                bounds=dict(max_plans=FULL_OUTBOX_PLANS,max_bytes=FULL_OUTBOX_BYTES) if getattr(self,'full_universe',False) else {}
                current=read_current(self.root/'research_lab/runtime/entry_v2_coverage/signal_plans.json',
                    membership_sha256=self.membership,entry_policy_sha256=self.entry_policy,now_ms=milliseconds(),**bounds)
                self.outbox_seen=True;self.handoff_state='CURRENT_OUTBOX_VALIDATED'
            except FileNotFoundError:
                # The source publishes ONLY full plans, not heartbeat/empty
                # signals. Missing before first publication means no entries.
                # Losing an already observed outbox remains a visible failure.
                if self.outbox_seen:raise
                self.handoff_state='WAITING_FIRST_PUBLISHED_PLAN'
        now=milliseconds()
        pending=[p for p in current if p['candidate_id'] not in self.seen]
        initial_reads=self.start_initial_reads(pending)
        # Do not occupy the account/lifecycle write lock waiting for GET futures.
        # Pending reads stay bounded and are revisited on the next short cycle.
        ready_pending=[p for p in pending if not getattr(self,'full_universe',False)
            or p['candidate_id'] in initial_reads and initial_reads[p['candidate_id']].done()]
        recovery=now-self.last_recovery>=10000 and bool(self.ledger.active())
        if ready_pending or recovery:
            with write_lock() as acquired:
                if acquired:
                    # Operator pause and recovery state may have changed since
                    # this cycle read its source. Recheck under the write lock.
                    policy=self.activation()
                    configured_active=policy.get('orders_enabled') is True and policy.get('mode')=='ACTIVE_DEMO'
                    self.strategy_health=strategy_health_state(self.root)
                    self.ledger.auto_quarantine_unresolved_resets()
                    pending_allowed=(configured_active and not any(unsafe_reservation(r) for r in self.ledger.active())
                        and self.strategy_health.get('state')!='QUARANTINED')
                    parallel=pending_allowed and getattr(self,'parallel_batch',False) and bool(ready_pending)
                    if parallel:
                        def refreshed_ready(credit):
                            # Same sealed bounded outbox, original deadlines,
                            # and source versions. No new feed/request/poller.
                            latest=read_current(self.root/'research_lab/runtime/entry_v2_coverage/signal_plans.json',
                                membership_sha256=self.membership,entry_policy_sha256=self.entry_policy,
                                now_ms=milliseconds(),max_plans=FULL_OUTBOX_PLANS,max_bytes=FULL_OUTBOX_BYTES)
                            waiting=[p for p in latest if p['candidate_id'] not in self.seen]
                            reads=self.start_initial_reads(waiting,max_jobs=credit)
                            return [p for p in waiting if p['candidate_id'] in reads and reads[p['candidate_id']].done()],reads
                        self.dispatch_ready_batch(ready_pending,policy,initial_reads,ready_frontier=refreshed_ready)
                    for plan in ready_pending if pending_allowed and not parallel else []:
                        self.seen.add(plan['candidate_id'])
                        try:
                            options={'initial_reads':initial_reads[plan['candidate_id']]} if plan['candidate_id'] in initial_reads else {}
                            result=self.prepare_and_dispatch(plan,policy=policy,**options)
                        except Exception as exc:
                            self.record_attempt(plan,dict(status='PREPARATION_OR_DISPATCH_ERROR',
                                reason=str(exc)[:160] if isinstance(exc,ValueError) else 'unexpected_candidate_error',
                                error_type=type(exc).__name__))
                            raise
                        self.record_attempt(plan,result)
                        # Stop THIS batch immediately, not merely the next
                        # cycle, if the just-submitted entry is unknown or
                        # unprotected. Inventory is indexed and at most10.
                        if any(unsafe_reservation(r) for r in self.ledger.active()):
                            break
                    # Fresh entries do NOT queue behind all ten open positions.
                    # One indexed recovery slot per cycle; no cold-history loop.
                    seconds_to_close=(300000-milliseconds()%300000)/1000
                    recovery_rows=[r for r in self.ledger.active() if r['state']!='RESERVED']
                    urgent=[r for r in recovery_rows if unsafe_reservation(r)]
                    if recovery and (urgent or seconds_to_close>15 and milliseconds()%300000>15000):
                        rows=urgent or recovery_rows
                        if rows:
                            row=rows[self.recovery_cursor%len(rows)]; self.recovery_cursor+=1
                            self.last_recovery_result=self.dispatcher.recover(row)
                        self.last_recovery=milliseconds()
        # Cap in-process dedupe; SQLite tombstones remain the durable identity.
        if len(self.seen)>getattr(self,'attempt_identity_limit',128):
            self.seen.intersection_update(p['candidate_id'] for p in current)
        if now-self.published_ms>=1000:
            rows=self.ledger.active()
            published_policy=self.activation()
            configured_active=published_policy.get('orders_enabled') is True and published_policy.get('mode')=='ACTIVE_DEMO'
            active=configured_active and not any(unsafe_reservation(r) for r in rows)
            atomic(self.runtime/'successor_demo_consumer_v2.json',dict(
                schema_version='SuccessorV4DemoConsumerStatusV2',generated_at_ms=milliseconds(),
                execution_authority='V4_DEMO_SUCCESSOR_V2',environment='binance_futures_demo',
                state='ACTIVE_DEMO' if active else ('ENTRY_PAUSED_RECOVERY_REQUIRED' if configured_active else 'ENTRY_DISABLED_RECOVERY_ONLY'),
                orders_enabled=active,original_deadline_ms=15000,source_authority='NONE',
                membership_sha256=self.membership,symbol_count=len(self.symbols),
                counters=dict(scope='CURRENT_CONSUMER_PROCESS',
                    started_at_ms=getattr(self,'process_started_at_ms',None),
                    attempted_candidates=getattr(self,'process_attempt_count',0),
                    verified_protected_opens=getattr(self,'process_protected_open_count',0),
                    initial_read_deadline_expirations=getattr(self,'prefetch_expired_count',0),
                    initial_read_pending_jobs=len(getattr(self,'initial_read_jobs',{})),
                    current_filled_reservations=sum(r['state']=='FILLED' for r in rows)),
                source_handoff_state=self.handoff_state,
                active_reservations=[dict(candidate_id=r['candidate_id'],symbol=r['symbol'],state=r['state'],
                    recovery_required=bool(unsafe_reservation(r)),recovery_failure=r.get('recovery_failure')) for r in rows],
                latest_result=self.last_result,recent_attempts=[
                    {k:r[k] for k in ('candidate_id','plan_hash','symbol','status','reason','finished_at_ms',
                        'original_expires_at_ms','preparation_trace') if k in r}
                    for r in getattr(self,'recent_attempts',[])[:8]],
                latest_recovery_result=getattr(self,'last_recovery_result',None),
                latest_batch=getattr(self,'last_batch',None),
                demo_read_metrics=self.gateway.client.read_metrics() if getattr(self,'gateway',None) is not None
                    and hasattr(self.gateway.client,'read_metrics') else None,
                demo_quotes=self.gateway.quotes.status() if getattr(self,'gateway',None) is not None
                    and getattr(self.gateway,'quotes',None) is not None else None))
            self.published_ms=now


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--root',type=Path,default=Path('/srv/ai-server/trading'))
    args=parser.parse_args()
    import fcntl
    with open('/tmp/successor-v4-consumer-v2.lock','a') as singleton:
        try: fcntl.flock(singleton,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: return
        consumer=Consumer(args.root)
        # Cold DNS/TLS is outside any signal TTL. Credentials/mainnet boundary
        # already checked; this warm-up does not submit or change settings.
        try:
            consumer.gateway.preparation('BTCUSDT',deadline_ms=milliseconds()+15000)
        except ValueError: pass
        while True:
            try: consumer.cycle()
            except Exception as exc:
                # Do not expose signed request errors or crash permanently.
                try:
                    inventory=[dict(candidate_id=r['candidate_id'],symbol=r['symbol'],state=r['state'],
                        recovery_required=bool(unsafe_reservation(r))) for r in consumer.ledger.active()]
                except Exception:
                    inventory=None  # Unavailable is never falsely reported as empty.
                atomic(consumer.runtime/'successor_demo_consumer_v2.json',dict(
                    schema_version='SuccessorV4DemoConsumerStatusV2',generated_at_ms=milliseconds(),
                    environment='binance_futures_demo',execution_authority='V4_DEMO_SUCCESSOR_V2',active_reservations=inventory,
                    state='DEGRADED_RECOVERING',orders_enabled=False,error_type=type(exc).__name__,
                    reason=str(exc)[:160] if isinstance(exc,ValueError) else 'unexpected_cycle_error'))
                time.sleep(1)
            time.sleep(.2)


if __name__=='__main__': main()

"""Bounded distinct-symbol workers inside the caller's existing V4 write lock.

This module grants no exchange authority. Each worker must retain the durable
reservation, exact identity, original deadline and normal protection owner.
Only the initial entry POST admission is serialized; reconciliation/protection
can proceed for already admitted siblings. Abort never cancels those workers.
"""
from concurrent.futures import ThreadPoolExecutor,as_completed,wait,FIRST_COMPLETED
from contextlib import contextmanager
from threading import RLock,Event
from research_lab.cpc_successor_v1.full_universe_contract_v2 import FULL_OUTBOX_PLANS


class BatchAdmission:
    def __init__(self):
        self._lock=RLock();self._reason=None;self._stop_requested=Event()

    def stop(self,reason='BATCH_RECOVERY_REQUIRED'):
        # Publish intent before waiting for a current POST's admission lock.
        # Other queued workers must not jump ahead of a failed protection.
        self._stop_requested.set()
        with self._lock:
            if self._reason is None:self._reason=reason

    @property
    def stopped(self):
        return self._stop_requested.is_set()

    @contextmanager
    def submit_window(self):
        # Caller holds this across claim + the ONE entry POST, not across
        # lookup/position/SL/TP. Once stop() returns no later POST may begin.
        with self._lock:yield not self._stop_requested.is_set()


def run_distinct_batch(plans,worker,*,max_workers=10,on_completed=None):
    """Drain all started work even when a sibling fails. No futures timeout.

    Network/deadline bounds belong to the established gateway. A timeout here
    would abandon a filled position while its protection is still in flight.
    Caller retains the process-wide write lock until ALL workers finish.
    """
    if type(max_workers) is not int or not 1<=max_workers<=10 or len(plans)>10:
        raise ValueError('bounded_batch_size_required')
    symbols=[plan['symbol'] for plan in plans]
    identities=[plan['candidate_id'] for plan in plans]
    if len(set(symbols))!=len(symbols) or len(set(identities))!=len(identities):
        raise ValueError('distinct_batch_symbol_and_identity_required')
    admission=BatchAdmission()
    def execute(plan):
        try:return dict(candidate_id=plan['candidate_id'],result=worker(plan,admission))
        except Exception as exc:
            admission.stop()
            # Exception object is returned only to the coordinator; never
            # serialize arbitrary signed-request text into UI/evidence.
            return dict(candidate_id=plan['candidate_id'],exception=exc)
    with ThreadPoolExecutor(max_workers=max_workers,thread_name_prefix='successor-batch') as pool:
        futures=[pool.submit(execute,plan) for plan in plans]
        by_future={future:i for i,future in enumerate(futures)};results=[None]*len(futures)
        for future in as_completed(futures):
            item=future.result();results[by_future[future]]=item
            if on_completed is not None:
                try:on_completed(item)
                except BaseException:
                    admission.stop()
                    raise  # Context manager still drains all started workers.
    return results,admission.stopped


def run_ready_cohort(initial,worker,ready,*,max_workers=10,max_known=FULL_OUTBOX_PLANS,on_started=None,on_completed=None):
    """Admit staggered-ready work, keeping caller's write lock until drained.

    Financial validation remains in worker. Capacity bounds simultaneous workers,
    not a new total-trade limit. Ready source polling uses existing0.2s cadence.
    Unknown/protection failure stop intent prevents later entry POSTs; started
    work and remaining completion evidence always drain, including poll failures.
    """
    if type(max_workers)is not int or not 1<=max_workers<=10 or type(max_known)is not int or not max_workers<=max_known<=FULL_OUTBOX_PLANS:
        raise ValueError('bounded_ready_cohort_required')
    admission=BatchAdmission();known=set();symbols=set();active={};results=[]
    def execute(plan):
        try:return dict(candidate_id=plan['candidate_id'],result=worker(plan,admission))
        except Exception as exc:
            admission.stop()
            return dict(candidate_id=plan['candidate_id'],exception=exc)
    def add(pool,plans):
        if not isinstance(plans,list) or len(plans)>max_known:raise ValueError('ready_frontier_bound')
        for plan in plans:
            identity,symbol=plan['candidate_id'],plan['symbol']
            if identity in known or symbol in symbols:continue
            if admission.stopped or len(active)>=max_workers:break
            if len(known)>=max_known:raise ValueError('cohort_identity_resource_bound')
            known.add(identity);symbols.add(symbol)
            future=pool.submit(execute,plan);active[future]=plan
            if on_started is not None:on_started(plan)
    with ThreadPoolExecutor(max_workers=max_workers,thread_name_prefix='successor-ready-cohort') as pool:
        failure=None
        def completed(future):
            active.pop(future);item=future.result();results.append(item)
            if on_completed is not None:on_completed(item)
        try:
            add(pool,initial)
            while active:
                if not admission.stopped:add(pool,ready())
                done,_=wait(tuple(active),timeout=.2,return_when=FIRST_COMPLETED)
                for future in done:completed(future)
                if not admission.stopped:add(pool,ready())
        except BaseException as exc:
            admission.stop();failure=exc
        finally:
            while active:
                done,_=wait(tuple(active),return_when=FIRST_COMPLETED)
                for future in done:
                    try:completed(future)
                    except BaseException as exc:
                        admission.stop()
                        if failure is None:failure=exc
        if failure is not None:raise failure
    return results,admission.stopped

"""Cold continuous-ready coordinator, NOT imported by production Consumer.

Caller retains the V4 shared write lock. This library grants no order authority.
Already started work is always drained; entry POST admission reuses the existing
BatchAdmission guard. Financial validation remains in the supplied worker.
"""
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from execution_layer_v4.src.successor_batch_v2 import BatchAdmission


def run_ready_cohort(initial,worker,ready,*,max_workers=10,max_known=1044,on_completed=None,poll_seconds=.2):
    if type(max_workers)is not int or not 1<=max_workers<=10 or type(max_known)is not int or not max_workers<=max_known<=1044:
        raise ValueError('bounded_cohort_required')
    if poll_seconds!=.2:raise ValueError('existing_consumer_poll_cadence_required')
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
            active[pool.submit(execute,plan)]=plan
    # Context manager drains ALL submitted workers even if source/callback
    # fails. No future cancellation or timeout can abandon a filled position.
    with ThreadPoolExecutor(max_workers=max_workers,thread_name_prefix='successor-ready-cohort-cold') as pool:
        failure=None
        def completed(future):
            active.pop(future);item=future.result();results.append(item)
            if on_completed is not None:on_completed(item)
        try:
            add(pool,initial)
            while active:
                if not admission.stopped:add(pool,ready())
                done,_=wait(tuple(active),timeout=poll_seconds,return_when=FIRST_COMPLETED)
                for future in done:completed(future)
                if not admission.stopped:add(pool,ready())
        except BaseException as exc:
            admission.stop()
            failure=exc
        finally:
            # Preserve completion evidence for every other started worker even
            # if frontier reading or an earlier journal callback failed.
            while active:
                done,_=wait(tuple(active),return_when=FIRST_COMPLETED)
                for future in done:
                    try:completed(future)
                    except BaseException as exc:
                        admission.stop()
                        if failure is None:failure=exc
        if failure is not None:raise failure
    return results,admission.stopped

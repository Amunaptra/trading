"""Warm an engineering probe's existing WS before creating its fresh plan."""
import time


def warm_quote(gateway, symbol, *, timeout_ms=15000, clock=None):
    now=clock or (lambda:int(time.time()*1000))
    if type(timeout_ms) is not int or not 1000<=timeout_ms<=15000:
        raise ValueError('engineering_warmup_bound_invalid')
    deadline=now()+timeout_ms
    while now()<deadline:
        try:
            return gateway.quotes.get(symbol,deadline_ms=deadline,max_age_ms=2000)
        except ValueError as exc:
            if str(exc) not in ('demo_stream_fresh_post_plan_quote_unavailable','demo_quote_original_deadline_expired'):
                raise
    raise ValueError('engineering_warm_quote_unavailable_no_plan_created')

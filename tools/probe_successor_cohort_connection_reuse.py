"""Two GET-only ten-symbol cohorts on one isolated Demo transport instance.

Distinguishes cold connections from per-candidate metadata/account latency.
No consumer, quotes socket, activation, reservation, config or exchange write.
No global socket monkeypatch. Request params/response payloads never recorded.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import threading
import time

from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway, milliseconds
from execution_layer_v4.src.successor_demo_transport_v2 import DEMO, GET_PATHS

SYMBOLS=('TRXUSDT','XRPUSDT','SOLUSDT','DOGEUSDT','BNBUSDT',
         'SUIUSDT','NEARUSDT','BCHUSDT','ETHUSDT','ARBUSDT')


def safe_window(at):
    if type(at) is not int or not 20000<=at%300000<240000:
        raise ValueError('cohort_read_probe_defer_outside_close_hot_window')


def guard_request(method, base, path):
    if method!='GET' or base!=DEMO or path not in GET_PATHS:
        raise RuntimeError('cohort_reuse_probe_demo_get_only')


def round_reads(gateway, symbols, *, label, events):
    started=milliseconds();deadline=started+14000;lock=threading.Lock()
    request=gateway.client._request
    def readonly(method,base,path,*args,**kwargs):
        guard_request(method,base,path)
        began=milliseconds();row=dict(round=label,path=path,started_after_round_ms=began-started,
            thread_id=threading.get_ident())
        try:
            reply=request(method,base,path,*args,**kwargs)
            row.update(ok=reply.get('ok') is True,http_status=reply.get('http_status'),
                       read_attempt_count=reply.get('read_attempt_count'))
            return reply
        except Exception as exc:
            row.update(ok=False,error_type=type(exc).__name__)
            raise
        finally:
            row.update(duration_ms=milliseconds()-began,finished_after_round_ms=milliseconds()-started)
            with lock:events.append(row)
    gateway.client._request=readonly
    results=[];account_done={}
    try:
        with ThreadPoolExecutor(max_workers=11) as outer:
            def account():
                value=gateway.account(deadline_ms=deadline)
                account_done['after_round_ms']=milliseconds()-started
                return value
            shared=outer.submit(account)
            rules=gateway.start_shared_rules(not_before_ms=started,deadline_ms=deadline)
            def read(symbol):
                row=dict(symbol=symbol)
                try:
                    gateway.prerequisites(symbol,deadline_ms=deadline,shared_rules=rules)
                    row['facts_ready_after_round_ms']=milliseconds()-started
                    shared.result(timeout=max(.001,(deadline-milliseconds())/1000))
                    row.update(status='VALIDATED_INITIAL_READS',ready_after_round_ms=milliseconds()-started)
                except Exception as exc:
                    row.update(status='READ_UNAVAILABLE',error_type=type(exc).__name__,
                               ready_after_round_ms=milliseconds()-started)
                return row
            futures=[outer.submit(read,symbol) for symbol in symbols]
            results=[future.result(timeout=20) for future in futures]
    finally:
        gateway.client._request=request
    return dict(label=label,elapsed_ms=milliseconds()-started,
        account_ready_after_round_ms=account_done.get('after_round_ms'),results=results,
        validated_count=sum(r['status']=='VALIDATED_INITIAL_READS' for r in results),
        max_ready_after_round_ms=max(r['ready_after_round_ms'] for r in results),
        read_metrics=gateway.client.read_metrics())


def main():
    root=Path('/srv/ai-server/trading');safe_window(milliseconds())
    gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    events=[];rounds=[]
    try:
        rounds.append(round_reads(gateway,SYMBOLS,label='COLD_CLIENT',events=events))
        safe_window(milliseconds())
        rounds.append(round_reads(gateway,SYMBOLS,label='SAME_CLIENT_REUSED_CONNECTIONS',events=events))
    finally:
        gateway.pool.shutdown(wait=True)
    result=dict(at_utc=datetime.now(timezone.utc).isoformat(),rounds=rounds,events=events,
        same_gateway_and_http_pool=True,pool_workers=7,distinct_symbols=10,
        exchange_writes=0,public_requests=0,policy_changed=False,consumer_changed=False,
        signed_params_or_response_payloads_logged=False,runtime_authority='NONE',
        ten_complete_entries_proven=False,economic_validation=False)
    report=root/'research_lab/reports'/('successor_cohort_connection_reuse_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    report.write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(report=str(report),rounds=rounds,request_count=len(events),
        exchange_writes=0,ten_complete_entries_proven=False)),flush=True)


if __name__=='__main__':main()

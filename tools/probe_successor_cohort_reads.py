"""One bounded GET-only cohort trace: paths/status/timing, never signed data."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime,timezone
import json
import argparse
from pathlib import Path
import threading
import time
import socket
import ssl
import urllib3.util.connection
from unittest.mock import patch
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,milliseconds


def main(*,staged_evidence=None):
    parser=argparse.ArgumentParser()
    parser.add_argument('--shared-dns',action='store_true',
        help='Diagnostic process only: share fresh official resolution for at most 30 seconds.')
    options=parser.parse_args()
    root=Path('/srv/ai-server/trading')
    symbols=('TRXUSDT','XRPUSDT','SOLUSDT','DOGEUSDT','BNBUSDT',
             'SUIUSDT','NEARUSDT','BCHUSDT','ETHUSDT','ARBUSDT')
    gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    request=gateway.client._request;events=[];network_events=[];lock=threading.Lock()
    original_dns=socket.getaddrinfo
    original_connect=urllib3.util.connection.create_connection
    original_tls=ssl.SSLContext.wrap_socket
    dns_lock=threading.Lock();dns_cache={}
    def phase(kind,call,*args,**kwargs):
        started=time.perf_counter();row=dict(phase=kind,thread_id=threading.get_ident())
        try:
            result=call(*args,**kwargs)
            if kind=='dns':row['addresses']=sorted({r[4][0] for r in result})
            elif kind=='tcp':row['peer_address']=result.getpeername()[0]
            row['ok']=True
            return result
        except Exception as exc:
            row.update(ok=False,error_type=type(exc).__name__)
            raise
        finally:
            row['duration_ms']=round((time.perf_counter()-started)*1000)
            with lock:network_events.append(row)
    def dns(host,*args,**kwargs):
        if host!='demo-fapi.binance.com':return original_dns(host,*args,**kwargs)
        if options.shared_dns:
            key=(host,args,tuple(sorted(kwargs.items())))
            with dns_lock:
                cached=dns_cache.get(key)
                if cached is not None and time.monotonic()-cached[0]<30:
                    with lock:network_events.append(dict(phase='dns_cache_hit',
                        thread_id=threading.get_ident(),ok=True,duration_ms=0))
                    return list(cached[1])
                resolved=phase('dns',original_dns,host,*args,**kwargs)
                dns_cache[key]=(time.monotonic(),list(resolved))
                return resolved
        return phase('dns',original_dns,host,*args,**kwargs)
    def connect(address,*args,**kwargs):
        if address[0]!='demo-fapi.binance.com':return original_connect(address,*args,**kwargs)
        return phase('tcp',original_connect,address,*args,**kwargs)
    def tls(context,*args,**kwargs):
        if kwargs.get('server_hostname')!='demo-fapi.binance.com':return original_tls(context,*args,**kwargs)
        return phase('tls',original_tls,context,*args,**kwargs)
    began=milliseconds();deadline=began+14000
    def readonly(method,base,path,*args,**kwargs):
        if method.upper()!='GET':raise RuntimeError('cohort_probe_exchange_writes_forbidden')
        started=time.perf_counter()
        try:
            response=request(method,base,path,*args,**kwargs)
            error=response.get('error')
            code=error.get('code') if isinstance(error,dict) else None
            if not isinstance(code,(str,int)) or len(str(code))>64:code=None
            event=dict(path=path,thread_id=threading.get_ident(),ok=response.get('ok') is True,http_status=response.get('http_status'),
                code=code,read_attempt_count=response.get('read_attempt_count'),
                duration_ms=round((time.perf_counter()-started)*1000))
        except Exception as exc:
            event=dict(path=path,error_type=type(exc).__name__,duration_ms=round((time.perf_counter()-started)*1000))
            raise
        finally:
            if 'event' in locals():
                with lock:events.append(event)
        return response
    gateway.client._request=readonly
    results=[]
    instrumentation=ExitStack()
    instrumentation.enter_context(patch.object(socket,'getaddrinfo',new=dns))
    instrumentation.enter_context(patch.object(urllib3.util.connection,'create_connection',new=connect))
    instrumentation.enter_context(patch.object(ssl.SSLContext,'wrap_socket',new=tls))
    try:
        with ThreadPoolExecutor(max_workers=11) as outer:
            account=outer.submit(gateway.account,deadline_ms=deadline)
            rules=gateway.start_shared_rules(not_before_ms=began,deadline_ms=deadline)
            def read(symbol):
                try:
                    gateway.prerequisites(symbol,deadline_ms=deadline,shared_rules=rules)
                    account.result(timeout=max(.001,(deadline-milliseconds())/1000))
                    return dict(symbol=symbol,status='VALIDATED_INITIAL_READS')
                except Exception as exc:
                    # Error text can contain signed URLs: record the type only.
                    return dict(symbol=symbol,status='READ_UNAVAILABLE',error_type=type(exc).__name__)
            futures=[outer.submit(read,symbol) for symbol in symbols]
            results=[future.result(timeout=20) for future in futures]
    finally:
        try:gateway.pool.shutdown(wait=True)
        finally:instrumentation.close()
    payload=dict(at_utc=datetime.now(timezone.utc).isoformat(),elapsed_ms=milliseconds()-began,
        events=events,network_events=network_events,results=results,read_metrics=gateway.client.read_metrics(),
        exchange_writes=0,live_policy_changed=False,signed_payloads_logged=False,
        diagnostic_shared_dns=options.shared_dns,dns_cache_ttl_seconds=30 if options.shared_dns else None,
        runtime_authority='NONE',economic_validation=False)
    if staged_evidence is not None:payload['staged_evidence']=staged_evidence
    report=root/'research_lab/reports'/('successor_cohort_read_trace_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    report.write_text(json.dumps(payload,indent=2))
    print(json.dumps(dict(report=str(report),**payload)),flush=True)


if __name__=='__main__':main()

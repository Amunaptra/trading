"""Six bounded GETs, unchanged Demo TLS/routing; record connection timings only."""
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from unittest.mock import patch


def main():
    import requests
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.src.successor_demo_dns_v2 import DemoHTTPSConnection
    root=Path('/srv/ai-server/trading')
    settings=json.loads((root/'execution_layer_v4/config/settings.json').read_text())
    connections=[];attempts=[];results=[];tls=[]
    original_connect=DemoHTTPSConnection._new_conn
    original_tls=DemoHTTPSConnection.connect
    original_request=requests.Session.request
    def connect(instance):
        start=time.monotonic();sock=None
        try:
            sock=original_connect(instance)
            return sock
        finally:
            connections.append(dict(tcp_ms=round((time.monotonic()-start)*1000),
                peer=sock.getpeername()[0] if sock is not None else None,
                ok=sock is not None))
    def request(instance,method,*args,**kwargs):
        if method.upper()!='GET':raise RuntimeError('diagnostic_get_only')
        start=time.monotonic();response=None;error=None
        try:
            response=original_request(instance,method,*args,**kwargs)
            return response
        except requests.RequestException as exc:
            error=type(exc).__name__
            raise
        finally:
            attempts.append(dict(duration_ms=round((time.monotonic()-start)*1000),
                header_ms=round(response.elapsed.total_seconds()*1000) if response is not None else None,
                http_status=response.status_code if response is not None else None,
                error_type=error))
    def tls_connect(instance):
        start=time.monotonic();error=None
        try:return original_tls(instance)
        except Exception as exc:
            error=type(exc).__name__
            raise
        finally:tls.append(dict(connect_including_tls_ms=round((time.monotonic()-start)*1000),
                               error_type=error))
    started=int(time.time()*1000)
    with patch.object(DemoHTTPSConnection,'_new_conn',connect),\
            patch.object(DemoHTTPSConnection,'connect',tls_connect),\
            patch.object(requests.Session,'request',request):
        for round_index in range(3):
            client=DemoTransport(settings)
            for temperature in ('COLD','WARM'):
                begin=int(time.time()*1000)
                with client.read_deadline(begin+5000):
                    reply=client.demo_get('/fapi/v2/account')
                error=reply.get('error')
                code=error.get('code') if isinstance(error,dict) else None
                safe=('ReadTimeout','ConnectTimeout','ConnectionError','READ_DEADLINE_EXHAUSTED')
                results.append(dict(round=round_index,connection=temperature,
                    started_at_ms=begin,duration_ms=int(time.time()*1000)-begin,
                    ok=reply.get('ok') is True,attempts=reply.get('read_attempt_count'),
                    error_code=code if type(code) is int or code in safe else None,
                    dns=client.read_metrics().get('dns')))
            session=getattr(client._local,'session',None)
            if session is not None:session.close()
    report=root/'research_lab/reports'/('successor_account_connections_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    proof=dict(started_at_ms=started,duration_ms=int(time.time()*1000)-started,
        results=results,attempts=attempts,connections=connections,tls=tls,exchange_writes=0,
        routing_tls_timeout_unchanged=True,diagnostic_only=True)
    report.write_text(json.dumps(proof,indent=2))
    print(json.dumps(dict(report=str(report),**proof)),flush=True)


if __name__=='__main__':main()

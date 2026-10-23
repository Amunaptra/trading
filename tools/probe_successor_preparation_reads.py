"""Bounded GET-only cohort diagnosis; no order/configuration methods invoked."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
from pathlib import Path
from threading import Lock
import time
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,milliseconds
from execution_layer_v4.successor_demo_consumer_v2 import atomic,load

SYMBOLS=('ETHUSDT','BNBUSDT','BCHUSDT','XRPUSDT','DOGEUSDT','SOLUSDT','TRXUSDT','ATOMUSDT','ADAUSDT','DOTUSDT')


def main():
    root=Path('/srv/ai-server/trading');gateway=DemoGateway(load(root/'execution_layer_v4/config/settings.json'))
    if not gateway.client.has_credentials():raise ValueError('demo_credentials_required')
    original=gateway.client._request;lock=Lock();reads=[]
    def request(method,base,path,params=None,signed=False):
        if method.upper()!='GET':raise RuntimeError('diagnostic_get_only')
        began=milliseconds()
        reply=original(method,base,path,params=params,signed=signed)
        with lock:
            reads.append(dict(path=path,symbol=(params or {}).get('symbol'),started_at_ms=began,
                finished_at_ms=milliseconds(),duration_ms=milliseconds()-began,ok=reply.get('ok'),
                http_status=reply.get('http_status'),attempts=reply.get('read_attempt_count',1),
                error_code=(reply.get('error') or {}).get('code')))
        return reply
    gateway.client._request=request
    cohorts=[]
    try:
        for index in range(2):
            began=milliseconds();deadline=began+14000
            # Same seven HTTP workers, one shared account/rules and twenty symbol
            # metadata GETs as the actual consumer. No final admission or writes.
            with ThreadPoolExecutor(max_workers=11) as pool:
                account=pool.submit(gateway.account,deadline_ms=deadline)
                rules=gateway.start_shared_rules(not_before_ms=began,deadline_ms=deadline)
                def read(symbol):
                    try:
                        facts=gateway.prerequisites(symbol,deadline_ms=deadline,shared_rules=rules)
                        account.result(timeout=max(.001,(deadline-milliseconds())/1000))
                        return dict(symbol=symbol,ok=True,finished_at_ms=milliseconds())
                    except Exception as exc:
                        # Exception text excluded (may contain sensitive request data).
                        return dict(symbol=symbol,ok=False,error_type=type(exc).__name__,finished_at_ms=milliseconds())
                jobs=[pool.submit(read,s) for s in SYMBOLS]
                outcomes=[j.result(timeout=18) for j in jobs]
            cohorts.append(dict(index=index,started_at_ms=began,finished_at_ms=milliseconds(),outcomes=outcomes))
    finally:gateway.pool.shutdown(wait=True,cancel_futures=True)
    result=dict(schema_version='SuccessorPreparationGetDiagnosisV1',test_kind='READ_ONLY_ENGINEERING',
        at_utc=datetime.now(timezone.utc).isoformat(),cohorts=cohorts,reads=reads,
        metrics=gateway.client.read_metrics(),exchange_writes=0,policy_changed=False,
        successful_candidates=sum(o['ok'] for c in cohorts for o in c['outcomes']))
    path=root/'research_lab/reports'/('successor_preparation_get_diagnosis_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    atomic(path,result)
    print(json.dumps(dict(report=str(path),successful_candidates=result['successful_candidates'],
        failures=[r for r in reads if not r['ok']],slowest_reads=sorted(reads,key=lambda r:r['duration_ms'],reverse=True)[:8],
        exchange_writes=0)),flush=True)


if __name__=='__main__':main()

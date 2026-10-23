"""Real authenticated no-op config path with all exchange writes forbidden."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import time
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
from execution_layer_v4.successor_demo_consumer_v2 import read_failure_code


def main():
    root=Path('/srv/ai-server/trading')
    gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    request=gateway.client._request;reads=[];writes=[]
    def read_only(method,base,path,*args,**kwargs):
        if method.upper()!='GET':
            writes.append(path);raise RuntimeError('read_only_probe_blocks_configuration_write')
        reads.append(path);return request(method,base,path,*args,**kwargs)
    gateway.client._request=read_only
    rows=[]
    try:
        for symbol in ('ETHUSDT','DOGEUSDT'):
            start=time.monotonic();before=len(reads)
            try:result=gateway.configure(symbol,20)
            except Exception as exc:result=dict(status='FAILED',error_type=type(exc).__name__,read_error_code=read_failure_code(exc))
            rows.append(dict(symbol=symbol,duration_ms=round((time.monotonic()-start)*1000),
                logical_reads=len(reads)-before,result=result))
    finally:gateway.pool.shutdown(wait=True)
    passed=not writes and all(r['logical_reads']==1 and r['result'].get('status')=='VERIFIED_ALREADY_CONFIGURED'
        and r['result'].get('configuration_writes')==0 for r in rows)
    proof=dict(at_utc=datetime.now(timezone.utc).isoformat(),passed=passed,rows=rows,reads=reads,
        blocked_write_attempts=writes,exchange_writes=0,entry_orders_opened=0,
        gateway_sha=hashlib.sha256((root/'execution_layer_v4/successor_demo_gateway_v2.py').read_bytes()).hexdigest(),
        economic_validation=False)
    path=root/'research_lab/reports'/('successor_configure_exact_readonly_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps(dict(report=str(path),**proof)))
    if not passed:raise SystemExit(1)


if __name__=='__main__':main()

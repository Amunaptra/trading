"""Nine bounded authenticated Demo GET diagnostics; never log account payloads."""
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway, milliseconds


def main():
    root=Path('/srv/ai-server/trading')
    gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    rows=[]
    def measure(name,call):
        def run():
            started=time.monotonic();response=call()
            error=response.get('error');code=error.get('code') if isinstance(error,dict) else None
            if not isinstance(code,(str,int)) or len(str(code))>64:code=None
            return dict(endpoint=name,ok=response.get('ok') is True,
                http_status=response.get('http_status'),error_code=code,
                duration_ms=round((time.monotonic()-started)*1000),
                attempts=response.get('read_attempt_count'))
        return run
    try:
        for round_number in range(3):
            calls=dict(account=gateway.client.account,orders=gateway.client.open_orders,
                       algos=gateway.client.open_algo_orders)
            results,_=gateway.parallel({k:measure(k,v) for k,v in calls.items()},
                                       deadline_ms=milliseconds()+7400)
            rows.append(dict(round=round_number,results=results))
    finally:
        gateway.pool.shutdown(wait=True)
    proof=dict(at_utc=datetime.now(timezone.utc).isoformat(),rows=rows,
        read_metrics=gateway.client.read_metrics(),exchange_writes=0,
        raw_signed_requests_or_account_payloads_logged=False,full_stability_proven=False)
    path=root/'research_lab/reports'/('successor_boundary_reads_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(dict(report=str(path),**proof)))


if __name__=='__main__':main()

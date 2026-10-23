"""Read-only Demo config timing; never sets leverage/margin or opens an order."""
from datetime import datetime,timezone
import json
from pathlib import Path
import time
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,data,milliseconds
from execution_layer_v4.successor_demo_consumer_v2 import read_failure_code


def main():
    root=Path('/srv/ai-server/trading')
    gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    rows=[]
    try:
        for symbol in ('TRXUSDT','ETHUSDT','DOGEUSDT'):
            started=time.monotonic()
            try:
                with gateway.client.read_deadline(milliseconds()+4000):
                    result=data(gateway.client.demo_get('/fapi/v1/symbolConfig',{'symbol':symbol}))
                matches=[r for r in result if r.get('symbol')==symbol]
                if len(matches)!=1:raise ValueError('exact_symbol_config_required')
                row=matches[0]
                rows.append(dict(symbol=symbol,duration_ms=round((time.monotonic()-started)*1000),
                    margin_type=row.get('marginType'),leverage=row.get('leverage')))
            except Exception as exc:
                rows.append(dict(symbol=symbol,duration_ms=round((time.monotonic()-started)*1000),
                    error_type=type(exc).__name__,read_error_code=read_failure_code(exc)))
    finally:gateway.pool.shutdown(wait=True)
    proof=dict(at_utc=datetime.now(timezone.utc).isoformat(),rows=rows,exchange_writes=0,
        execution_source_changed=False,economic_validation=False)
    path=root/'research_lab/reports'/('successor_symbol_configuration_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(dict(report=str(path),**proof)))


if __name__=='__main__':main()

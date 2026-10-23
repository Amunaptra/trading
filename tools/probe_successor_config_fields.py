"""Read only authenticated Demo config fields; no orders or config writes."""
import json
from pathlib import Path
from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport


def main():
    root=Path('/srv/ai-server/trading')
    client=DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    for symbol in ('ATOMUSDT','BNBUSDT','ETHUSDT'):
        reply=client.demo_get('/fapi/v1/symbolConfig',{'symbol':symbol})
        rows=reply.get('data')
        safe=[{k:r.get(k) for k in ('symbol','marginType','leverage')}
              for r in rows if isinstance(r,dict)] if isinstance(rows,list) else None
        print(json.dumps(dict(symbol=symbol,ok=reply.get('ok'),http_status=reply.get('http_status'),
                              config=safe,exchange_writes=0)),flush=True)


if __name__=='__main__':main()

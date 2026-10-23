"""One authenticated Demo account GET, only bounded error/timing metadata."""
from datetime import datetime,timezone
import json
from pathlib import Path
import socket
import time
from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport


def main():
    root=Path('/srv/ai-server/trading')
    client=DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    started=time.monotonic()
    try:
        addresses=sorted({r[4][0] for r in socket.getaddrinfo('demo-fapi.binance.com',443,type=socket.SOCK_STREAM)})
        dns=dict(duration_ms=round((time.monotonic()-started)*1000),addresses=addresses)
    except OSError as exc:dns=dict(duration_ms=round((time.monotonic()-started)*1000),error_type=type(exc).__name__)
    started=time.monotonic();response=client.demo_get('/fapi/v2/account')
    code=(response.get('error') or {}).get('code') if isinstance(response.get('error'),dict) else None
    if not isinstance(code,(str,int)) or len(str(code))>64:code=None
    proof=dict(at_utc=datetime.now(timezone.utc).isoformat(),dns=dns,
        account_ok=response.get('ok') is True,http_status=response.get('http_status'),
        error_code=code,duration_ms=round((time.monotonic()-started)*1000),
        exchange_writes=0,raw_account_or_signed_request_logged=False)
    path=root/'research_lab/reports'/('successor_account_transport_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps(dict(report=str(path),**proof)))


if __name__=='__main__':main()

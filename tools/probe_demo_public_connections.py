"""Process-local DNS isolation for public HTTPS only; never send credentials."""
from datetime import datetime,timezone
import json
from pathlib import Path
import socket
import time
from unittest.mock import patch
import requests


def main():
    host='demo-fapi.binance.com'
    root=Path('/srv/ai-server/trading')
    resolved=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    addresses=sorted({item[4][0] for item in resolved})
    if not 1<=len(addresses)<=8:raise ValueError('bounded_dns_address_count_required')
    original=socket.getaddrinfo;results=[]
    for address in addresses:
        selected=[item for item in resolved if item[4][0]==address]
        def pinned(name,*args,**kwargs):
            return selected if name==host else original(name,*args,**kwargs)
        with requests.Session() as session:
            session.trust_env=False
            # Keep the hostname URL and normal TLS certificate validation.
            # No signed endpoint, API-key header, settings file or live patch.
            with patch.object(socket,'getaddrinfo',side_effect=pinned):
                for attempt in range(2):
                    began=time.perf_counter()
                    try:
                        response=session.get('https://'+host+'/fapi/v1/ticker/bookTicker',
                            params={'symbol':'ETHUSDT'},timeout=(1,3))
                        row=dict(ip=address,attempt=attempt+1,http_status=response.status_code,
                            body_bytes=len(response.content))
                    except requests.RequestException as exc:
                        row=dict(ip=address,attempt=attempt+1,error_type=type(exc).__name__)
                    row['seconds']=time.perf_counter()-began;results.append(row)
                    print(json.dumps(row),flush=True)
    result=dict(at_utc=datetime.now(timezone.utc).isoformat(),addresses=addresses,results=results,
        authenticated_requests=0,exchange_writes=0,live_dns_or_network_config_changed=False,
        tls_validation_preserved=True)
    report=root/'research_lab/reports'/('demo_public_connection_probe_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    report.write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(report=str(report))),flush=True)


if __name__=='__main__':main()

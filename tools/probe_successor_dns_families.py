"""Bounded A/AAAA path comparison. DNS only, no exchange HTTP or orders."""
from collections import Counter
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
from pathlib import Path
import secrets
import socket
import struct
import time


def query(server,kind):
    identity=secrets.randbelow(65536)
    name=b''.join(bytes([len(p)])+p.encode('ascii') for p in 'demo-fapi.binance.com'.split('.'))+b'\0'
    packet=struct.pack('!6H',identity,0x100,1,0,0,0)+name+struct.pack('!HH',kind,1)
    started=time.monotonic()
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.settimeout(1.5);sock.sendto(packet,(server,53))
            raw,peer=sock.recvfrom(4096)
        if len(raw)<12 or peer!=(server,53):raise ValueError('unexpected_dns_peer')
        reply,flags,questions,answers,_,_=struct.unpack('!6H',raw[:12])
        if reply!=identity or not flags&0x8000 or questions!=1:
            raise ValueError('unexpected_dns_reply')
        result=dict(ok=True,rcode=flags&15,answers=answers,truncated=bool(flags&0x200))
    except Exception as exc:result=dict(ok=False,error_type=type(exc).__name__)
    return dict(server=server,type='A' if kind==1 else 'AAAA',
                elapsed_ms=round((time.monotonic()-started)*1000),**result)


def main():
    from execution_layer_v4.src.successor_demo_dns_v2 import DemoResolver
    parser=argparse.ArgumentParser()
    parser.add_argument('--servers',nargs='+',choices=('192.168.100.254','8.8.8.8','8.8.4.4','4.4.4.4'),
        default=('192.168.100.254','8.8.8.8'))
    parser.add_argument('--fresh-os',action='store_true')
    args=parser.parse_args()
    root=Path('/srv/ai-server/trading');resolver=DemoResolver();rounds=[]
    for number in range(6):
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures=[pool.submit(query,server,kind) for server in args.servers for kind in (1,28)]
            rows=[f.result() for f in futures]
        started=time.monotonic()
        if args.fresh_os:resolver=DemoResolver()
        try:
            answers=resolver.resolve(1.5)
            os_result=dict(ok=True,address_families=dict(Counter('IPv4' if a[0]==socket.AF_INET else 'IPv6' for a in answers)))
        except Exception as exc:os_result=dict(ok=False,error_type=type(exc).__name__)
        rounds.append(dict(round=number+1,dns=rows,os_resolver=dict(os_result,
            elapsed_ms=round((time.monotonic()-started)*1000))))
        if number<5:time.sleep(1)
    summary={}
    for server in args.servers:
        for kind in ('A','AAAA'):
            rows=[r for round in rounds for r in round['dns'] if r['server']==server and r['type']==kind]
            summary[server+'/'+kind]=dict(samples=len(rows),failed=sum(not r['ok'] for r in rows),
                max_elapsed_ms=max(r['elapsed_ms'] for r in rows),
                rcodes=dict(Counter(str(r.get('rcode')) for r in rows if r['ok'])))
    proof=dict(status='COMPLETED',summary=summary,rounds=rounds,
        os_resolver_metrics=resolver.metrics(),exchange_requests=0,financial_writes=0,
        dns_configuration_changed=False,fresh_os_each_round=args.fresh_os)
    path=root/'research_lab/reports'/('successor_dns_families_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    with path.open('x') as stream:json.dump(proof,stream,indent=2)
    print(json.dumps(dict(report=str(path),summary=summary,metrics=resolver.metrics(),exchange_requests=0)))


if __name__=='__main__':main()

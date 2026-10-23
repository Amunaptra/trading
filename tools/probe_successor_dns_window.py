"""Bounded read-only observation of canonical DemoResolver; no order API calls."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import time


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--seconds',type=int,choices=(60,180),default=60)
    args=parser.parse_args()
    from execution_layer_v4.src.successor_demo_dns_v2 import DemoResolver
    root=Path('/srv/ai-server/trading');source=root/'execution_layer_v4/src/successor_demo_dns_v2.py'
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    report=root/'research_lab/reports'/('successor_dns_window_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    resolver=DemoResolver();started=time.monotonic();samples=[]
    proof=dict(status='RUNNING',duration_seconds=args.seconds,source_sha256=digest,
               exchange_requests=0,financial_writes=0,canonical_source_changed=False)
    def publish():
        pending=report.with_name(report.name+'.pending')
        pending.write_text(json.dumps(dict(proof,samples=samples,metrics=resolver.metrics()),indent=2))
        pending.replace(report)
    publish();print(json.dumps(dict(report=str(report),status='RUNNING')),flush=True)
    while time.monotonic()-started<args.seconds:
        begin=time.monotonic()
        try:
            addresses=resolver.resolve(1.5);result=dict(ok=True,address_count=len(addresses))
        except OSError as exc:
            result=dict(ok=False,error_type=type(exc).__name__)
        result.update(at_ms=int(time.time()*1000),elapsed_ms=round((time.monotonic()-begin)*1000),metrics=resolver.metrics())
        samples.append(result);publish()
        delay=min(3.,max(0.,args.seconds-(time.monotonic()-started)))
        if delay:time.sleep(delay)
    proof.update(status='COMPLETED',source_unchanged=hashlib.sha256(source.read_bytes()).hexdigest()==digest,
                 max_resolve_ms=max(x['elapsed_ms'] for x in samples),failed_samples=sum(not x['ok'] for x in samples))
    publish();print(json.dumps(dict(report=str(report),**proof,metrics=resolver.metrics())),flush=True)

if __name__=='__main__':main()

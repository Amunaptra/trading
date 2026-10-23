"""Bounded one-off observation of actual runtime evidence; no exchange calls."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import time
from tools.verify_successor_full_universe import verify,bounded_load


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--seconds',type=int,choices=(180,900),default=900)
    args=parser.parse_args();root=Path('/srv/ai-server/trading')
    started=time.monotonic();stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    report=root/'research_lab/reports'/('successor_runtime_stability_'+stamp+'.json')
    samples=[];first=None;last=None;resets=0
    sources=('execution_layer_v4/successor_demo_consumer_v2.py',
             'execution_layer_v4/successor_demo_gateway_v2.py',
             'execution_layer_v4/src/successor_demo_dns_v2.py',
             'execution_layer_v4/config/settings.json',
             'execution_layer_v4/config/successor_demo_activation_v2.json')
    hashes={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in sources}
    proof=dict(status='RUNNING',duration_seconds=args.seconds,exchange_requests=0,
        financial_writes=0,source_hashes=hashes,process_resets_inferred=0)
    def publish():
        pending=report.with_name(report.name+'.pending')
        pending.write_text(json.dumps(dict(proof,samples=samples),indent=2));pending.replace(report)
    publish();print(json.dumps(dict(report=str(report),status='RUNNING')),flush=True)
    while time.monotonic()-started<args.seconds:
        begin=time.monotonic();row=dict(at_ms=int(time.time()*1000))
        try:
            result=verify(root,require_active=True)
            consumer=bounded_load(root/'execution_layer_v4/runtime/successor_demo_consumer_v2.json')
            metrics=consumer.get('demo_read_metrics') or {};dns=metrics.get('dns') or {}
            values=dict(requests=metrics.get('requests'),retries=metrics.get('retries'),
                        deadline_exhausted=metrics.get('deadline_exhausted'),
                        dns_lookups=dns.get('lookups'),dns_timeouts=dns.get('wait_timeouts'),
                        dns_failures=dns.get('lookup_failures'))
            if any(type(v) is not int or v<0 for v in values.values()):
                raise ValueError('runtime_metric_schema_incomplete')
            if last and any(values[k]<last[k] for k in values):resets+=1
            if first is None:first=values
            last=values
            row.update(accepted=result['accepted'],failed_checks=[k for k,v in result['checks'].items() if not v],
                monitored=result['monitored_count'],context_ready=result['context_ready_count'],
                pending_history_repairs=len(result['pending_history_repairs']),metrics=values,
                consumer_at_ms=consumer.get('generated_at_ms'))
        except Exception as exc:
            row.update(accepted=False,error_type=type(exc).__name__)
        row['observation_elapsed_ms']=round((time.monotonic()-begin)*1000)
        samples.append(row);proof['process_resets_inferred']=resets;publish()
        delay=min(5,max(0,args.seconds-(time.monotonic()-started)))
        if delay:time.sleep(delay)
    proof.update(status='COMPLETED',failed_samples=sum(not r['accepted'] for r in samples),
                 first_metrics=first,last_metrics=last,
                 metric_deltas={k:last[k]-first[k] for k in first} if first and last and not resets else None,
                 source_unchanged=all(hashlib.sha256((root/p).read_bytes()).hexdigest()==h for p,h in hashes.items()))
    publish();print(json.dumps(dict(report=str(report),**proof)),flush=True)


if __name__=='__main__':main()

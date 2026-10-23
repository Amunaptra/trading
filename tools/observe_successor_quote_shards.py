"""Bounded runtime stability evidence; report only, no orders/config/restarts."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples',type=int,default=30)
    parser.add_argument('--interval',type=int,default=10)
    args=parser.parse_args()
    if not 2<=args.samples<=120 or not 2<=args.interval<=30:raise ValueError('bounded_observation_required')
    root=Path('/srv/ai-server/trading')
    runtime=root/'execution_layer_v4/runtime/successor_demo_consumer_v2.json'
    samples=[]
    for index in range(args.samples):
        d=json.loads(runtime.read_text());q=d['demo_quotes'];now=int(time.time()*1000)
        sample=dict(observed_at_ms=now,runtime_age_ms=now-d['generated_at_ms'],
            process_started_at_ms=d['counters']['started_at_ms'],state=d['state'],
            orders_enabled=d['orders_enabled'],quote_symbols=q['symbol_count'],
            connections=q.get('connection_count'),connected=q.get('connected_connection_count'),
            fresh=q['fresh_symbol_count'],reconnects=q['reconnects'],rejected_events=q['rejected_events'],
            shard_last_accepted_age_ms=[now-s['last_accepted_at_ms'] if s.get('last_accepted_at_ms') else None
                for s in q.get('shards',[])],error=q.get('error_type'))
        samples.append(sample);print(json.dumps(sample),flush=True)
        if index+1<args.samples:time.sleep(args.interval)
    same_process=len({s['process_started_at_ms'] for s in samples})==1
    report=dict(at_utc=datetime.now(timezone.utc).isoformat(),kind='RUNTIME_OBSERVATION_NOT_ECONOMIC_VALIDATION',
        samples=samples,same_consumer_process=same_process,
        reconnect_delta=samples[-1]['reconnects']-samples[0]['reconnects'] if same_process else None,
        min_fresh=min(s['fresh'] for s in samples),max_fresh=max(s['fresh'] for s in samples),
        all_connections_up=all(s['connections']==s['connected'] for s in samples),
        scope_unchanged=all(s['quote_symbols']==456 for s in samples),
        overall_goal_complete=False,exchange_writes=0)
    path=root/'research_lab/reports'/('successor_quote_shards_observation_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    atomic(path,report);print(json.dumps(dict(report=str(path),summary={k:v for k,v in report.items() if k!='samples'})),flush=True)


if __name__=='__main__':main()

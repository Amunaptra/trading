"""Bounded capacity64 evidence and paused singleton-child refresh only."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import math
import subprocess
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
MANAGER='ix-trading-v4-manager-1'
RUNTIME=ROOT/'research_lab/runtime/entry_v2_coverage'
POLICY=ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json'
CONSUMER=ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json'

def read(path,limit=1048576):
    if not path.exists():return {}
    if path.stat().st_size>limit:raise ValueError('bounded_evidence_file_too_large')
    return json.loads(path.read_text())

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--refresh-child',action='store_true')
    parser.add_argument('--report',action='store_true')
    args=parser.parse_args()
    if args.refresh_child:
        p=read(POLICY,16384);c=read(CONSUMER)
        if p.get('orders_enabled') is not False or c.get('active_reservations'):
            raise ValueError('child_refresh_requires_disabled_entries_and_no_active_claims')
        exact=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root','/srv/ai-server/trading']
        script=('import os,signal,json; from pathlib import Path; expected='+repr(exact)+'; found=[]; '
                '\nfor p in Path("/proc").iterdir():\n'
                ' if not p.name.isdigit():continue\n'
                ' try: parts=(p/"cmdline").read_bytes().decode().rstrip("\\0").split("\\0")\n'
                ' except (OSError,UnicodeError):continue\n'
                ' if parts==expected:found.append(int(p.name))\n'
                'if len(found)>1:raise ValueError("multiple_consumer_owners")\n'
                'for pid in found:os.kill(pid,signal.SIGTERM)\n'
                'print(json.dumps({"terminated_exact_child_count":len(found)}))')
        subprocess.run(['docker','exec',MANAGER,'python3','-c',script],check=True)
        # Established manager also starts this child; its singleton lock admits
        # exactly one owner. Do not restart manager or protection/lifecycle.
        time.sleep(2)
        subprocess.run(['docker','exec','-d','-w','/srv/ai-server/trading',MANAGER,*exact],check=True)
        print(json.dumps({'child_refresh_requested':True,'manager_restarted':False}))
        return
    source=read(RUNTIME/'status.json');consumer=read(CONSUMER)
    source['observed_at_utc']=datetime.now(timezone.utc).isoformat()
    containers=json.loads(subprocess.check_output(['docker','inspect','ix-trading-entry-v2-feed-1',MANAGER,'ix-trading-v4-ui-1'],text=True))
    info=[dict(name=r['Name'].lstrip('/'),started=r['State']['StartedAt'],
               running=r['State']['Running'],oom=r['State']['OOMKilled'],restarts=r['RestartCount'],
               memory_limit=r['HostConfig']['Memory'],nano_cpus=r['HostConfig']['NanoCpus']) for r in containers]
    latest=source.get('latest_results',{})
    delays=sorted(r['close_to_evaluation_ms'] for r in latest.values()
                  if type(r.get('close_to_evaluation_ms')) is int)
    closes={r.get('close_time') for r in latest.values()}
    metrics=dict(evaluated_symbols=len(latest),distinct_close_count=len(closes),
                 max_close_to_evaluation_ms=max(delays) if delays else None,
                 p95_close_to_evaluation_ms=delays[max(0,math.ceil(.95*len(delays))-1)] if delays else None,
                 source_snapshot_bytes=(RUNTIME/'status.json').stat().st_size,
                 pending_history_count=len(source.get('pending_history_repairs',{})))
    value=dict(observed_at_utc=source['observed_at_utc'],source=source,consumer=consumer,containers=info,metrics=metrics,
               policy={k:read(POLICY,16384).get(k) for k in ('mode','orders_enabled','membership_sha256','membership_path')},
               stats=subprocess.check_output(['docker','stats','--no-stream','--format','{{.Name}} {{.MemUsage}} {{.CPUPerc}} {{.PIDs}}','ix-trading-entry-v2-feed-1'],text=True).strip())
    if args.report:
        target=ROOT/'research_lab/reports/successor_coverage64_live.json'
        pending=target.with_suffix('.pending');pending.write_text(json.dumps(value,indent=2));pending.replace(target)
    print(json.dumps({k:value[k] for k in ('observed_at_utc','policy','containers','stats','metrics')}|dict(
        source_summary={k:source.get(k) for k in ('health_state','health_reasons','generated_at_ms','membership_sha256','counters','audit','pending_history_repairs','missing_context_symbols','missing_current_closed_symbols')},
        admission=source.get('admission'),market={k:source.get('market_scheduler',{}).get(k) for k in ('inflight','pending','counters')},
        symbols=len(source.get('symbols',[])),consumer=consumer)))

if __name__=='__main__':main()

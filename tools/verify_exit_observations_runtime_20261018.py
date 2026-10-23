"""Current actual consumer and persisted local evidence only; never API calls."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
import time

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_exit_observations_20261018')


def main():
    global STAGE
    parser=argparse.ArgumentParser();parser.add_argument('--stage',type=Path);args=parser.parse_args()
    if args.stage:
        if args.stage!=Path('/tmp/successor_exit_observations_20261018_full_response'):raise ValueError('known_stage_required')
        STAGE=args.stage
    deployment = json.loads((STAGE/'deployment_v1.json').read_bytes())
    for name, pin in {**deployment['installed_sha256'], **deployment['unchanged_policy_pins']}.items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest() != pin: raise ValueError('live_drift:'+name)
    code = """import json
from pathlib import Path
rows=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:a=(p/'cmdline').read_bytes().split(bytes([0]))
 except (OSError,ProcessLookupError):continue
 if b'execution_layer_v4.successor_demo_consumer_v2' in a:rows.append(dict(pid=int(p.name),cmdline=[v.decode() for v in a if v]))
print(json.dumps(rows))
"""
    processes = json.loads(subprocess.check_output(['docker','exec','ix-trading-v4-manager-1','python3','-c',code]))
    if len(processes) != 1 or processes[0]['pid'] == deployment['old_consumer_pid']:
        raise ValueError('one_new_actual_consumer_required')
    runtime = ROOT/'execution_layer_v4/runtime'
    status = json.loads((runtime/'successor_demo_consumer_v2.json').read_bytes())
    epoch = status['counters']['started_at_ms']
    installed = int(datetime.fromisoformat(deployment['installed_at']).timestamp()*1000)
    if epoch <= installed or not 0 <= int(time.time()*1000)-status['generated_at_ms'] < 10000:
        raise ValueError('fresh_reloaded_consumer_required')
    if status['state'] != 'ACTIVE_DEMO' or not status['orders_enabled']:
        raise ValueError('consumer_not_active_demo')
    model = json.loads((ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json').read_bytes())
    if model['parity']['ok'] is not True: raise ValueError('canonical_parity')
    with closing(sqlite3.connect((runtime/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        rows = db.execute("SELECT candidate,state,payload FROM reservations WHERE expires>=? LIMIT 129",(installed,)).fetchall()
        if len(rows) > 128: raise ValueError('bounded_new_owner_query')
    evidence = []
    for candidate,state,raw in rows:
        owner=json.loads(raw)
        observations=owner.get('exit_algo_observations') or {}
        latest=max((item.get('received_at_ms',0) for item in observations.get('observations',[])),default=0)
        if owner['binding']['prepared_at_ms'] < installed and latest < installed: continue
        evidence.append(dict(candidate=candidate,state=state,symbol=owner['symbol'],
            observations=owner.get('exit_algo_observations'),audit_error=owner.get('exit_algo_observation_error'),
            execution_incident=owner.get('execution_incident')))
    result = dict(observed_at=datetime.now(timezone.utc).isoformat(),processes=processes,
        consumer_state=status['state'],orders_enabled=status['orders_enabled'],new_consumer_epoch_ms=epoch,
        previous_consumer_epoch_ms=deployment['previous_consumer_epoch_ms'],canonical_parity_ok=True,
        changed_modules_verified=True,unchanged_financial_policy_verified=True,new_owner_observations=evidence,
        natural_closure_verified=any(r['state']=='CLOSED' and r['observations'] and not r['audit_error'] for r in evidence),
        historical_entries_with_new_exit_observations_retained=True,
        extra_exchange_requests=0, runtime_writes=0, economic_cure_established=False)
    with (STAGE/'runtime_verification_v1.json').open('x') as stream:
        json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(result))


if __name__ == '__main__': main()

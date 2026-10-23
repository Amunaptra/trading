"""Read-only bounded process/runtime proof after the guarded paired rollout."""
import argparse
import hashlib
import json
from pathlib import Path
import time

ROOT=Path('/srv/ai-server/trading')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--backup',type=Path,required=True);args=parser.parse_args()
    if not args.backup.resolve().is_relative_to(ROOT/'backups'):raise ValueError('backup_scope')
    deployment=json.loads((args.backup/'deployment.json').read_bytes())
    if deployment['applied'] is not True:raise ValueError('deployment_not_applied')
    for name,(_,expected) in deployment['paired_versions'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=expected:raise ValueError('code_drift')
    for name,expected in deployment['unchanged_files'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=expected:raise ValueError('policy_drift')
    status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_bytes())
    now=time.time_ns()//1000000
    if not 0<=now-status['generated_at_ms']<5000:raise ValueError('runtime_stale')
    if (status['state']!='ACTIVE_DEMO' or status['orders_enabled'] is not True
            or status['counters']['started_at_ms']<=deployment['stopped_at_ms']
            or any(r['recovery_required'] for r in status['active_reservations'])):
        raise ValueError('new_active_safe_runtime_required')
    found=[]
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:cmd=(proc/'cmdline').read_bytes()
        except (FileNotFoundError,PermissionError,ProcessLookupError):continue
        if b'\x00-m\x00execution_layer_v4.successor_demo_consumer_v2\x00' in cmd:found.append(int(proc.name))
    if len(found)!=1 or found[0]==deployment['old_container_pid']:raise ValueError('new_singleton_required')
    proof=dict(verified_at_ms=now,new_container_pid=found[0],started_at_ms=status['counters']['started_at_ms'],
        runtime_state=status['state'],paired_versions=deployment['paired_versions'],unchanged_files=deployment['unchanged_files'],
        active_reservations=status['active_reservations'],counters=status['counters'],latest_batch=status.get('latest_batch'),
        activation_verified=True,exchange_protection_freshly_verified=False,
        scheduling_natural_evidence_verified=False,economic_cure='OPEN')
    with (args.backup/'activation_verify.json').open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(proof,sort_keys=True))

if __name__=='__main__':main()

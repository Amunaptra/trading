"""Inside trading container only: stop idle singleton, manager relaunches it.

The existing V4 shared write lock excludes every entry/config/protection write.
Never terminate a consumer with an unsafe reservation or pending preparation.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import sqlite3
import time
ROOT=Path('/srv/ai-server/trading')


def main():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not args.output.resolve().is_relative_to(ROOT/'backups') or args.output.exists():
        raise ValueError('new_backup_proof_path_required')
    code=ROOT/'execution_layer_v4/successor_demo_consumer_v2.py'
    if hashlib.sha256(code.read_bytes()).hexdigest()!='47bafd47cfc86f61a43750522bc9987782a5afc035f758cf5650906e45abd338':
        raise ValueError('deployed_version_drift')
    now=time.time_ns()//1000000;phase=now%300000
    if not 25000<phase<275000:raise ValueError('outside_idle_reload_corridor')
    with open('/tmp/execution-layer-v4-write.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_bytes())
        if (not 0<=now-status['generated_at_ms']<5000 or status['state']!='ACTIVE_DEMO'
            or status['orders_enabled'] is not True or status['counters']['initial_read_pending_jobs']!=0):
            raise ValueError('fresh_idle_consumer_required')
        ledger=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
        with sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True) as db:
            db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
            rows=[(state,json.loads(payload)) for state,payload in db.execute(
                "SELECT state,payload FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED')")]
        if any(state!='FILLED' or not row.get('verified_protection') or row.get('protection_verification_failed')
            or row.get('emergency_exit_attempted') for state,row in rows):raise ValueError('unsafe_or_inflight_reservation')
        found=[]
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():continue
            try:cmd=(proc/'cmdline').read_bytes()
            except (FileNotFoundError,PermissionError,ProcessLookupError):continue
            if b'\x00-m\x00execution_layer_v4.successor_demo_consumer_v2\x00' in cmd:
                found.append((int(proc.name),cmd))
        if len(found)!=1:raise ValueError('exact_singleton_process_required')
        pid,cmd=found[0]
        if (Path('/proc')/str(pid)/'cmdline').read_bytes()!=cmd:raise ValueError('pid_identity_changed')
        # All consumer exchange writes are under the held lock. Existing
        # manager/SL/TP/profit-lock loop is NOT terminated or restarted.
        os.kill(pid,signal.SIGTERM)
        until=time.monotonic()+5
        while (Path('/proc')/str(pid)/'cmdline').exists() and time.monotonic()<until:
            try:
                if not (Path('/proc')/str(pid)/'cmdline').read_bytes():break
            except FileNotFoundError:break
            time.sleep(.05)
        proof=dict(old_container_pid=pid,stopped_at_ms=time.time_ns()//1000000,stopped_only_idle_consumer=True,shared_write_lock_held=True,
            protected_recorded_positions=len(rows),manager_or_collector_restarted=False,
            exchange_protection_freshly_verified=False,activation_complete=False)
        with args.output.open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
        print(json.dumps(proof))


if __name__=='__main__':main()

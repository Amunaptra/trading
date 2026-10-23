"""Container-only, paired code rollout under the existing V4 write lock.

No exchange calls, authority edits or service/App restart. Default is read-only
preflight; --apply requires exact idle singleton and preserves both old modules.
"""
from datetime import datetime,timezone
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import py_compile
import shutil
import signal
import sqlite3
import time

ROOT=Path('/srv/ai-server/trading')
STAGE=Path('/tmp/successor_ready_integration_20261013')
VERSIONS={
    'execution_layer_v4/successor_demo_consumer_v2.py':(
        '47bafd47cfc86f61a43750522bc9987782a5afc035f758cf5650906e45abd338',
        '7667bee5c7b8b63a888a46ac6bf8e8e32905037202c896cb1a8f98089820e81a'),
    'execution_layer_v4/src/successor_batch_v2.py':(
        '37956496735cfb896c28193aa1da227c1ed7013709e78b489071056573ea253b',
        '0af5d73670c3ea0ac2187ed2b2434896a3a3ebf1350007ff009001fe59504fb8')}
UNCHANGED=(
    'research_lab/cpc_successor_v1/entry_window_v2.py',
    'research_lab/config/cpc_successor_entry_window_v2.json',
    'research_lab/config/cpc_successor_operator_limits_v2.json',
    'execution_layer_v4/config/settings.json',
    'execution_layer_v4/config/successor_demo_activation_v2.json')

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def singleton():
    found=[]
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:cmd=(proc/'cmdline').read_bytes()
        except (FileNotFoundError,PermissionError,ProcessLookupError):continue
        if b'\x00-m\x00execution_layer_v4.successor_demo_consumer_v2\x00' in cmd:
            found.append((int(proc.name),cmd))
    if len(found)!=1:raise ValueError('exact_singleton_required')
    return found[0]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true')
    parser.add_argument('--rollback',type=Path);args=parser.parse_args()
    source=STAGE;versions=VERSIONS
    if args.rollback is not None:
        if not args.rollback.resolve().is_relative_to(ROOT/'backups'):raise ValueError('rollback_scope')
        original=json.loads((args.rollback/'deployment.json').read_bytes())
        if original.get('applied') is not True or original['paired_versions']!={k:list(v) for k,v in VERSIONS.items()}:
            raise ValueError('original_pair_backup_required')
        source=args.rollback;versions={k:(new,old) for k,(old,new) in VERSIONS.items()}
    for name,(old,new) in versions.items():
        if sha(ROOT/name)!=old or sha(source/name)!=new:raise ValueError('version_drift:'+name)
        if (ROOT/name).with_name(Path(name).name+'.ready_pending').exists():raise ValueError('pending_collision')
        py_compile.compile(str(source/name),doraise=True)
    pinned={name:sha(ROOT/name) for name in UNCHANGED}
    if pinned[UNCHANGED[0]]!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':
        raise ValueError('native_drift')
    with open('/tmp/execution-layer-v4-write.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        now=time.time_ns()//1000000
        if not 25000<now%300000<275000:raise ValueError('outside_idle_reload_corridor')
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
        pid,cmd=singleton()
        proof=dict(preflight_at_ms=now,old_container_pid=pid,recorded_protected_positions=len(rows),
            paired_versions=versions,unchanged_files=pinned,collector_or_manager_restarted=False,
            exchange_protection_freshly_verified=False,activation_verified=False,applied=False)
        if not args.apply:print(json.dumps(proof,sort_keys=True));return
        if any(sha(ROOT/name)!=old for name,(old,_) in versions.items()) or any(sha(ROOT/n)!=v for n,v in pinned.items()):
            raise ValueError('prewrite_drift')
        if (Path('/proc')/str(pid)/'cmdline').read_bytes()!=cmd:raise ValueError('pid_identity_changed')
        prefix='successor_ready_cohort_rollback_' if args.rollback is not None else 'successor_ready_cohort_'
        backup=ROOT/'backups'/(prefix+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir()
        for name in versions:
            saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,saved)
        installed=[]
        try:
            for name,(_,new) in versions.items():
                dst=ROOT/name;pending=dst.with_name(dst.name+'.ready_pending')
                shutil.copy2(source/name,pending)
                if sha(pending)!=new:raise ValueError('copy_checksum')
                os.replace(pending,dst);installed.append(name);py_compile.compile(str(dst),doraise=True)
            if any(sha(ROOT/n)!=v for n,v in pinned.items()):raise ValueError('config_drift')
            os.kill(pid,signal.SIGTERM)
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                try:remaining=(Path('/proc')/str(pid)/'cmdline').read_bytes()
                except FileNotFoundError:remaining=b''
                if not remaining:break
                time.sleep(.05)
            else:raise ValueError('old_idle_consumer_not_stopped')
        except BaseException:
            # The shared lock is still held; manager's new worker cannot POST.
            for name in installed:
                dst=ROOT/name;pending=dst.with_name(dst.name+'.ready_pending')
                shutil.copy2(backup/name,pending);os.replace(pending,dst)
            raise
        proof.update(applied=True,backup=str(backup),stopped_at_ms=time.time_ns()//1000000,
            stopped_only_idle_consumer=True,shared_write_lock_held=True)
        with (backup/'deployment.json').open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
        print(json.dumps(proof,sort_keys=True))

if __name__=='__main__':main()

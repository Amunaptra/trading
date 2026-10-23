"""Exact-code, no-restart rollout under the existing V4 lock. Default preflight."""
import argparse
from datetime import datetime,timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import py_compile
import shutil
import sqlite3
import time

ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/successor_exit_fee_20261014')
MODULE='execution_layer_v4/profit_lock_mirror_once.py'
OLD='bafbb3b9ac6cd21c204cc0d38428e8ed908ac9d551fbf16062335f497f082ae4'
NEW='3f14b9e0de1a553aa39cfc5df9af08374d19440beffc0ffdc92191ec922cad01'
PINS={'execution_layer_v4/config/settings.json':'a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690',
    'research_lab/cpc_successor_v1/entry_window_v2.py':'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
    'execution_layer_v4/successor_demo_consumer_v2.py':'7667bee5c7b8b63a888a46ac6bf8e8e32905037202c896cb1a8f98089820e81a',
    'execution_layer_v4/src/successor_batch_v2.py':'0af5d73670c3ea0ac2187ed2b2434896a3a3ebf1350007ff009001fe59504fb8'}


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');p.add_argument('--rollback',type=Path)
    args=p.parse_args();target=ROOT/MODULE;source=STAGE/MODULE;old,new=OLD,NEW
    if args.rollback:
        saved=args.rollback.resolve()
        if not saved.is_relative_to(ROOT/'backups'):raise ValueError('backup_scope')
        receipt=json.loads((saved/'deployment.json').read_bytes())
        if receipt.get('new_sha256')!=NEW or receipt.get('old_sha256')!=OLD or not receipt.get('applied'):
            raise ValueError('exact_original_backup')
        source=saved/MODULE;old,new=NEW,OLD
    else:
        tested=json.loads((STAGE/'test_receipt.json').read_bytes())
        if tested['tests']!=37 or tested['skipped'] or tested['tested_module_sha256']!=NEW:
            raise ValueError('staged_linux_test_receipt')
    if sha(target)!=old or sha(source)!=new:raise ValueError('code_drift')
    py_compile.compile(str(source),doraise=True)
    if any(sha(ROOT/n)!=v for n,v in PINS.items()):raise ValueError('source_or_settings_drift')
    settings=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_bytes())
    if settings.get('base_url','https://demo-fapi.binance.com').rstrip('/')!='https://demo-fapi.binance.com':
        raise ValueError('demo_only')
    # Open the already existing lock without O_CREAT in sticky /tmp. Linux
    # protected_regular may reject root's append/create open on another UID's
    # lock; do not change permissions, replace it or create a second namespace.
    with open('/tmp/execution-layer-v4-write.lock','r+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        now=time.time_ns()//1000000
        if not 25000<now%300000<275000:raise ValueError('reserved_entry_corridor')
        consumer=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_bytes())
        if (not 0<=now-consumer['generated_at_ms']<5000 or consumer['state']!='ACTIVE_DEMO'
                or consumer['orders_enabled'] is not True or consumer['counters']['initial_read_pending_jobs']):
            raise ValueError('fresh_idle_demo_consumer')
        proof=dict(old_sha256=old,new_sha256=new,unchanged_pins=PINS,restarted=False,
            exchange_requests=0,applied=False,rollback=bool(args.rollback))
        ledger=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
        with sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True) as db:
            db.execute('PRAGMA query_only=ON')
            proof['inherited_reservation_ids']=[row[0] for row in db.execute(
                "SELECT candidate FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED') ORDER BY candidate")]
        if not args.apply:print(json.dumps(proof));return
        if sha(target)!=old or any(sha(ROOT/n)!=v for n,v in PINS.items()):raise ValueError('prewrite_drift')
        backup=ROOT/'backups'/('profit_lock_fee_profile_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        saved=backup/MODULE;saved.parent.mkdir(parents=True);shutil.copy2(target,saved)
        pending=target.with_name(target.name+'.fee_profile_pending')
        if pending.exists():raise ValueError('pending_collision')
        shutil.copy2(source,pending);stat=target.stat();os.chown(pending,stat.st_uid,stat.st_gid)
        if sha(pending)!=new:raise ValueError('pending_hash')
        pending.replace(target)
        proof.update(applied=True,backup=str(backup),applied_at_ms=now)
        with (backup/'deployment.json').open('x',encoding='utf-8') as f:json.dump(proof,f,sort_keys=True,indent=2)
        print(json.dumps(proof))


if __name__=='__main__':main()

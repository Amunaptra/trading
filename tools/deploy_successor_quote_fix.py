"""Scoped code upgrade: paused Demo, hash checked backup, no ledger restore."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import time

ROOT=Path('/srv/ai-server/trading')
FILES=('execution_layer_v4/successor_demo_consumer_v2.py',
       'execution_layer_v4/successor_demo_gateway_v2.py',
       'execution_layer_v4/src/successor_demo_quotes_v2.py',
       'execution_layer_v4/src/successor_attempts_v2.py',
       'execution_layer_v4/tests/test_successor_demo_quotes_v2.py',
       'execution_layer_v4/tests/test_successor_consumer_batch_v2.py')
POLICY=ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def refresh():
    expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
    found=[]
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:parts=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
        except (OSError,UnicodeError):continue
        if parts==expected:found.append(int(proc.name))
    if not 1<=len(found)<=3:raise ValueError('bounded_exact_consumer_required')
    for pid in found:os.kill(pid,signal.SIGTERM)
    return found


def main():
    from execution_layer_v4.successor_demo_consumer_v2 import atomic,Consumer,unsafe_reservation
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.src.successor_dispatch_v2 import validate_activation
    from tools.repair_successor_velvet_incident import maintenance_lock
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('backup','install','enable','refresh'))
    parser.add_argument('--backup',type=Path);parser.add_argument('--stage',type=Path)
    args=parser.parse_args()
    with maintenance_lock():
        ledger=SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
        if ledger.active():raise ValueError('flat_ledger_required_for_scoped_refresh')
        policy=json.loads(POLICY.read_text())
        if args.mode=='backup':
            backup=ROOT/'backups'/('successor_quote_fix_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir()
            hashes={}
            for name in FILES:
                hashes[name]=sha(ROOT/name)
                if hashes[name]:
                    target=backup/name;target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(ROOT/name,target)
            shutil.copy2(POLICY,backup/'activation.json')
            atomic(backup/'before.json',dict(hashes=hashes,activation=policy))
            policy['orders_enabled']=False;atomic(POLICY,policy)
            print(json.dumps(dict(backup=str(backup),orders_enabled=False,hashes=hashes)))
            return
        if not args.backup or args.backup.resolve().parent!=(ROOT/'backups').resolve():raise ValueError('exact_backup_required')
        before=json.loads((args.backup/'before.json').read_text())
        if policy.get('orders_enabled') is not False:raise ValueError('paused_policy_required')
        if args.mode=='refresh':
            print(json.dumps(dict(refreshed=refresh())));return
        if args.mode=='install':
            for name in FILES:
                if sha(ROOT/name)!=before['hashes'][name]:raise ValueError('concurrent_edit:'+name)
                if not (args.stage/name).is_file():raise ValueError('missing_stage:'+name)
            for name in FILES:
                target=ROOT/name;target.parent.mkdir(parents=True,exist_ok=True)
                pending=target.with_name(target.name+'.quote-stage')
                shutil.copy2(args.stage/name,pending);pending.replace(target)
            print(json.dumps(dict(installed=list(FILES),backup=str(args.backup),refreshed=refresh())))
            return
        consumer=Consumer(ROOT)
        if any(unsafe_reservation(r) for r in consumer.ledger.active()):raise ValueError('unsafe_no_enable')
        changed=dict(policy,orders_enabled=before['activation']['orders_enabled'])
        if changed!=before['activation']:raise ValueError('execution_policy_changed_no_enable')
        validate_activation(changed,consumer.limits,consumer.membership,consumer.entry_policy)
        status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        if (int(time.time()*1000)-status['generated_at_ms']>5000
                or not status.get('demo_quotes',{}).get('connected')):
            raise ValueError('fresh_connected_consumer_required')
        atomic(POLICY,changed)
        print(json.dumps(dict(orders_enabled=changed['orders_enabled'],policy_unchanged=True)))


if __name__=='__main__':main()

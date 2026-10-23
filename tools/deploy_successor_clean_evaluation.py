"""Scoped clean evaluation deployment. No exchange calls or financial deletes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import time
from datetime import datetime, timezone

ROOT=Path('/srv/ai-server/trading')
FILES=(
 'execution_layer_v4/src/successor_evaluation_v2.py',
 'execution_layer_v4/src/successor_reservations_v2.py',
 'execution_layer_v4/sync_closed_trades_once.py',
 'execution_layer_v4/materialize_closed_trades_duckdb.py',
 'execution_layer_v4/ui/app.py',
 'execution_layer_v4/tests/test_successor_evaluation_v2.py',
)
POLICY=ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None

def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    parser=argparse.ArgumentParser(); parser.add_argument('mode',choices=('backup','install','project','refresh-child','enable'))
    parser.add_argument('--backup',type=Path); parser.add_argument('--stage',type=Path); args=parser.parse_args()
    if args.mode=='backup':
        with maintenance_lock():
            policy=json.loads(POLICY.read_text())
            backup=ROOT/'backups'/('successor_clean_evaluation_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir()
            hashes={}
            for name in FILES+('execution_layer_v4/config/successor_demo_activation_v2.json',
                               'execution_layer_v4/config/successor_evaluation_v2.json',
                               'execution_layer_v4/runtime/closed_trades.jsonl',
                               'research_lab/reports/v4_closed_trades_db_read_model.json'):
                hashes[name]=sha(ROOT/name)
                if hashes[name]:
                    dest=backup/name; dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,dest)
            with sqlite3.connect(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3') as source:
                with sqlite3.connect(backup/'reservations_evidence.sqlite3') as target: source.backup(target)
            atomic(backup/'before.json',dict(hashes=hashes,orders_enabled=policy['orders_enabled']))
            policy['orders_enabled']=False; atomic(POLICY,policy)
            print(json.dumps(dict(backup=str(backup),hashes=hashes,orders_enabled=False)))
        return
    if not args.backup or args.backup.resolve().parent!=(ROOT/'backups').resolve(): raise ValueError('exact_backup_required')
    before=json.loads((args.backup/'before.json').read_text())
    if args.mode=='install':
        with maintenance_lock():
            if json.loads(POLICY.read_text())['orders_enabled']: raise ValueError('must_pause')
            for name in FILES:
                if sha(ROOT/name)!=before['hashes'][name]: raise ValueError('concurrent_edit:'+name)
                if not (args.stage/name).is_file(): raise ValueError('missing_stage:'+name)
            for name in FILES:
                target=ROOT/name; target.parent.mkdir(parents=True,exist_ok=True)
                pending=target.with_name(target.name+'.clean-stage'); shutil.copyfile(args.stage/name,pending); pending.replace(target)
            atomic(ROOT/'execution_layer_v4/config/successor_evaluation_v2.json',dict(
                schema_version='SuccessorEvaluationV2',evaluation_id='successor_protection_clean_20261005',
                entries_from_ms=int(time.time()*1000), reason='USER_REQUESTED_CLEAN_START_AFTER_EXECUTION_REPAIR',
                archive_preserved=True,incident_plan_hashes=[
                '0c21d16ec45d964761c7cd067e5a534a60042733f8bcb27ee1adcca76ea94dfb',
                'a2f9a87b8bd2b707e3fbba7149875d4c4542e433b00b47114980ac51f4683691']))
            # Only the exact supervised consumer child, never the manager/App.
            expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
            found=[]
            for proc in Path('/proc').iterdir():
                if not proc.name.isdigit(): continue
                try: parts=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
                except (OSError,UnicodeError): continue
                if parts==expected: found.append(int(proc.name))
            if not 1 <= len(found) <= 3: raise ValueError('bounded_exact_consumer_required')
            for pid in found: os.kill(pid,signal.SIGTERM)
            print(json.dumps(dict(installed=list(FILES),consumer_child_refreshed=found,backup=str(args.backup))))
        return
    if args.mode=='refresh-child':
        with maintenance_lock():
            if json.loads(POLICY.read_text())['orders_enabled']: raise ValueError('must_pause')
            expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
            found=[]
            for proc in Path('/proc').iterdir():
                if not proc.name.isdigit(): continue
                try: parts=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
                except (OSError,UnicodeError): continue
                if parts==expected: found.append(int(proc.name))
            if not 1 <= len(found) <= 3: raise ValueError('bounded_exact_consumer_required')
            for pid in found: os.kill(pid,signal.SIGTERM)
            print(json.dumps(dict(refreshed_exact_children=found)))
        return
    if args.mode=='project':
        import fcntl
        from execution_layer_v4.src.successor_evaluation_v2 import annotate_closes
        from execution_layer_v4.sync_closed_trades_once import read_jsonl,write_jsonl
        from execution_layer_v4.materialize_closed_trades_duckdb import materialize
        with open('/tmp/execution-layer-v4-sync.lock','a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
            path=ROOT/'execution_layer_v4/runtime/closed_trades.jsonl'
            original=read_jsonl(path,100000)
            rows=annotate_closes(ROOT,original)
            assert len(rows)==len(original)
            for old,new in zip(original,rows):
                assert all(new[k]==v for k,v in old.items() if not k.startswith('evaluation_'))
            write_jsonl(path,rows)
            proof=materialize(ROOT)
            proof['current_evaluation_count']=sum(r.get('evaluation_eligible') is True for r in rows)
            proof['backup']=str(args.backup)
            atomic(ROOT/'research_lab/reports/successor_clean_evaluation_deploy.json',proof)
            print(json.dumps(proof))
        return
    with maintenance_lock():
        from execution_layer_v4.successor_demo_consumer_v2 import Consumer,unsafe_reservation
        from execution_layer_v4.src.successor_dispatch_v2 import validate_activation
        consumer=Consumer(ROOT)
        if any(unsafe_reservation(r) for r in consumer.ledger.active()): raise ValueError('unsafe_no_enable')
        policy=json.loads(POLICY.read_text()); policy['orders_enabled']=before['orders_enabled']
        if policy['orders_enabled']: validate_activation(policy,consumer.limits,consumer.membership,consumer.entry_policy)
        atomic(POLICY,policy)
        print(json.dumps(dict(orders_enabled=policy['orders_enabled'],active_count=len(consumer.ledger.active()))))

if __name__=='__main__': main()

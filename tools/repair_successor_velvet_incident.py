"""Scoped operator recovery of the exact existing Demo fill; no new entry."""
import argparse
import json
from pathlib import Path
import shutil
import sqlite3
import os
import signal
import time
from contextlib import contextmanager
from datetime import datetime, timezone

from execution_layer_v4.successor_demo_consumer_v2 import Consumer, atomic, write_lock

ROOT=Path('/srv/ai-server/trading')
CANDIDATE='d72f36bb5561baedc8b874d576625717e47f46ed04f97b2852cf9c9bc28b8528'
FILES=('execution_layer_v4/src/successor_v4_intent_v2.py',
       'execution_layer_v4/successor_demo_gateway_v2.py',
       'execution_layer_v4/src/successor_dispatch_v2.py',
       'execution_layer_v4/config/successor_demo_activation_v2.json')

@contextmanager
def maintenance_lock():
    deadline=time.monotonic()+20
    while time.monotonic()<deadline:
        with write_lock() as acquired:
            if acquired:
                yield
                return
        time.sleep(.1)
    raise ValueError('shared_v4_lock_busy_no_change')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('pause-backup','recover','stop-child','enable'))
    args=parser.parse_args()
    with maintenance_lock():
        policy_path=ROOT/FILES[-1]
        policy=json.loads(policy_path.read_text())
        if args.action=='pause-backup':
            backup=ROOT/'backups'/('successor_velvet_incident_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir()
            for relative in FILES:
                target=backup/relative;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(ROOT/relative,target)
            with sqlite3.connect(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3') as source:
                with sqlite3.connect(backup/'reservations_evidence.sqlite3') as destination:source.backup(destination)
            policy['orders_enabled']=False
            atomic(policy_path,policy)
            print(json.dumps(dict(backup=str(backup),orders_enabled=False,ledger_restore_forbidden=True)))
            return
        if policy.get('orders_enabled') is not False:raise ValueError('entries_must_be_disabled')
        if args.action=='stop-child':
            expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
            found=[]
            for proc in Path('/proc').iterdir():
                if not proc.name.isdigit():continue
                try:parts=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
                except (OSError,UnicodeError):continue
                if parts==expected:found.append(int(proc.name))
            if len(found)!=1:raise ValueError('exact_single_consumer_required')
            os.kill(found[0],signal.SIGTERM)
            print(json.dumps(dict(terminated_exact_child=found[0],manager_restarted=False)))
            return
        consumer=Consumer(ROOT)
        rows=[r for r in consumer.ledger.active() if r['candidate_id']==CANDIDATE]
        if len(rows)!=1 or rows[0]['symbol']!='VELVETUSDT':raise ValueError('exact_active_reservation_required')
        result=consumer.dispatcher.recover(rows[0])
        if args.action=='enable':
            if result.get('status')!='PROTECTED_OPEN':raise ValueError('verified_existing_protection_required')
            if any(r['state'] in ('SUBMITTING','OUTCOME_UNKNOWN') or
                   r['state']=='FILLED' and not r.get('verified_protection') for r in consumer.ledger.active()):
                raise ValueError('other_unsafe_reservation_no_enable')
            from execution_layer_v4.src.successor_dispatch_v2 import validate_activation
            policy['orders_enabled']=True
            validate_activation(policy,consumer.limits,consumer.membership,consumer.entry_policy)
            atomic(policy_path,policy)
        proof=dict(candidate_id=CANDIDATE,result=result,
            position=consumer.gateway.position('VELVETUSDT'),
            recovered_at=datetime.now(timezone.utc).isoformat())
        atomic(ROOT/'research_lab/reports/successor_velvet_incident_recovery.json',proof)
        print(json.dumps(proof,indent=2))

if __name__=='__main__':main()

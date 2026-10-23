"""Scoped Demo quote upgrade; preserve runtime ledgers, risk, and other owners."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import os
import signal

ROOT=Path('/srv/ai-server/trading')
FILES=('execution_layer_v4/src/successor_demo_quotes_v2.py',
       'execution_layer_v4/tests/test_successor_demo_quotes_v2.py')
POLICY=ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def consumer_pids():
    expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
    found=[]
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:parts=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
        except (OSError,UnicodeError):continue
        if parts==expected:found.append(int(proc.name))
    return sorted(found)


def refresh():
    found=consumer_pids()
    if len(found)!=1:raise ValueError('exact_single_consumer_required:'+str(len(found)))
    os.kill(found[0],signal.SIGTERM)
    return found


def main():
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.verify_successor_full_universe import account_evidence
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('install','enable','rollback'))
    parser.add_argument('--stage',type=Path)
    parser.add_argument('--backup',type=Path)
    parser.add_argument('--previous',type=Path,default=ROOT/'backups/successor_full_outbox_fix_20261006T085009Z')
    args=parser.parse_args()
    if args.mode=='install':
        previous=args.previous
        if previous.resolve().parent!=ROOT/'backups':raise ValueError('exact_previous_seal_required')
        seal=json.loads((previous/'tests.json').read_text())
        for name,expected in seal['hashes'].items():
            if sha(ROOT/name)!=expected:raise ValueError('code_drift:'+name)
        for name in FILES:compile((args.stage/Path(name).name).read_text(),name,'exec')
        with maintenance_lock():
            if SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active():
                raise ValueError('active_reservations_no_refresh')
            account=account_evidence(ROOT)
            if account['account_positions_count']:raise ValueError('account_not_flat_no_refresh')
            policy=json.loads(POLICY.read_text())
            if policy.get('orders_enabled') is not True:raise ValueError('expected_active_policy')
            backup=ROOT/'backups'/('successor_quote_shards_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir()
            for name in FILES:
                target=backup/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,target)
            atomic(backup/'activation.json',policy)
            atomic(backup/'before.json',dict(hashes=seal['hashes'],account=account,modules=seal['modules']))
            atomic(POLICY,dict(policy,orders_enabled=False))
            for name in FILES:
                pending=(ROOT/name).with_suffix('.shard-stage')
                shutil.copy2(args.stage/Path(name).name,pending);pending.replace(ROOT/name)
            ids=refresh()
        result=subprocess.run(['python','-m','unittest',*seal['modules']],cwd=ROOT,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        (backup/'linux-tests.txt').write_text(result.stdout)
        atomic(backup/'tests.json',dict(passed=result.returncode==0,hashes={name:sha(ROOT/name) for name in seal['hashes']},modules=seal['modules']))
        print(json.dumps(dict(backup=str(backup),refreshed_child=ids,tests_passed=result.returncode==0,orders_enabled=False)))
        print(result.stdout)
        if result.returncode:raise ValueError('tests_failed_entries_remain_paused')
        return
    backup=args.backup
    if backup is None or backup.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
    with maintenance_lock():
        original=json.loads((backup/'activation.json').read_text())
        current=json.loads(POLICY.read_text())
        if current!=dict(original,orders_enabled=False):raise ValueError('operator_activation_drift')
        if SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active():
            raise ValueError('active_reservations_no_enable_or_rollback')
        tests=json.loads((backup/'tests.json').read_text())
        if any(sha(ROOT/name)!=expected for name,expected in tests['hashes'].items()):raise ValueError('tested_code_drift')
        if args.mode=='rollback':
            for name in FILES:shutil.copy2(backup/name,ROOT/name)
            print(json.dumps(dict(rolled_back=list(FILES),refreshed=refresh(),orders_enabled=False)))
            return
        if not tests['passed']:raise ValueError('tests_required')
        status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        import time
        quotes=status.get('demo_quotes',{})
        from execution_layer_v4.src.successor_demo_quotes_v2 import CONNECTION_SYMBOL_LIMIT
        expected=(quotes.get('symbol_count',0)+CONNECTION_SYMBOL_LIMIT-1)//CONNECTION_SYMBOL_LIMIT
        if (int(time.time()*1000)-status['generated_at_ms']>5000
            or not quotes.get('connected') or not quotes.get('subscription_acknowledged')
            or quotes.get('connection_count')!=expected or quotes.get('fresh_symbol_count',0)==0):
            raise ValueError('fresh_full_sharded_runtime_required')
        account=account_evidence(ROOT)
        if account['account_positions_count']:raise ValueError('account_changed_before_enable')
        atomic(POLICY,original)
        print(json.dumps(dict(orders_enabled=True,policy_restored_exact=True,account=account)))


if __name__=='__main__':main()

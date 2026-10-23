"""Hash-checked scoped upgrade; no Collector/App restart or ledger restore."""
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
 'execution_layer_v4/src/successor_demo_transport_v2.py',
 'execution_layer_v4/src/successor_demo_quotes_v2.py',
 'execution_layer_v4/ui/app.py','execution_layer_v4/ui/static/app.js',
 'execution_layer_v4/ui/templates/index.html',
 'execution_layer_v4/tests/test_successor_read_recovery_v2.py',
 'execution_layer_v4/tests/test_successor_demo_quotes_v2.py',
 'execution_layer_v4/tests/test_ui_coverage_overview.py')
EXPECTED=dict(zip(FILES[:7],(
 '3f874eab05692fd16acdbf96bce6a9b462d69033fccb432207b84c21ffc22ee6',
 'e472ca44ce6bf9db083cd2a149dfe1592403b8b622ebddc521ad8aa1ad9384c5',
 '285d2158a4297f48d123834ccbd72966ac1b72bd3e4506ce85b5ace6bcc36dfe',
 '69ed418ae9cecfb535081f0679ef75086574041c47109ab229d02156b1e2f35a',
 'de72a6482d100ab42da4776639e3bd38e425b05c8dfe41540b2de5d6bfbfa8a8',
 'cfc1f9246ddeb48b3156a23165ca62362f4db3c6ce1dbd8573ddacb3ec946c8b',
 'd465c37c7dfbd44dfd5fb02e80cf598565488b485fd6f7e847dd0989c1b3cfc6')))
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
    from execution_layer_v4.successor_demo_consumer_v2 import atomic,Consumer
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.src.successor_dispatch_v2 import validate_activation
    from tools.repair_successor_velvet_incident import maintenance_lock
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('backup','install','enable'))
    parser.add_argument('--backup',type=Path);parser.add_argument('--stage',type=Path)
    args=parser.parse_args()
    with maintenance_lock():
        ledger=SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
        if ledger.active():raise ValueError('flat_ledger_required')
        policy=json.loads(POLICY.read_text())
        if args.mode=='backup':
            for name,expected in EXPECTED.items():
                if sha(ROOT/name)!=expected:raise ValueError('unreviewed_concurrent_edit:'+name)
            backup=ROOT/'backups'/('successor_read_recovery_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir();hashes={name:sha(ROOT/name) for name in FILES}
            for name,value in hashes.items():
                if value:
                    target=backup/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,target)
            shutil.copy2(POLICY,backup/'activation.json')
            atomic(backup/'before.json',dict(hashes=hashes,activation=policy))
            atomic(POLICY,dict(policy,orders_enabled=False))
            print(json.dumps(dict(backup=str(backup),orders_enabled=False,hashes=hashes)));return
        if not args.backup or args.backup.resolve().parent!=(ROOT/'backups').resolve():raise ValueError('exact_backup_required')
        before=json.loads((args.backup/'before.json').read_text())
        if policy.get('orders_enabled') is not False:raise ValueError('paused_policy_required')
        if args.mode=='install':
            if not args.stage:raise ValueError('stage_required')
            for name in FILES:
                if sha(ROOT/name)!=before['hashes'][name]:raise ValueError('concurrent_edit:'+name)
                if not (args.stage/name).is_file():raise ValueError('missing_stage:'+name)
            for name in FILES:
                target=ROOT/name;target.parent.mkdir(parents=True,exist_ok=True)
                pending=target.with_name(target.name+'.read-recovery-stage')
                shutil.copy2(args.stage/name,pending)
                os.chmod(pending,target.stat().st_mode&0o777 if target.exists() else 0o644)
                pending.replace(target)
            print(json.dumps(dict(installed=list(FILES),backup=str(args.backup),refreshed=refresh())));return
        consumer=Consumer(ROOT)
        changed=dict(policy,orders_enabled=before['activation']['orders_enabled'])
        if changed!=before['activation']:raise ValueError('policy_changed_no_enable')
        validate_activation(changed,consumer.limits,consumer.membership,consumer.entry_policy)
        status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        if (not 0<=int(time.time()*1000)-status['generated_at_ms']<5000
                or not status.get('demo_quotes',{}).get('connected')
                or not isinstance(status.get('demo_read_metrics'),dict)):
            raise ValueError('fresh_new_connected_consumer_required')
        atomic(POLICY,changed)
        print(json.dumps(dict(orders_enabled=changed['orders_enabled'],policy_unchanged=True)))

if __name__=='__main__':main()

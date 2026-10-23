"""Quote lifetime upgrade under the existing manager lock; no financial policy edit."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
import time

ROOT=Path('/srv/ai-server/trading')
sys.path.insert(0,str(ROOT))
FILES={
    'execution_layer_v4/src/successor_demo_binding_v2.py':'02ce143c9b30a7a56aedba3c1d19adb14a5b99014b0bd7a5d68a7124dc695be9',
    'execution_layer_v4/src/successor_reservations_v2.py':'eb72c4cf4317bcb666a89cd5f342e6150966c8edb5e89bcc212b93b871645bbd',
    'execution_layer_v4/src/successor_dispatch_v2.py':'e699ff9565dd1e84c57a6dc073ce49228a10506f3a89adaa00755007da9a3286',
    'execution_layer_v4/tests/test_successor_batch_v2.py':'3ca2acc5d164204ab353cf6c4caf867d01f65b409da6515f0d16a99f0f826a17',
    'execution_layer_v4/tests/test_successor_quote_lifetime.py':'050c7da23c26ea67ce10b074e4aabee1704ecc3d9c791f57a77c82ed9aa4ba60',
}
FINANCIAL={
    'execution_layer_v4/successor_demo_gateway_v2.py':'1f89fb0e9abeaf9c4e637aff641773298da4c6e22ecd5d21e50f5bc975682c40',
    'execution_layer_v4/src/successor_demo_quotes_v2.py':'71ccb321f49ef04fbac87a8f2a1938c685b00ecdf0555c60e581fc840d593cd9',
    'execution_layer_v4/config/settings.json':'a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690',
    'execution_layer_v4/config/successor_demo_activation_v2.json':'450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a',
    'research_lab/cpc_successor_v1/entry_window_v2.py':'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
}


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def exact_pids():
    expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
    found=[]
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:args=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
        except (OSError,UnicodeError):continue
        if args==expected:found.append(int(proc.name))
    return found


def require_flat():
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_gateway_v2 import data
    client=DemoTransport(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    positions=data(client.demo_get('/fapi/v3/positionRisk'))
    orders=data(client.demo_get('/fapi/v1/openAlgoOrders'))
    pending=data(client.demo_get('/fapi/v1/openOrders'))
    if not all(isinstance(rows,list) for rows in (positions,orders,pending)):raise ValueError('complete_exchange_read_required')
    if any(Decimal(r['positionAmt'])!=0 for r in positions) or orders or pending:
        raise ValueError('exchange_not_flat_no_install')
    path=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON')
        if db.execute("SELECT COUNT(*) FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED')").fetchone()[0]:
            raise ValueError('active_owner_no_install')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--stage',type=Path,required=True)
    args=parser.parse_args()
    stage=args.stage.resolve()
    if stage.parent!=Path('/tmp'):raise ValueError('exact_tmp_stage_required')
    manifest=json.loads((stage/'stage_sha256.json').read_text())
    if set(manifest)!=set(FILES):raise ValueError('exact_stage_membership')
    for name,pin in manifest.items():
        if sha(stage/name)!=pin:raise ValueError('changed_stage:'+name)
        compile((stage/name).read_text(),name,'exec')
    subprocess.run(['python3',str(stage/'run_stage_tests.py'),'--stage',str(stage)],check=True,cwd=ROOT)
    from tools.repair_successor_velvet_incident import maintenance_lock
    with maintenance_lock():
        for name,pin in {**FILES,**FINANCIAL}.items():
            if sha(ROOT/name)!=pin:raise ValueError('concurrent_live_change:'+name)
        pids=exact_pids()
        if len(pids)!=1:raise ValueError('one_exact_consumer_required')
        require_flat()
        backup=ROOT/'backups'/('successor_quote_lifetime_boundary_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir()
        before=dict(files=FILES,financial=FINANCIAL,staged=manifest,consumer_pid=pids[0])
        for name in (*FILES,*FINANCIAL):
            if not (ROOT/name).exists():continue
            target=backup/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,target)
        (backup/'before.json').write_text(json.dumps(before,sort_keys=True,indent=2))
        installed=[]
        try:
            # Binding clock provider first, then ledger/dispatcher consumers.
            for name in FILES:
                target=ROOT/name;pending=target.with_name(target.name+'.rest-clock-stage')
                shutil.copy2(stage/name,pending);pending.replace(target);installed.append(name)
            for name,pin in manifest.items():
                if sha(ROOT/name)!=pin:raise ValueError('installed_hash:'+name)
            for name,pin in FINANCIAL.items():
                if sha(ROOT/name)!=pin:raise ValueError('financial_policy_changed:'+name)
        except BaseException:
            # Restore dispatch/ledger before binding provider; never restore the live database.
            for name in reversed(installed):
                if FILES[name] is None:(ROOT/name).unlink()
                else:shutil.copy2(backup/name,ROOT/name)
            raise
        os.kill(pids[0],signal.SIGTERM)
        until=time.monotonic()+5
        while pids[0] in exact_pids() and time.monotonic()<until:time.sleep(.05)
        if pids[0] in exact_pids():raise ValueError('old_consumer_not_exited_inspect_backup:'+str(backup))
        # Same established singleton executable, not a new service/namespace.
        with (ROOT/'execution_layer_v4/logs/successor_demo_consumer_v2.log').open('ab') as log:
            child=subprocess.Popen(['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)],
                cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        print(json.dumps(dict(backup=str(backup),installed=manifest,previous_consumer_pid=pids[0],
            new_consumer_pid=child.pid,financial_hashes_unchanged=True,activation_changed=False,
            flat_preflight_signed_gets=3,exchange_writes=0,other_services_restarted=False,
            loaded_worker_verification='PENDING'),sort_keys=True))


if __name__=='__main__':main()

"""Fix only the full consumer's sealed outbox resource profile; preserve live ledger."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import shutil
import subprocess
from tools import deploy_successor_full_universe as d

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',type=Path,required=True)
    args=parser.parse_args();root=d.ROOT
    previous=root/'backups/successor_full_finalization_20261006T013505Z'
    tested=d.load(previous/'tests.json');hashes=tested['hashes']
    if any(d.sha(root/n)!=h for n,h in hashes.items()):raise ValueError('unexpected_code_drift')
    originals=root/'backups/successor_full_universe_20261005T221523Z'
    sealed=d.load(originals/'before.json')['sealed']
    if any(d.sha(root/n)!=h for n,h in sealed.items()):raise ValueError('risk_protection_drift')
    names=('execution_layer_v4/successor_demo_consumer_v2.py',
           'execution_layer_v4/tests/test_successor_full_consumer_v2.py')
    for name in names:
        compile((args.stage/Path(name).name).read_text(),name,'exec')
    backup=root/'backups'/('successor_full_outbox_fix_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(mode=0o700)
    d.atomic(backup/'activation.json',d.load(root/d.POLICY))
    if d.load(backup/'activation.json')['orders_enabled'] is not True:raise ValueError('existing_enabled_policy_required')
    owners=d.owners();d.atomic(backup/'owners.json',owners)
    for name in names:
        target=backup/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/name,target)
    print(d.child('pause',backup),flush=True)
    for name in names:d.install_file(args.stage/Path(name).name,root/name)
    print(d.child('refresh',backup),flush=True)
    modules=tested['modules']
    result=subprocess.run(['docker','exec','-w',d.CROOT,d.MANAGER,'python3','-m','unittest',*modules],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    (backup/'linux-tests.txt').write_text(result.stdout);print(result.stdout,flush=True)
    if result.returncode:raise ValueError('regression_failed_entries_paused')
    newhashes={n:d.sha(root/n) for n in hashes}
    d.atomic(backup/'tests.json',dict(passed=True,hashes=newhashes,modules=modules))
    shutil.copy2(previous/'helpers.json',backup/'helpers.json')
    final=d.owners()
    if {n:v for n,v in final.items() if n!='gridlab'}!={n:v for n,v in owners.items() if n!='gridlab'}:
        raise ValueError('non_gridlab_owner_drift')
    if any(d.sha(root/n)!=h for n,h in sealed.items()):raise ValueError('sealed_drift_before_enable')
    # Reuse the existing enable implementation and original full-scope activation.
    print(d.child('enable',originals),flush=True)
    print(str(backup),flush=True)

if __name__=='__main__':main()

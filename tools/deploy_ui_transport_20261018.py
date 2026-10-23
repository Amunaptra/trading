"""Approved UI-only three-file deployment with pinned preimages and rollback."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/v4_ui_transport_20261018')
OLD={
 'execution_layer_v4/ui/app.py':'b30b79bc1f4a154d8b829035420323e6ad723156a2ac3fb7d04535561284ea1f',
 'execution_layer_v4/ui/static/app.js':'35b8d48a8f3261edf2983e7ffdfa5660504133dbfee9376d79b59ec0497b5976',
 'execution_layer_v4/ui/templates/index.html':'4d3460240d96af7e3d18f09279718a124de1c60919f0de0a922df9e8ae29372b'}
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def atomic_copy(source,target):
    pending=target.with_name(target.name+'.ui-transport-pending')
    if pending.exists():raise ValueError('unexpected_pending_file')
    try:
        shutil.copy2(source,pending)
        with pending.open('rb') as stream:os.fsync(stream.fileno())
        os.replace(pending,target)
    finally:
        if pending.exists():pending.unlink()
def main():
    p=argparse.ArgumentParser();p.add_argument('--rollback',type=Path);a=p.parse_args()
    if a.rollback:
        backup=a.rollback.resolve()
        if backup.parent!=ROOT/'backups' or not backup.name.startswith('v4_ui_transport_20261018T'):raise ValueError('backup_scope')
        receipt=json.loads((backup/'deployment.json').read_bytes())
        for name,pin in receipt['installed_sha256'].items():
            if sha(ROOT/name)!=pin or sha(backup/name)!=OLD[name]:raise ValueError('rollback_drift')
        for name in OLD:atomic_copy(backup/name,ROOT/name)
        subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True)
        print(json.dumps({'rollback':str(backup),'ui_only':True}));return
    manifest=json.loads((STAGE/'manifest.json').read_bytes())
    if set(manifest)!=set(OLD):raise ValueError('three_ui_files_only')
    for name,pin in OLD.items():
        if sha(ROOT/name)!=pin or sha(STAGE/name)!=manifest[name]:raise ValueError('preimage_or_stage_drift:'+name)
    # Compile without publishing or writing a pycache into the live source tree.
    compile((STAGE/'execution_layer_v4/ui/app.py').read_bytes(),'staged_ui_app.py','exec')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup=ROOT/'backups'/('v4_ui_transport_'+stamp);backup.mkdir(exist_ok=False)
    for name in OLD:
        target=backup/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,target)
        if sha(target)!=OLD[name]:raise ValueError('backup_hash')
    installed=[]
    try:
        for name in OLD:
            atomic_copy(STAGE/name,ROOT/name);installed.append(name)
        for name,pin in manifest.items():
            if sha(ROOT/name)!=pin:raise ValueError('install_hash')
    except BaseException:
        for name in installed:atomic_copy(backup/name,ROOT/name)
        raise
    receipt=dict(at=datetime.now(timezone.utc).isoformat(),backup=str(backup),previous_sha256=OLD,
                 installed_sha256=manifest,ui_only=True,engine_reloaded=False,
                 rollback_command=f'sudo -n python3 {backup}/deploy_ui_transport_20261018.py --rollback {backup}')
    shutil.copy2(STAGE/'deploy_ui_transport_20261018.py',backup/'deploy_ui_transport_20261018.py')
    with (backup/'deployment.json').open('x') as stream:json.dump(receipt,stream,indent=2)
    # Only existing UI workers reload. No engine/container/App/server restart.
    subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True)
    print(json.dumps(receipt))
if __name__=='__main__':main()

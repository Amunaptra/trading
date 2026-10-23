"""Pinned UI-only publish/rollback; no auth secret or trading-state mutation."""
import json,hashlib,os,shutil,subprocess,argparse
from pathlib import Path
from datetime import datetime,timezone

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/v4_ui_admin_totals_20261019')
OLD={'execution_layer_v4/ui/app.py':'613412dcda1fa6b3c297585d00e37434a6a78b2049187dbabf9dbb88a2b57a92',
     'execution_layer_v4/ui/static/app.js':'1fb47a0d87b4d1f25e2c5960806ef1ce5091d94f984e471d58eaa906b3e228b2',
     'execution_layer_v4/ui/templates/index.html':'c655479c110582761ab68a7a33e93a279ee7143b55683c4fb87d80961020091e'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def copy(source,target):
    pending=target.with_name(target.name+'.ui-admin-pending')
    if pending.exists():raise ValueError('pending_exists')
    shutil.copy2(source,pending)
    with pending.open('rb') as f:os.fsync(f.fileno())
    os.replace(pending,target)
def main():
    p=argparse.ArgumentParser();p.add_argument('--rollback',type=Path);a=p.parse_args()
    if a.rollback:
        backup=a.rollback.resolve()
        if backup.parent!=ROOT/'backups' or not backup.name.startswith('v4_ui_admin_totals_'):raise ValueError('rollback_scope')
        r=json.loads((backup/'deployment.json').read_bytes())
        for name,pin in r['installed'].items():
            if sha(ROOT/name)!=pin or sha(backup/name)!=OLD[name]:raise ValueError('rollback_drift')
        for name in OLD:copy(backup/name,ROOT/name)
        subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True);return
    new=json.loads((STAGE/'manifest.json').read_bytes())
    if set(new)!=set(OLD):raise ValueError('only_three_ui_files')
    for name,pin in OLD.items():
        if sha(ROOT/name)!=pin or sha(STAGE/name)!=new[name]:raise ValueError('preimage_or_stage_drift:'+name)
    auth=ROOT/'execution_layer_v4/secrets/admin_auth.json';auth_before=sha(auth)
    compile((STAGE/'execution_layer_v4/ui/app.py').read_bytes(),'staged_ui','exec')
    backup=ROOT/'backups'/('v4_ui_admin_totals_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(exist_ok=False)
    for name,pin in OLD.items():
        dest=backup/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,dest)
        if sha(dest)!=pin:raise ValueError('backup_hash')
    done=[]
    try:
        for name in OLD:copy(STAGE/name,ROOT/name);done.append(name)
        if sha(auth)!=auth_before:raise ValueError('auth_changed_concurrently')
    except BaseException:
        for name in done:copy(backup/name,ROOT/name)
        raise
    shutil.copy2(STAGE/'deploy_ui_admin_totals_20261019.py',backup/'deploy_ui_admin_totals_20261019.py')
    r=dict(backup=str(backup),previous=OLD,installed=new,ui_only=True,auth_unchanged=True,
           engine_reloaded=False,rollback=f'sudo -n python3 {backup}/deploy_ui_admin_totals_20261019.py --rollback {backup}')
    with (backup/'deployment.json').open('x') as f:json.dump(r,f,indent=2)
    subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True)
    print(json.dumps(r))
if __name__=='__main__':main()

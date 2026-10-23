"""User-approved display clean start; original economic cohort is immutable."""
import argparse
from datetime import datetime,timezone
import hashlib,json,os,shutil,subprocess
from pathlib import Path
ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/v4_ui_clean_epoch_20261018')
OLD={'execution_layer_v4/ui/app.py':'d55e35ffffd91d6dce0d6f7e892cc5e8b4ffe6e5e07f914c3f375a54644d7195',
     'execution_layer_v4/ui/static/app.js':'5a855bfc1d2f3092027a783f6aff589f3686310e634f2d2f9eae9142d2f75f69',
     'execution_layer_v4/ui/templates/index.html':'5b1fc929941f3467569ef19a7e3ee51375380ee01177ace4aa0b18c2d2b691c9'}
POLICY_PIN='59fcad046b9c532b18f7c7243acf45e96b0f8b87ae2bcc090e1389f5c987778d'
EPOCH=ROOT/'execution_layer_v4/config/ui_evaluation_epoch_v1.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def copy_atomic(source,target):
    pending=target.with_name(target.name+'.clean-display-pending')
    if pending.exists():raise ValueError('unexpected_pending')
    shutil.copy2(source,pending);os.replace(pending,target)
def main():
    p=argparse.ArgumentParser();p.add_argument('--backup',type=Path,required=True);p.add_argument('--rollback',action='store_true');a=p.parse_args()
    backup=a.backup.resolve()
    if backup.parent!=ROOT/'backups' or not backup.name.startswith('v4_clean_display_20261018T'):raise ValueError('backup_scope')
    receipt=json.loads((backup/'backup_verification.json').read_bytes())
    if not receipt['restore_verified'] or not all(receipt['actual_isolated_materializer_restore']['parity'].values()):raise ValueError('restore_proof')
    if sha(ROOT/'execution_layer_v4/config/successor_evaluation_v2.json')!=POLICY_PIN:raise ValueError('financial_policy_drift')
    if a.rollback:
        deployed=json.loads((backup/'display_activation.json').read_bytes())
        for name,pin in deployed['installed_sha256'].items():
            if sha(ROOT/name)!=pin:raise ValueError('rollback_drift')
        if sha(EPOCH)!=deployed['epoch_sha256']:raise ValueError('epoch_drift')
        for name in OLD:copy_atomic(backup/name,ROOT/name)
        # Only the exact manifest created by this activation is removed; its copy remains backed up.
        EPOCH.unlink()
        subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True)
        print(json.dumps({'rolled_back':str(backup),'history_deleted':False}));return
    if EPOCH.exists():raise ValueError('display_epoch_already_exists')
    pins=json.loads((STAGE/'manifest.json').read_bytes())
    if set(pins)!=set(OLD):raise ValueError('three_ui_files_only')
    for name,pin in OLD.items():
        if sha(ROOT/name)!=pin or sha(backup/name)!=pin or sha(STAGE/name)!=pins[name]:raise ValueError('preimage_drift:'+name)
    compile((STAGE/'execution_layer_v4/ui/app.py').read_bytes(),'clean_ui_app.py','exec')
    now=datetime.now(timezone.utc);ms=int(now.timestamp()*1000)
    epoch=dict(schema='V4UiEvaluationEpochV1',id='clean_display_'+now.strftime('%Y%m%dT%H%M%SZ'),
               entries_from_ms=ms,entries_from_utc=now.isoformat(),reason='HUMAN_REQUESTED_FRESH_REVISION_VIEW',
               backup=str(backup),archive_preserved=True,entry_time_not_exit_time=True,
               canonical_evaluation_policy_unchanged=True,sealed_research_window_unchanged=True)
    with (backup/'new_ui_epoch.json').open('x') as stream:json.dump(epoch,stream,indent=2)
    installed=[]
    try:
        for name in OLD:copy_atomic(STAGE/name,ROOT/name);installed.append(name)
        copy_atomic(backup/'new_ui_epoch.json',EPOCH)
    except BaseException:
        for name in installed:copy_atomic(backup/name,ROOT/name)
        raise
    activation=dict(at=now.isoformat(),epoch=epoch,epoch_sha256=sha(EPOCH),installed_sha256=pins,
                    backup=str(backup),financial_policy_sha256=POLICY_PIN,history_deleted=False,
                    rollback_command=f'sudo -n python3 {backup}/deploy_ui_clean_epoch_20261018.py --backup {backup} --rollback')
    shutil.copy2(STAGE/'tools/deploy_ui_clean_epoch_20261018.py',backup/'deploy_ui_clean_epoch_20261018.py')
    with (backup/'display_activation.json').open('x') as stream:json.dump(activation,stream,indent=2)
    subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True)
    print(json.dumps(activation))
if __name__=='__main__':main()

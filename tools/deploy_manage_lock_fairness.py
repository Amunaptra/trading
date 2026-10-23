"""Scoped manager lock-fairness fix, no restarts or exchange writes."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    root=Path('/srv/ai-server/trading');stage=Path('/tmp/successor_tp_stage')
    relative='execution_layer_v4/run_manage_once.sh';target=root/relative
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('install','rollback'))
    parser.add_argument('--backup',type=Path);args=parser.parse_args()
    if args.mode=='rollback':
        backup=args.backup
        if backup is None or backup.resolve().parent!=root/'backups':raise ValueError('exact_backup_required')
        report=json.loads((backup/'install.json').read_text())
        with maintenance_lock():
            if sha(target)!=report['after_sha'] or sha(backup/'run_manage_once.sh')!=report['before_sha']:
                raise ValueError('rollback_code_drift')
            pending=target.with_suffix('.rollback');shutil.copy2(backup/'run_manage_once.sh',pending);pending.replace(target)
        print(json.dumps(dict(rollback=True,restart=False,ledger_restored=False)));return
    before=target.read_bytes();after=(stage/'run_manage_once.sh').read_bytes()
    block=(b'    # A nonblocking probe can phase-lock with successor recovery forever.\n'
        b'    # Wait boundedly for its short read/verify section, then re-evaluate the\n'
        b'    # close corridor AFTER acquiring the same lock. Never queue across entry.\n'
        b'    flock -w 2 9 || exit 75')
    normalized_after=after.replace(b'\r\n',b'\n');normalized_before=before.replace(b'\r\n',b'\n')
    if normalized_after.replace(block,b'    flock -n 9 || exit 75')!=normalized_before:
        raise ValueError('only_fairness_change_allowed')
    subprocess.run(['bash','-n',str(stage/'run_manage_once.sh')],check=True)
    import os
    result=subprocess.run(['python','-W','error',str(stage/'test_manage_stage_lock_fairness.py')],
        env=dict(os.environ,TEST_MANAGE_SCRIPT=str(stage/'run_manage_once.sh')),capture_output=True,text=True)
    if result.returncode or 'skipped=' in result.stderr:raise ValueError('actual_flock_tests_required')
    settings=root/'execution_layer_v4/config/settings.json'
    activation=root/'execution_layer_v4/config/successor_demo_activation_v2.json'
    with maintenance_lock():
        if target.read_bytes()!=before:raise ValueError('preimage_drift')
        backup=root/'backups'/('manage_lock_fairness_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir();shutil.copy2(target,backup/'run_manage_once.sh')
        test_target=root/'execution_layer_v4/tests/test_manage_stage_lock_fairness.py'
        if test_target.exists():shutil.copy2(test_target,backup/test_target.name)
        report=dict(before_sha=sha(target),after_sha=hashlib.sha256(after).hexdigest(),
            settings_sha=sha(settings),activation_sha=sha(activation),exchange_writes=0,
            restarts=0,ledger_changed=False,actual_flock_tests=4)
        atomic(backup/'install.json',report)
        (backup/'tests.txt').write_text(result.stdout+result.stderr)
        pending=target.with_suffix('.fairness');shutil.copy2(stage/'run_manage_once.sh',pending);pending.replace(target)
        shutil.copy2(stage/test_target.name,test_target)
        subprocess.run(['bash','-n',str(target)],check=True)
        if sha(settings)!=report['settings_sha'] or sha(activation)!=report['activation_sha']:
            raise ValueError('policy_drift')
    print(json.dumps(dict(backup=str(backup),**report)),flush=True)


if __name__=='__main__':main()

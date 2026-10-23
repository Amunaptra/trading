"""Prioritize existing management stages, preserve lock/corridor/budgets."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT=Path('/srv/ai-server/trading')
BEFORE='7740f6206017228f3761a248da7764971bd17c7f3022c832d4782e02cea6dc92'


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('install','rollback'))
    parser.add_argument('--backup',type=Path);args=parser.parse_args()
    target=ROOT/'execution_layer_v4/run_manage_once.sh'
    if args.mode=='rollback':
        backup=args.backup
        if backup is None or backup.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
        proof=json.loads((backup/'proof.json').read_text())
        with maintenance_lock():
            if sha(target)!=proof['after_sha'] or sha(backup/target.name)!=proof['before_sha']:raise ValueError('code_drift')
            pending=target.with_suffix('.rollback');shutil.copy2(backup/target.name,pending);pending.replace(target)
        print('Manager code restored; no restart or ledger restore.');return
    if sha(target)!=BEFORE:raise ValueError('preimage_drift')
    staged=Path('/tmp/manage_priority.sh');test=Path('/tmp/test_manage_priority.py')
    subprocess.run(['bash','-n',str(staged)],check=True)
    result=subprocess.run(['python','-W','error',str(test)],capture_output=True,text=True,
        env=dict(os.environ,TEST_MANAGE_SCRIPT=str(staged)))
    if result.returncode or 'Ran 5 tests' not in result.stderr or 'skipped=' in result.stderr:raise ValueError('actual_tests_required')
    policies={str(p):sha(ROOT/p) for p in ['execution_layer_v4/config/settings.json','execution_layer_v4/config/successor_demo_activation_v2.json']}
    with maintenance_lock():
        if sha(target)!=BEFORE:raise ValueError('locked_preimage_drift')
        backup=ROOT/'backups'/('manage_priority_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));backup.mkdir()
        shutil.copy2(target,backup/target.name)
        test_target=ROOT/'execution_layer_v4/tests/test_manage_stage_lock_fairness.py'
        shutil.copy2(test_target,backup/test_target.name)
        pending=target.with_suffix('.priority');shutil.copy2(staged,pending)
        pending.chmod(target.stat().st_mode & 0o777);pending.replace(target)
        shutil.copy2(test,test_target)
        subprocess.run(['bash','-n',str(target)],check=True)
        result2=subprocess.run(['python','-W','error','-m','unittest','execution_layer_v4.tests.test_manage_stage_lock_fairness'],cwd=ROOT,capture_output=True,text=True)
        (backup/'tests.txt').write_text(result.stdout+result.stderr+result2.stdout+result2.stderr)
        if result2.returncode or 'skipped=' in result2.stderr:
            shutil.copy2(backup/target.name,target);raise ValueError('installed_tests_failed_restored')
        if any(sha(ROOT/p)!=h for p,h in policies.items()):raise ValueError('policy_drift')
        proof=dict(passed=True,tests=5,skips=0,before_sha=BEFORE,after_sha=sha(target),policies=policies,
            write_owner_unchanged=True,budgets_unchanged=True,corridor_unchanged=True,restarts=0,exchange_writes=0)
        (backup/'proof.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(dict(backup=str(backup),**proof)))


if __name__=='__main__':main()

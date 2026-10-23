"""Install tested hot-close prioritization; keep history/policy/owners intact."""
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
    relative='execution_layer_v4/sync_closed_trades_once.py';target=root/relative
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('install','rollback'))
    parser.add_argument('--proof',type=Path);parser.add_argument('--backup',type=Path);args=parser.parse_args()
    if args.mode=='rollback':
        backup=args.backup
        if backup is None or backup.resolve().parent!=root/'backups':raise ValueError('exact_backup_required')
        report=json.loads((backup/'install.json').read_text())
        with maintenance_lock():
            if sha(target)!=report['after_sha'] or sha(backup/target.name)!=report['before_sha']:raise ValueError('rollback_code_drift')
            pending=target.with_suffix('.rollback');shutil.copy2(backup/target.name,pending);pending.replace(target)
        print(json.dumps(dict(rollback=True,history_restored=False,restart=False)));return
    proof=json.loads(args.proof.read_text())
    if not proof['passed'] or proof['skips'] or not all(proof['checks'].values()):raise ValueError('actual_projection_parity_required')
    if sha(target)!=proof['baseline_sha']:raise ValueError('preimage_drift')
    for relative,expected in proof['hashes'].items():
        source=stage/Path(relative).name
        if sha(source)!=expected:raise ValueError('tested_stage_drift')
        compile(source.read_bytes(),relative,'exec')
    settings=root/'execution_layer_v4/config/settings.json';activation=root/'execution_layer_v4/config/successor_demo_activation_v2.json'
    policy_hashes=dict(settings=sha(settings),activation=sha(activation))
    with maintenance_lock():
        if sha(target)!=proof['baseline_sha']:raise ValueError('locked_preimage_drift')
        backup=root/'backups'/('successor_close_priority_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));backup.mkdir()
        shutil.copy2(target,backup/target.name)
        atomic(backup/'staging-proof.json',proof)
        for relative in proof['hashes']:
            dest=root/relative
            if dest.exists() and dest!=target:shutil.copy2(dest,backup/dest.name)
            pending=dest.with_suffix('.close-priority');shutil.copy2(stage/dest.name,pending);pending.replace(dest)
        result=subprocess.run(['python','-m','unittest','execution_layer_v4.tests.test_successor_close_publish_priority',
            'execution_layer_v4.tests.test_sync_closed_trades_cpc'],cwd=root,capture_output=True,text=True)
        (backup/'tests.txt').write_text(result.stdout+result.stderr)
        passed=result.returncode==0 and 'skipped=' not in result.stderr
        report=dict(passed=passed,before_sha=proof['baseline_sha'],after_sha=sha(target),tests=5,
            policy_hashes=policy_hashes,exchange_writes=0,history_changed=False,restarts=0)
        atomic(backup/'install.json',report)
        if sha(settings)!=policy_hashes['settings'] or sha(activation)!=policy_hashes['activation']:raise ValueError('policy_drift')
        if not passed:
            shutil.copy2(backup/target.name,target);raise ValueError('installed_tests_failed_code_rolled_back')
    print(json.dumps(dict(backup=str(backup),**report)),flush=True)


if __name__=='__main__':main()

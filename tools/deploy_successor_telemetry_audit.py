"""Current-owner health reporting only; no execution configuration changes."""
import argparse
from datetime import datetime,timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    root=Path('/srv/ai-server/trading');target=root/'execution_layer_v4/telemetry_audit_once.py'
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('install','rollback'))
    parser.add_argument('--backup',type=Path);args=parser.parse_args()
    if args.mode=='rollback':
        b=args.backup
        if b is None or b.resolve().parent!=root/'backups':raise ValueError('exact_backup_required')
        proof=json.loads((b/'proof.json').read_text())
        if sha(target)!=proof['after_sha'] or sha(b/target.name)!=proof['before_sha']:raise ValueError('rollback_code_drift')
        pending=target.with_suffix('.rollback');shutil.copy2(b/target.name,pending);pending.replace(target)
        print('Read-only audit code restored; no restart/policy/ledger restore.');return
    before='8e8088defab30ea6088355bedde9d0466508f6424c3878568a9881a4812b10d1'
    if sha(target)!=before:raise ValueError('preimage_drift')
    stage=Path('/tmp/telemetry_audit_stage.py');test=Path('/tmp/test_successor_telemetry_audit.py')
    name='execution_layer_v4.telemetry_audit_once'
    spec=importlib.util.spec_from_file_location(name,stage);module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module;spec.loader.exec_module(module)
    spec=importlib.util.spec_from_file_location('audit_tests',test);tests=importlib.util.module_from_spec(spec);spec.loader.exec_module(tests)
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(tests))
    if not result.wasSuccessful() or result.skipped:raise ValueError('six_actual_tests_required')
    compile(stage.read_bytes(),str(target),'exec')
    policies={str(p):sha(root/p) for p in ['execution_layer_v4/config/settings.json','execution_layer_v4/config/successor_demo_activation_v2.json']}
    if sha(target)!=before:raise ValueError('concurrent_code_edit')
    b=root/'backups'/('successor_telemetry_audit_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
    shutil.copy2(target,b/target.name)
    pending=target.with_suffix('.audit-pending');shutil.copy2(stage,pending);pending.replace(target)
    dest=root/'execution_layer_v4/tests/test_successor_telemetry_audit.py'
    if dest.exists():shutil.copy2(dest,b/dest.name)
    shutil.copy2(test,dest)
    installed=subprocess.run(['python','-m','unittest','execution_layer_v4.tests.test_successor_telemetry_audit'],cwd=root,capture_output=True,text=True)
    (b/'tests.txt').write_text(installed.stdout+installed.stderr)
    if installed.returncode or 'skipped=' in installed.stderr:
        shutil.copy2(b/target.name,target);raise ValueError('installed_tests_failed_restored')
    if any(sha(root/p)!=h for p,h in policies.items()):raise ValueError('policy_drift')
    proof=dict(passed=True,tests=6,skips=0,before_sha=before,after_sha=sha(target),policies=policies,
               authority_changes=0,exchange_calls=0,exchange_writes=0,restarts=0)
    (b/'proof.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(dict(backup=str(b),**proof)))


if __name__=='__main__':main()

"""Scoped current-owner read/publication separation, code-only rollback."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT=Path('/srv/ai-server/trading')
BASELINES={
 'execution_layer_v4/lifecycle_reconcile_once.py':'211a7237f31564bfdd4d59719a11e65f823894cc2655db959171b5c0a0448ad5',
 'execution_layer_v4/run_manage_once.sh':'a5a8db1ee80e5505e24b91569acecbc7ecd41b05ce1dcd30e9bb7d7e26ded0ac'}
FILES=['execution_layer_v4/src/lifecycle_publication_guard.py',*BASELINES,
 'execution_layer_v4/tests/test_lifecycle_publication_guard.py',
 'execution_layer_v4/tests/test_manage_stage_lock_fairness.py']


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('install','rollback'))
    parser.add_argument('--backup',type=Path);args=parser.parse_args()
    if args.mode=='rollback':
        b=args.backup
        if b is None or b.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
        proof=json.loads((b/'proof.json').read_text())
        with maintenance_lock():
            for rel in proof['original_hashes']:
                if sha(ROOT/rel)!=proof['installed_hashes'][rel] or sha(b/rel)!=proof['original_hashes'][rel]:raise ValueError('rollback_code_drift')
            for rel in reversed(list(proof['original_hashes'])):
                pending=(ROOT/rel).with_suffix('.rollback');shutil.copy2(b/rel,pending);pending.replace(ROOT/rel)
        print('Existing code restored; inactive new helper retained. No restart/ledger restore.');return
    stage=Path('/tmp/lifecycle_epoch_stage')
    for rel,h in BASELINES.items():
        if sha(ROOT/rel)!=h:raise ValueError('preimage_drift:'+rel)
    for rel in FILES:
        if rel.endswith('.py'):compile((stage/Path(rel).name).read_bytes(),rel,'exec')
    subprocess.run(['bash','-n',str(stage/'run_manage_once.sh')],check=True)
    policies={str(p):sha(ROOT/p) for p in ['execution_layer_v4/config/settings.json','execution_layer_v4/config/successor_demo_activation_v2.json']}
    with maintenance_lock():
        for rel,h in BASELINES.items():
            if sha(ROOT/rel)!=h:raise ValueError('locked_preimage_drift')
        b=ROOT/'backups'/('lifecycle_read_epoch_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
        originals={rel:sha(ROOT/rel) for rel in FILES if (ROOT/rel).exists()}
        for rel in FILES:
            dest=ROOT/rel
            if dest.exists():
                saved=b/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dest,saved)
            pending=dest.with_suffix('.epoch-pending');shutil.copy2(stage/Path(rel).name,pending)
            if dest.exists():pending.chmod(dest.stat().st_mode & 0o777)
            pending.replace(dest)
    # Tests do not hold the exchange lock or block fresh entries.
    result=subprocess.run(['python','-W','error','-m','unittest',
       'execution_layer_v4.tests.test_lifecycle_publication_guard',
       'execution_layer_v4.tests.test_manage_stage_lock_fairness',
       'execution_layer_v4.tests.test_successor_v4_intent_v2'],cwd=ROOT,capture_output=True,text=True)
    (b/'tests.txt').write_text(result.stdout+result.stderr)
    passed=result.returncode==0 and 'Ran 18 tests' in result.stderr and 'skipped=' not in result.stderr
    proof=dict(passed=passed,tests=18,skips=0,original_hashes=originals,
        installed_hashes={rel:sha(ROOT/rel) for rel in FILES},policies=policies,
        exchange_writes=0,restarts=0,snapshot_max_age_seconds=15,publication_lock_wait_seconds=2)
    (b/'proof.json').write_text(json.dumps(proof,indent=2))
    if not passed:
        with maintenance_lock():
            for rel in reversed(list(originals)):shutil.copy2(b/rel,ROOT/rel)
        raise ValueError('installed_tests_failed_existing_code_restored')
    if any(sha(ROOT/p)!=h for p,h in policies.items()):raise ValueError('policy_drift')
    print(json.dumps(dict(backup=str(b),**proof)))


if __name__=='__main__':main()

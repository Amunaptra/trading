"""Scoped management read preparation; keep write authority/policy unchanged."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path('/srv/ai-server/trading')
STAGE = Path('/tmp/profit_preparation_stage')
FILES = ['execution_layer_v4/profit_lock_mirror_once.py',
         'execution_layer_v4/run_manage_once.sh',
         'execution_layer_v4/tests/test_profit_lock_read_preparation.py',
         'execution_layer_v4/tests/test_manage_stage_lock_fairness.py']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('install', 'rollback'))
    parser.add_argument('--proof', type=Path)
    parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    if args.mode == 'rollback':
        b = args.backup
        if b is None or b.resolve().parent != ROOT / 'backups':
            raise ValueError('exact_backup_required')
        proof = json.loads((b / 'proof.json').read_text())
        with maintenance_lock():
            for rel, h in proof['original_hashes'].items():
                if sha(ROOT / rel) != proof['installed_hashes'][rel] or sha(b / rel) != h:
                    raise ValueError('rollback_code_drift')
            for rel in reversed(list(proof['original_hashes'])):
                dest = ROOT / rel; pending = dest.with_suffix('.profit-rollback')
                shutil.copy2(b / rel, pending); pending.replace(dest)
        print('Original code restored. New inactive tests retained. No ledger/history restore or restart.')
        return
    stage_proof = json.loads(args.proof.read_text())
    if not stage_proof.get('passed') or stage_proof.get('tests', 0) < 176 or stage_proof.get('skips') != 0:
        raise ValueError('full_176_staging_tests_required')
    if set(stage_proof['hashes']) != set(FILES):
        raise ValueError('exact_staged_files_required')
    policies = {rel: sha(ROOT / rel) for rel in [
        'execution_layer_v4/config/settings.json', 'execution_layer_v4/config/successor_demo_activation_v2.json']}
    with maintenance_lock():
        for rel in FILES:
            if rel in stage_proof['baseline']:
                if sha(ROOT / rel) != stage_proof['baseline'][rel]:
                    raise ValueError('tested_preimage_drift:' + rel)
            elif (ROOT / rel).exists():
                raise ValueError('unexpected_new_file:' + rel)
            if sha(STAGE / Path(rel).name) != stage_proof['hashes'][rel]:
                raise ValueError('staged_code_drift:' + rel)
        b = ROOT / 'backups' / ('profit_lock_read_preparation_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        b.mkdir()
        shutil.copy2(args.proof, b / 'staging-proof.json')
        originals = dict(stage_proof['baseline'])
        for rel in originals:
            saved = b / rel; saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, saved)
        for rel in FILES:
            dest = ROOT / rel; pending = dest.with_suffix('.profit-pending')
            shutil.copy2(STAGE / Path(rel).name, pending)
            if dest.exists():
                pending.chmod(dest.stat().st_mode & 0o777)
            pending.replace(dest)
        subprocess.run(['bash', '-n', str(ROOT / FILES[1])], check=True)
    modules = ['execution_layer_v4.tests.test_profit_lock_read_preparation',
               'execution_layer_v4.tests.test_manage_stage_lock_fairness',
               'execution_layer_v4.tests.test_lifecycle_publication_guard',
               'execution_layer_v4.tests.test_profit_lock_mirror_tp2_fail_open',
               'execution_layer_v4.tests.test_successor_partial_exit_v2',
               'execution_layer_v4.tests.test_successor_v4_intent_v2']
    result = subprocess.run(['python', '-m', 'unittest', *modules], cwd=ROOT, capture_output=True, text=True)
    (b / 'tests.txt').write_text(result.stdout + result.stderr)
    passed = result.returncode == 0 and 'Ran 45 tests' in result.stderr and 'skipped=' not in result.stderr
    proof = dict(passed=passed, tests=45, staging_tests=stage_proof['tests'], skips=0,
                 original_hashes=originals, installed_hashes={rel: sha(ROOT / rel) for rel in FILES},
                 policies=policies, exchange_writes=0, restarts=0, write_budget_seconds=60,
                 action_corridor_unchanged=True, real_action_blackout_resolved=False)
    (b / 'proof.json').write_text(json.dumps(proof, indent=2))
    if not passed:
        with maintenance_lock():
            for rel in originals:
                shutil.copy2(b / rel, ROOT / rel)
        raise ValueError('installed_tests_failed_original_code_restored')
    if any(sha(ROOT / rel) != h for rel, h in policies.items()):
        raise ValueError('policy_drift')
    print(json.dumps(dict(backup=str(b), **proof)), flush=True)


if __name__ == '__main__':
    main()

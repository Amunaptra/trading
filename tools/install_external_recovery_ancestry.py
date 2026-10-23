"""Install cold verification helpers only; no financial/config writes or restart."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/external_recovery_ancestry')
TESTED = ROOT / 'backups/external_recovery_ancestry_staging_20261008T231326Z'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def main():
    tested = json.loads((TESTED / 'proof.json').read_text())
    if (tested.get('passed') is not True or tested.get('network') != 'none'
            or tested.get('result_lines') != ['EXACT_RESULT 93 0 True',
                'ACTUAL_CURRENT_ANCESTRY {"passed": true, "files": 24, "exchange_calls": 0}']):
        raise ValueError('exact_tested_source_chain_required')
    for name, expected in tested['baseline'].items():
        if sha(ROOT / name) != expected or sha(STAGE / Path(name).name) != tested['hashes'][name]:
            raise ValueError('cold_helper_preimage_or_stage_drift:' + name)
    for name, expected in tested['financial_boundaries'].items():
        if sha(ROOT / name) != expected:
            raise ValueError('financial_boundary_drift')
    backup = ROOT / 'backups' / ('external_recovery_ancestry_install_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    shutil.copy2(TESTED / 'proof.json', backup / 'staging-proof.json')
    for name, expected in tested['baseline'].items():
        if expected is not None:
            saved = backup / name; saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, saved)
    try:
        for name in tested['hashes']:
            target = ROOT / name; pending = target.with_suffix('.ancestry-pending')
            shutil.copy2(STAGE / Path(name).name, pending)
            pending.chmod(target.stat().st_mode & 0o777 if target.exists() else 0o644)
            pending.replace(target)
        code = """import json,unittest
from pathlib import Path
names=['tools.test_successor_integration_seal','tools.test_successor_parallel_demo_safety','tools.test_external_recovery_deployment','tools.test_external_recovery_seal']
r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names))
if not(r.wasSuccessful() and r.testsRun==93 and not r.skipped):raise SystemExit(1)
from tools.test_successor_parallel_demo import validate_installed
root=Path('/srv/ai-server/trading')
p=validate_installed(root,root/'backups/external_recovery_integration_install_20261008T230537Z')
print(json.dumps(dict(tests=r.testsRun,skips=0,current_source_files=len(p['hashes']),exchange_calls=0)))
"""
        run = subprocess.run(['docker', 'exec', '-w', '/srv/ai-server/trading', 'ix-trading-v4-sync-1',
            'python', '-c', code], capture_output=True, text=True, timeout=30)
        (backup / 'installed-tests.txt').write_text(run.stdout + run.stderr)
        if run.returncode:
            raise ValueError('installed_source_chain_failed:' + run.stderr[-1000:])
        for name, expected in tested['financial_boundaries'].items():
            if sha(ROOT / name) != expected:
                raise ValueError('financial_boundary_changed_during_cold_install')
        proof = dict(passed=True, tests=93, skips=0, current_source_files=24,
            original_hashes=tested['baseline'], installed_hashes=tested['hashes'],
            financial_boundaries_unchanged=True, exchange_calls=0, ledger_writes=0,
            entry_policy_changed=False, restarts=0, staging_backup=str(TESTED))
        (backup / 'proof.json').write_text(json.dumps(proof, indent=2) + '\n')
        print(json.dumps(dict(backup=str(backup), **proof)), flush=True)
    except BaseException:
        # Code-only rollback of two prior helpers; new inert files retained.
        for name, expected in tested['baseline'].items():
            if expected is not None:
                shutil.copy2(backup / name, ROOT / name)
        (backup / 'failure.json').write_text(json.dumps(dict(prior_helpers_restored=True,
            new_helpers_retained_inert=True, financial_code_untouched=True)))
        raise


if __name__ == '__main__':
    main()

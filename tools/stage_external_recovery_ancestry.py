"""Read-only test of source lineage; only cold evidence/helper deployment."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/external_recovery_ancestry')
FILES = ('tools/collect_successor_exit_integration_proof.py', 'tools/test_successor_parallel_demo.py',
         'tools/deploy_external_recovery_integration.py', 'tools/successor_external_recovery_seal.py',
         'tools/test_external_recovery_seal.py', 'tools/test_external_recovery_deployment.py')
INSTALL = 'external_recovery_integration_install_20261008T230537Z'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def main():
    b = ROOT / 'backups' / ('external_recovery_ancestry_staging_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    b.mkdir()
    shutil.copytree(ROOT / 'tools', b / 'tools', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    baseline = {name: sha(ROOT / name) for name in FILES}
    for name in FILES:
        shutil.copy2(STAGE / Path(name).name, b / name)
    shutil.copy2(__file__, b / Path(__file__).name)
    original = json.loads((ROOT / 'backups' / INSTALL / 'proof.json').read_text())
    boundaries = {name: sha(ROOT / name) for name in {**original['installed_hashes'], **original['sealed_unchanged']}}
    parents = sorted((ROOT / 'backups').glob('successor_dns_20*/proof.json'))
    if not parents:
        raise ValueError('exact_dns_parent_missing')
    parent = str(parents[-1].parent).replace(str(ROOT), '/srv/ai-server/trading')
    ancestry = dict(predecessor_backup=parent, exact_financial_preimage=original['original_hashes'])
    # This sidecar is cold verification evidence, not runtime authority/config.
    sidecar = ROOT / 'backups' / INSTALL / 'source-ancestry.json'
    if sidecar.exists() and json.loads(sidecar.read_text()) != ancestry:
        raise ValueError('existing_ancestry_conflict')
    sidecar.write_text(json.dumps(ancestry, indent=2) + '\n')
    image = subprocess.check_output(['docker', 'inspect', '--format={{.Image}}', 'ix-trading-v4-manager-1'], text=True).strip()
    code = """import json,unittest
from pathlib import Path
names=['tools.test_successor_integration_seal','tools.test_successor_parallel_demo_safety','tools.test_external_recovery_deployment','tools.test_external_recovery_seal']
r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names))
print('EXACT_RESULT',r.testsRun,len(r.skipped),r.wasSuccessful(),flush=True)
if not(r.wasSuccessful() and r.testsRun==93 and not r.skipped):raise SystemExit(1)
from tools.test_successor_parallel_demo import validate_installed
root=Path('/srv/ai-server/trading')
proof=validate_installed(root,root/'backups/external_recovery_integration_install_20261008T230537Z')
print('ACTUAL_CURRENT_ANCESTRY',json.dumps(dict(passed=True,files=len(proof['hashes']),exchange_calls=0)),flush=True)
"""
    run = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--read-only', '--memory', '512m',
        '--cpus', '.5', '--user', '1000:1000', '--tmpfs', '/tmp:rw,nosuid,size=64m,mode=1777',
        '-e', 'PYTHONDONTWRITEBYTECODE=1', '-v', str(ROOT) + ':/srv/ai-server/trading:ro',
        '-v', str(b / 'tools') + ':/srv/ai-server/trading/tools:ro', '-w', '/srv/ai-server/trading',
        image, 'python', '-c', code], capture_output=True, text=True, timeout=60)
    (b / 'tests.txt').write_text(run.stdout + run.stderr)
    if any(sha(ROOT / name) != expected for name, expected in boundaries.items()):
        raise ValueError('financial_source_drift_during_read_only_stage')
    proof = dict(passed=run.returncode == 0, baseline=baseline,
        hashes={name: sha(STAGE / Path(name).name) for name in FILES}, image=image,
        financial_boundaries=boundaries, network='none', canonical_code_changed=False,
        exchange_calls=0, ledger_writes=0, entry_policy_changed=False,
        result_lines=[line for line in run.stdout.splitlines() if line.startswith(('EXACT_RESULT', 'ACTUAL_CURRENT_ANCESTRY'))])
    (b / 'proof.json').write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps(dict(backup=str(b), **proof)), flush=True)
    if run.returncode:
        print(run.stderr[-4000:])
    raise SystemExit(run.returncode)


if __name__ == '__main__':
    main()

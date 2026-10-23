"""Stage/install only shared-public-capture missed-close repair, never main Collector."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/missing_closed_hour_repair')
CONTAINER = 'ix-trading-shared-public-capture-1'
FILES = ('research_lab/alpha_program_v1/shared_public_capture.py',
         'research_lab/alpha_program_v1/tests/test_shared_public_capture_scheduler.py',
         'research_lab/alpha_program_v1/tests/test_shared_public_store.py',
         'research_lab/alpha_program_v1/tests/test_missing_closed_hour_repair.py')
SOURCE_PREIMAGE = 'bb1636f3f175ca812735815b76205cda313c79434ea610e0f213b05a557bd36c'
MODULES = ['research_lab.alpha_program_v1.tests.test_' + name for name in (
    'missing_closed_hour_repair', 'shared_public_capture_scheduler',
    'shared_public_capture_receipt', 'shared_public_store', 'shared_public_protocol')]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def inventory():
    ids = subprocess.check_output(['docker', 'ps', '-q'], text=True).split()
    rows = json.loads(subprocess.check_output(['docker', 'inspect', *ids], text=True))
    return {row['Name'].lstrip('/'): dict(start=row['State']['StartedAt'], restart=row['RestartCount'],
        running=row['State']['Running'], oom=row['State']['OOMKilled']) for row in rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('stage', 'install', 'rollback'))
    parser.add_argument('--proof', type=Path)
    args = parser.parse_args()
    info = json.loads(subprocess.check_output(['docker', 'inspect', CONTAINER], text=True))[0]
    expected = ['python', '-m', 'research_lab.alpha_program_v1.shared_public_capture',
                '--request-interval-seconds', '1', '--request-budget', '240']
    if (info['Config']['Cmd'] != expected or info['Config']['User'] != '1000:1000'
            or not info['State']['Running'] or info['State']['OOMKilled']):
        raise ValueError('exact_shared_capture_owner_required')
    if args.mode != 'rollback' and sha(ROOT / FILES[0]) != SOURCE_PREIMAGE:
        raise ValueError('shared_capture_source_preimage_drift')
    generation = json.loads((ROOT / 'backups/external_recovery_integration_install_20261008T230537Z/proof.json').read_text())
    boundaries = {name: sha(ROOT / name) for name in {**generation['installed_hashes'], **generation['sealed_unchanged'],
        'execution_layer_v4/config/successor_demo_activation_v2.json': ''}}
    if args.mode == 'rollback':
        if args.proof is None or args.proof.resolve().parent.parent != ROOT / 'backups':
            raise ValueError('exact_install_proof_required')
        backup = args.proof.parent
        installed = json.loads(args.proof.read_text())
        if (not backup.name.startswith('missing_closed_hour_install_')
                or installed.get('financial_boundaries') != boundaries
                or any(sha(ROOT / name) != expected for name, expected in installed['installed_hashes'].items())
                or any(sha(backup / name) != expected for name, expected in installed['original_hashes'].items()
                       if expected is not None)):
            raise ValueError('rollback_code_or_financial_boundary_drift')
        before = inventory()
        for name, expected in installed['original_hashes'].items():
            if expected is None:
                continue  # New tests remain inert, never delete unknown data.
            pending = (ROOT / name).with_suffix('.missed-close-rollback')
            shutil.copy2(backup / name, pending)
            pending.chmod((ROOT / name).stat().st_mode & 0o777)
            pending.replace(ROOT / name)
        run = subprocess.run(['docker', 'restart', '--time', '30', CONTAINER], capture_output=True, text=True, timeout=40)
        after = inventory()
        result = dict(rollback=True, source_restored=sha(ROOT / FILES[0]) == SOURCE_PREIMAGE,
            shared_capture_restarted=run.returncode == 0,
            other_containers_unchanged=all(after.get(n) == s for n, s in before.items() if n != CONTAINER),
            financial_boundaries_unchanged=all(sha(ROOT / n) == h for n, h in boundaries.items()),
            new_tests_retained_inert=True, data_history_restored=False)
        (backup / 'rollback.json').write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result), flush=True)
        if not all(result[n] for n in ('source_restored', 'shared_capture_restarted',
                                      'other_containers_unchanged', 'financial_boundaries_unchanged')):
            raise ValueError('rollback_unverified')
        return
    if args.mode == 'stage':
        backup = ROOT / 'backups' / ('missing_closed_hour_stage_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir()
        shutil.copytree(ROOT / 'research_lab/alpha_program_v1/tests', backup / 'tests',
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        for name in FILES:
            target = backup / ('tests' if '/tests/' in name else '') / Path(name).name
            shutil.copy2(STAGE / Path(name).name, target)
        code = "import unittest;names=" + repr(MODULES) + ";r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names));print('EXACT_RESULT',r.testsRun,len(r.skipped),r.wasSuccessful());raise SystemExit(not(r.wasSuccessful() and r.testsRun==37 and not r.skipped))"
        run = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--read-only', '--memory', '512m',
            '--cpus', '.5', '--user', '1000:1000', '--tmpfs', '/tmp:rw,nosuid,size=64m,mode=1777',
            '-e', 'PYTHONDONTWRITEBYTECODE=1', '-v', str(ROOT) + ':/srv/ai-server/trading:ro',
            '-v', str(backup / 'tests') + ':/srv/ai-server/trading/research_lab/alpha_program_v1/tests:ro',
            '-v', str(backup / 'shared_public_capture.py') + ':/srv/ai-server/trading/research_lab/alpha_program_v1/shared_public_capture.py:ro',
            '-w', '/srv/ai-server/trading', info['Image'], 'python', '-c', code],
            capture_output=True, text=True, timeout=45)
        (backup / 'tests.txt').write_text(run.stdout + run.stderr)
        proof = dict(passed=run.returncode == 0, tests=37, skips=0, network='none',
            baseline={name: sha(ROOT / name) for name in FILES},
            hashes={name: sha(STAGE / Path(name).name) for name in FILES},
            financial_boundaries=boundaries, canonical_code_changed=False, exchange_calls=0,
            result_lines=[line for line in run.stdout.splitlines() if line.startswith('EXACT_RESULT')])
        (backup / 'proof.json').write_text(json.dumps(proof, indent=2) + '\n')
        print(json.dumps(dict(backup=str(backup), **proof)), flush=True)
        raise SystemExit(run.returncode)
    if args.proof is None or args.proof.resolve().parent.parent != ROOT / 'backups':
        raise ValueError('exact_stage_proof_required')
    proof = json.loads(args.proof.read_text())
    if (proof.get('passed') is not True or proof.get('result_lines') != ['EXACT_RESULT 37 0 True']
            or proof.get('network') != 'none' or proof.get('financial_boundaries') != boundaries):
        raise ValueError('exact_37_readonly_stage_required')
    for name in FILES:
        if sha(ROOT / name) != proof['baseline'][name] or sha(STAGE / Path(name).name) != proof['hashes'][name]:
            raise ValueError('capture_source_or_test_drift')
    before = inventory()
    backup = ROOT / 'backups' / ('missing_closed_hour_install_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    shutil.copy2(args.proof, backup / 'staging-proof.json')
    for name in FILES:
        if (ROOT / name).exists():
            saved = backup / name; saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, saved)
        pending = (ROOT / name).with_suffix('.missed-close-pending')
        shutil.copy2(STAGE / Path(name).name, pending)
        pending.chmod((ROOT / name).stat().st_mode & 0o777 if (ROOT / name).exists() else 0o644)
        pending.replace(ROOT / name)
    # Shared-public-capture is a credential-free hourly store owner, NOT the
    # main Collector, entry feed, V4, NAS, or another project. No App recreate.
    run = subprocess.run(['docker', 'restart', '--time', '30', CONTAINER], capture_output=True, text=True, timeout=40)
    (backup / 'restart.txt').write_text(run.stdout + run.stderr)
    after = inventory()
    unchanged = all(after.get(name) == state for name, state in before.items() if name != CONTAINER)
    financial_unchanged = all(sha(ROOT / name) == expected for name, expected in boundaries.items())
    result = dict(passed=run.returncode == 0 and unchanged and financial_unchanged,
        installed_hashes=proof['hashes'], original_hashes=proof['baseline'],
        single_shared_capture_restart=run.returncode == 0, other_containers_unchanged=unchanged,
        financial_boundaries_unchanged=financial_unchanged, financial_boundaries=boundaries,
        original_container=before.get(CONTAINER), current_container=after.get(CONTAINER),
        entry_policy_changed=False, main_collector_untouched=True, ledger_restored=False,
        tests=37, skips=0, live_repair_acceptance_pending=True)
    (backup / 'proof.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(backup=str(backup), **result)), flush=True)
    if not result['passed']:
        raise ValueError('shared_capture_install_not_verified')


if __name__ == '__main__':
    main()

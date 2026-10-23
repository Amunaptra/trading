"""Run hard process-death regression in current image, without network/runtime writes."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_process_crash_stage')
TEST = 'test_successor_process_crash_v2.py'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if not (STAGE / TEST).is_file():
        raise ValueError('staged_crash_test_required')
    backup = ROOT / 'backups' / ('successor_process_crash_staging_' +
                                datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    shutil.copytree(ROOT / 'execution_layer_v4/tests', backup / 'tests',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    shutil.copy2(STAGE / TEST, backup / 'tests' / TEST)
    shutil.copy2(Path(__file__), backup / 'runner.py')
    source = ROOT / 'execution_layer_v4/src/successor_dispatch_v2.py'
    before = sha(source)
    image = subprocess.run(['sudo', 'docker', 'inspect', '--format', '{{.Image}}',
                            'ix-trading-v4-manager-1'], check=True, capture_output=True,
                           text=True, timeout=15).stdout.strip()
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', image):
        raise ValueError('exact_current_manager_image_required')
    result = subprocess.run(['sudo', 'docker', 'run', '--rm', '--network', 'none',
        '--memory', '256m', '--cpus', '0.5', '--user', '1000:1000',
        '-v', str(ROOT) + ':/srv/ai-server/trading:ro',
        '-v', str(backup / 'tests') + ':/srv/ai-server/trading/execution_layer_v4/tests:ro',
        '-w', '/srv/ai-server/trading', image, 'python', '-m', 'unittest',
        'execution_layer_v4.tests.test_successor_process_crash_v2.ProcessCrashTests', '-v'],
        capture_output=True, text=True, timeout=90)
    log = result.stdout + result.stderr
    (backup / 'tests.txt').write_text(log)
    proof = dict(at_utc=datetime.now(timezone.utc).isoformat(),
        passed=result.returncode == 0 and 'Ran 3 tests' in log and 'skipped=' not in log
            and sha(source) == before,
        test_count=3 if 'Ran 3 tests' in log else None,
        phase_side_cases=6, recovery_passes_per_case=2,
        boundaries=['durable_claim_before_entry', 'external_commit_before_ack',
                    'external_protection_before_local_commit'],
        network='none', exchange='DISK_FAKE_ONLY', actual_exchange_crash_acceptance=False,
        abrupt_process_exit=True, exchange_writes=0, canonical_runtime_writes=0,
        canonical_code_changed=False, source_sha256=before,
        test_sha256=sha(backup / 'tests' / TEST), image=image,
        production_process_restarted=False, returncode=result.returncode,
        test_log=str(backup / 'tests.txt'))
    report = ROOT / 'research_lab/reports' / (backup.name + '.json')
    report.write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps(dict(report=str(report), **proof)), flush=True)
    if not proof['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()

"""Network-disabled current-image safety tests; no live code/runtime changes."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_process_crash_demo_stage')
FILES = ('test_successor_process_crash_demo.py', 'test_successor_process_crash_demo_safety.py',
         'stage_successor_process_crash_demo.py')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    backup = ROOT / 'backups' / ('successor_process_crash_demo_staging_' +
                                datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    source = backup / 'sources'
    source.mkdir(parents=True)
    for name in FILES:
        shutil.copy2(STAGE / name, source / name)
    financial = [ROOT / 'execution_layer_v4' / name for name in
                 ('successor_demo_consumer_v2.py', 'successor_demo_gateway_v2.py',
                  'src/successor_dispatch_v2.py', 'src/successor_demo_transport_v2.py')]
    before = {str(p.relative_to(ROOT)): sha(p) for p in financial}
    image = subprocess.run(['sudo', 'docker', 'inspect', '--format', '{{.Image}}',
                            'ix-trading-v4-manager-1'], check=True, capture_output=True,
                           text=True, timeout=15).stdout.strip()
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', image):
        raise ValueError('exact_current_manager_image_required')
    code = ("import tools,unittest;tools.__path__=['/tmp/probe',*tools.__path__];"
            "s=unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_process_crash_demo_safety');"
            "r=unittest.TextTestRunner(verbosity=2).run(s);"
            "raise SystemExit(0 if r.wasSuccessful() and not r.skipped and r.testsRun==22 else 1)")
    result = subprocess.run(['sudo', 'docker', 'run', '--rm', '--network', 'none',
        '--memory', '256m', '--cpus', '.5', '--user', '1000:1000',
        '-v', str(ROOT) + ':/srv/ai-server/trading:ro', '-v', str(source) + ':/tmp/probe:ro',
        '-w', '/srv/ai-server/trading', image, 'python', '-c', code],
        capture_output=True, text=True, timeout=120)
    log = result.stdout + result.stderr
    (backup / 'tests.txt').write_text(log)
    passed = (result.returncode == 0 and 'Ran 22 tests' in log and 'skipped=' not in log
              and before == {str(p.relative_to(ROOT)): sha(p) for p in financial})
    proof = dict(passed=passed, test_count=22 if 'Ran 22 tests' in log else None,
        network='none', canonical_code_changed=False, exchange_writes=0,
        helper_sha256=sha(source / FILES[0]), source_hashes=before, image=image,
        test_log=str(backup / 'tests.txt'))
    (source / 'staging-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
    report = ROOT / 'research_lab/reports' / (backup.name + '.json')
    report.write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps(dict(report=str(report), executable=str(source / FILES[0]), **proof)), flush=True)
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()

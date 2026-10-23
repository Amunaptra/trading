"""Read-only current-image regressions; never financial Demo acceptance."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path('/mnt/SlotEng/Project/trading')
MODULES = ['execution_layer_v4.tests.test_' + name for name in (
    'successor_dispatch_v2', 'successor_reservations_v2',
    'successor_protection_v2', 'successor_protection_lot_v2',
    'successor_partial_exit_v2', 'successor_exit_execution_v2',
    'successor_exit_race_v2', 'successor_external_close_v2',
    'successor_external_reader_v2', 'successor_external_recovery_v2',
    'successor_read_recovery_v2', 'successor_batch_v2',
    'successor_consumer_batch_v2', 'successor_consumer_parallel_v2',
    'ui_funding_basis')]


def sources():
    paths = list((ROOT / 'execution_layer_v4').glob('*.py'))
    paths += list((ROOT / 'execution_layer_v4/src').glob('*.py'))
    paths += [ROOT / (module.replace('.', '/') + '.py') for module in MODULES]
    paths += [ROOT / 'execution_layer_v4/config/settings.json',
              ROOT / 'execution_layer_v4/config/successor_demo_activation_v2.json']
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(set(paths))}


def main():
    before = sources()
    image = subprocess.check_output(['docker', 'inspect', '--format', '{{.Image}}',
                                    'ix-trading-v4-manager-1'], text=True).strip()
    backup = ROOT / 'backups' / ('successor_stability_regressions_' +
                                datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    code = ("import unittest,json;names=" + repr(MODULES) +
            ";s=unittest.defaultTestLoader.loadTestsFromNames(names);"
            "r=unittest.TextTestRunner(verbosity=2).run(s);"
            "print('EXACT_RESULT '+json.dumps(dict(tests=r.testsRun,skips=len(r.skipped),"
            "passed=r.wasSuccessful(),failures=len(r.failures),errors=len(r.errors))));"
            "raise SystemExit(not(r.wasSuccessful() and r.testsRun>0 and not r.skipped))")
    run = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--read-only',
        '--memory', '512m', '--cpus', '.5', '--user', '1000:1000',
        '--tmpfs', '/tmp:rw,nosuid,size=64m,mode=1777',
        '-e', 'PYTHONDONTWRITEBYTECODE=1', '-v', str(ROOT) + ':/srv/ai-server/trading:ro',
        '-w', '/srv/ai-server/trading', image, 'python', '-c', code],
        capture_output=True, text=True, timeout=60)
    (backup / 'tests.txt').write_text(run.stdout + run.stderr)
    lines = [s for s in run.stdout.splitlines() if s.startswith('EXACT_RESULT ')]
    result = json.loads(lines[-1][13:]) if lines else {}
    proof = dict(passed=run.returncode == 0 and before == sources(), result=result,
        modules=MODULES, source_hashes=before, image=image, network='none',
        canonical_source_unchanged=before == sources(), exchange_calls=0,
        financial_writes=0, service_restarts=0, evidence_tier='DETERMINISTIC_REGRESSION',
        actual_partial_fill_proven=False, actual_stop_race_proven=False,
        economic_validation=False, overall_goal_complete=False)
    (backup / 'proof.json').write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps(dict(backup=str(backup), passed=proof['passed'], result=result)), flush=True)
    if not proof['passed']:
        print(run.stderr[-9000:], flush=True)
        raise SystemExit(1)


if __name__ == '__main__':
    main()

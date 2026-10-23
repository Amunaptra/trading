"""Test local external recovery integration without changing live financial code."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/external_recovery_integration')
FILES = [
    'execution_layer_v4/successor_demo_gateway_v2.py',
    'execution_layer_v4/src/successor_dispatch_v2.py',
    'execution_layer_v4/src/successor_reservations_v2.py',
    'execution_layer_v4/src/successor_external_close_v2.py',
    'execution_layer_v4/tests/test_successor_external_close_v2.py',
    'execution_layer_v4/tests/test_successor_external_reader_v2.py',
    'execution_layer_v4/tests/test_successor_external_recovery_v2.py',
    'execution_layer_v4/tests/test_successor_exit_race_v2.py',
]
BASELINE = {
    FILES[0]: 'a7c292385d0c0fe3c7f9c49a3e4ee2a716b7a0ca329323a0e546d85c232944c5',
    FILES[1]: '66ae9cb5230d917090b1bbf8e1b0035579c412cb1d41529c953c6a45bed70aed',
    FILES[2]: 'fe4be042287a3787d49c0414cc588d187a43872df37aa1fd3192a9d0619d46f3',
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    for name, expected in BASELINE.items():
        if sha(ROOT / name) != expected:
            raise ValueError('canonical_source_drift:' + name)
    backup = ROOT / 'backups' / ('external_recovery_integration_stage_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    for folder in ('src', 'tests'):
        shutil.copytree(ROOT / 'execution_layer_v4' / folder, backup / folder,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for name in FILES:
        source = STAGE / Path(name).name
        destination = backup / (Path(name).relative_to('execution_layer_v4') if '/src/' in name or '/tests/' in name else Path(name).name)
        shutil.copy2(source, destination)
    shutil.copy2(__file__, backup / Path(__file__).name)
    image = subprocess.check_output(['docker', 'inspect', '--format={{.Image}}', 'ix-trading-v4-manager-1'], text=True).strip()
    code = """import unittest
names=['dispatch','consumer_parallel','consumer_batch','protection','protection_lot','partial_exit','external_close','external_reader','external_recovery','exit_race','exit_execution','evaluation','reservations']
suite=unittest.defaultTestLoader.loadTestsFromNames(['execution_layer_v4.tests.test_successor_'+n+'_v2' for n in names])
result=unittest.TextTestRunner(verbosity=2).run(suite)
print('EXACT_RESULT',result.testsRun,len(result.skipped),result.wasSuccessful())
raise SystemExit(not(result.wasSuccessful() and result.testsRun>=100 and not result.skipped))
"""
    mounts = [str(ROOT) + ':/srv/ai-server/trading:ro',
              str(backup / 'src') + ':/srv/ai-server/trading/execution_layer_v4/src:ro',
              str(backup / 'tests') + ':/srv/ai-server/trading/execution_layer_v4/tests:ro',
              str(backup / 'successor_demo_gateway_v2.py') + ':/srv/ai-server/trading/execution_layer_v4/successor_demo_gateway_v2.py:ro']
    command = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--memory', '512m', '--cpus', '.5',
               '--user', '1000:1000', '--tmpfs', '/tmp:rw,nosuid,size=64m,mode=1777', '-e', 'PYTHONDONTWRITEBYTECODE=1']
    for mount in mounts:
        command += ['-v', mount]
    command += ['-w', '/srv/ai-server/trading', image, 'python', '-c', code]
    run = subprocess.run(command, capture_output=True, text=True, timeout=120)
    (backup / 'linux-tests.txt').write_text(run.stdout + run.stderr)
    for name, expected in BASELINE.items():
        if sha(ROOT / name) != expected:
            raise ValueError('canonical_source_changed_during_stage:' + name)
    proof = dict(backup=str(backup), passed=run.returncode == 0, image=image,
                 network='none', canonical_code_changed=False, exchange_writes=0, ledger_writes=0,
                 local_sources={name: sha(STAGE / Path(name).name) for name in FILES},
                 result_lines=[line for line in run.stdout.splitlines() if line.startswith('EXACT_RESULT')])
    (backup / 'proof.json').write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps(proof), flush=True)
    raise SystemExit(run.returncode)


if __name__ == '__main__':
    main()

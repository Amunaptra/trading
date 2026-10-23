"""Archive staged test tools and isolated Linux proof; never install live code."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


def main():
    root = Path('/mnt/SlotEng/Project/trading')
    staged = Path('/tmp/successor_partial_cleanup_tools')
    names = ('test_successor_full_universe_demo.py', 'test_successor_partial_probe_cleanup.py',
             'profile_successor_capacity_demo.py', 'test_profile_successor_capacity_demo.py',
             'run_successor_partial_cleanup_tests.py', 'test_successor_parallel_demo.py',
             'test_successor_parallel_demo_safety.py', 'run_successor_parallel_demo_staged.py',
             'test_successor_final_read_recovery.py', 'test_successor_engineering_schedule.py')
    boundaries = ('execution_layer_v4/successor_demo_consumer_v2.py',
                  'execution_layer_v4/successor_demo_gateway_v2.py',
                  'execution_layer_v4/src/successor_dispatch_v2.py',
                  'execution_layer_v4/src/successor_reservations_v2.py',
                  'execution_layer_v4/config/settings.json',
                  'execution_layer_v4/config/successor_demo_activation_v2.json')
    def hashes():
        return {p: hashlib.sha256((root/p).read_bytes()).hexdigest() for p in boundaries}
    before = hashes()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = root/'backups'/('partial_probe_cleanup_stage_'+stamp)
    archived = backup/'tools'
    archived.mkdir(parents=True)
    for name in names:
        shutil.copy2(staged/name, archived/name)
    image = subprocess.check_output(['docker', 'inspect', '--format', '{{.Image}}',
                                    'ix-trading-v4-manager-1'], text=True).strip()
    run = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--read-only',
        '--memory', '512m', '--cpus', '.5', '--user', '1000:1000',
        '--tmpfs', '/tmp:rw,nosuid,size=64m,mode=1777',
        '-e', 'PYTHONDONTWRITEBYTECODE=1', '-e', 'PYTHONPATH=/srv/ai-server/trading',
        '-v', str(root)+':/srv/ai-server/trading:ro', '-v', str(archived)+':/stage:ro',
        '-w', '/srv/ai-server/trading', image, 'python', '/stage/run_successor_partial_cleanup_tests.py'],
        capture_output=True, text=True, timeout=60)
    (backup/'tests.txt').write_text(run.stdout+run.stderr)
    lines = [line for line in run.stdout.splitlines() if line.startswith('{"tests":')]
    result = json.loads(lines[-1]) if lines else {}
    proof = dict(passed=run.returncode==0 and result.get('passed') is True and before==hashes(),
        result=result, image=image, source_hashes=before, canonical_unchanged=before==hashes(),
        tool_hashes={name:hashlib.sha256((archived/name).read_bytes()).hexdigest() for name in names},
        financial_writes=0, exchange_requests=0, service_restarts=0,
        test_tools_only=True, actual_partial_exit_proven=False, actual_capacity_proven=False)
    (backup/'proof.json').write_text(json.dumps(proof, indent=2))
    print(json.dumps(dict(backup=str(backup), **proof)), flush=True)
    raise SystemExit(0 if proof['passed'] else 1)


if __name__ == '__main__':
    main()

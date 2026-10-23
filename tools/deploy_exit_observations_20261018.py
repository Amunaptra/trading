"""Approved audit-only deployment; exact diff, backup, shared lock, one consumer."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import time

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_exit_observations_20261018')
FILES = ('execution_layer_v4/src/successor_exit_observations_v1.py',
         'execution_layer_v4/src/successor_reservations_v2.py',
         'execution_layer_v4/successor_demo_gateway_v2.py')
OLD = {
    FILES[1]: '25a4610a07f6bf6d018d9727b8309cc76c79c418a731a61d28dd9db9c465be15',
    FILES[2]: '1f89fb0e9abeaf9c4e637aff641773298da4c6e22ecd5d21e50f5bc975682c40',
}


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def old_text(relative, text):
    if relative.endswith('successor_reservations_v2.py'):
        for indent in ('            ', '                '):
            addition = (indent+'from .successor_exit_observations_v1 import retain_exit_algo_observations\n'
                        +indent+'retain_exit_algo_observations(payload, exit_evidence)\n')
            if text.count(addition) != 1: raise ValueError('unexpected_audit_diff')
            text = text.replace(addition, '')
        return text
    replacements = (
        ('orders={};legs={};observations=[]', 'orders={};legs={}'),
        ('            observations.append(dict(received_at_ms=milliseconds(),response=dict(row)))\n', ''),
        ('owned_algo_ids=list(legs),\n            algo_observations=observations)', 'owned_algo_ids=list(legs))'))
    for new, old in replacements:
        if text.count(new) != 1: raise ValueError('unexpected_gateway_diff')
        text = text.replace(new, old)
    return text


def main():
    output = STAGE/'deployment_v1.json'
    if output.exists(): raise ValueError('one_shot_deploy')
    # Test result produced inside the real manager image, not host Python.
    tests = json.loads(subprocess.check_output(['docker', 'exec', 'ix-trading-v4-manager-1',
        'cat', '/tmp/successor_exit_observations_20261018/staged_tests_v1.json']))
    if tests['tests_run'] < 84 or tests['failures'] or tests['errors'] or tests['skipped']:
        raise ValueError('full_image_tests_required')
    staged = {relative: STAGE/Path(relative).relative_to('execution_layer_v4') for relative in FILES}
    for relative, pin in OLD.items():
        if sha(ROOT/relative) != pin or old_text(relative, staged[relative].read_text()) != (ROOT/relative).read_text():
            raise ValueError('live_drift_or_non_audit_change:'+relative)
    if (ROOT/FILES[0]).exists(): raise ValueError('new_helper_must_be_absent')
    for relative, path in staged.items():
        compile(path.read_bytes(), str(path), 'exec')
        tested = next(r for r in tests['modules'].values() if r['path'].endswith(str(Path(relative).relative_to('execution_layer_v4'))))
        if tested['sha256'] != sha(path): raise ValueError('untested_staged_bytes')
    seal = ROOT/'data_lake/research/successor_prospective_evidence_20261018_v1/seal_v1.json'
    original_seal = sha(seal)
    pins = json.loads(seal.read_bytes())['source_financial_pins']
    evaluation_pin = json.loads(seal.read_bytes())['evaluation_policy_sha256']
    evaluation = ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'
    if sha(evaluation) != evaluation_pin: raise ValueError('evaluation_policy_drift')
    for relative, pin in pins.items():
        if sha(ROOT/relative) != pin: raise ValueError('preexisting_policy_drift:'+relative)
    # The lock lives inside manager's /tmp namespace, shared with actual writers.
    locker = """import fcntl,sys,time
f=open('/tmp/execution-layer-v4-write.lock','a+');deadline=time.monotonic()+20
while True:
 try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);break
 except BlockingIOError:
  if time.monotonic()>deadline:raise RuntimeError('lock_deadline')
  time.sleep(.1)
print('LOCKED',flush=True);sys.stdin.readline()
"""
    lock = subprocess.Popen(['docker', 'exec', '-i', 'ix-trading-v4-manager-1', 'python3', '-c', locker],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    backup = None; changed = []
    try:
        if lock.stdout.readline().strip() != 'LOCKED': raise ValueError('write_lock_required')
        runtime = ROOT/'execution_layer_v4/runtime'
        status = json.loads((runtime/'successor_demo_consumer_v2.json').read_bytes())
        if not 0 <= time.time()*1000-status['generated_at_ms'] <= 10000: raise ValueError('fresh_consumer_required')
        with closing(sqlite3.connect((runtime/'successor_reservations_v2.sqlite3').as_uri()+'?mode=ro', uri=True)) as db:
            if db.execute("SELECT count(*) FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED')").fetchone()[0]:
                raise ValueError('flat_idle_boundary_required_no_changes')
        snapshot = json.loads((runtime/'exchange_ui_snapshot.json').read_bytes())
        if snapshot['positions'] or snapshot['open_orders']:
            raise ValueError('existing_private_snapshot_not_flat')
        if not 0 <= time.time()-datetime.fromisoformat(snapshot['updated_at']).timestamp() < 60:
            raise ValueError('fresh_existing_private_snapshot_required')
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        backup = ROOT/'backups'/('successor_exit_observations_'+stamp); backup.mkdir(exist_ok=False)
        shutil.copy2(STAGE/'rollback_exit_observations_20261018.py',backup/'rollback_exit_observations_20261018.py')
        old_pid = 1099594
        command = subprocess.check_output(['docker','exec','ix-trading-v4-manager-1','cat',f'/proc/{old_pid}/cmdline'])
        if b'execution_layer_v4.successor_demo_consumer_v2' not in command: raise ValueError('exact_consumer_identity')
        for relative in FILES:
            target = ROOT/relative
            properties = target.stat() if target.exists() else (ROOT/FILES[1]).stat()
            if target.exists():
                saved = backup/relative; saved.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(target, saved)
                if sha(target) != OLD[relative]: raise ValueError('concurrent_source_change')
            fd, name = tempfile.mkstemp(prefix='.exit_observation_', dir=target.parent)
            temp = Path(name)
            try:
                with os.fdopen(fd,'wb') as stream:
                    stream.write(staged[relative].read_bytes()); stream.flush(); os.fsync(stream.fileno())
                os.chmod(temp, properties.st_mode); os.chown(temp, properties.st_uid, properties.st_gid)
                os.replace(temp, target)
                changed.append(relative)
            finally:
                if temp.exists(): temp.unlink()
        if sha(seal) != original_seal: raise ValueError('seal_must_remain_immutable')
        after = {relative:sha(ROOT/relative) for relative in FILES}
        unchanged = {relative:sha(ROOT/relative) for relative in pins if relative not in OLD}
        if any(unchanged[k] != pins[k] for k in unchanged): raise ValueError('financial_policy_changed')
        if sha(evaluation) != evaluation_pin: raise ValueError('evaluation_policy_changed')
        proof = dict(installed_at=datetime.now(timezone.utc).isoformat(), backup=str(backup),
            previous_sha256=OLD, installed_sha256=after, unchanged_policy_pins=unchanged,
            seal_sha256_unchanged=original_seal, source_diff_audit_only_verified=True,
            old_consumer_pid=old_pid, previous_consumer_epoch_ms=status['counters']['started_at_ms'],
            requires_consumer_reload=True, container_restart=False, extra_exchange_probe_requests=0,
            evaluation_policy_sha256_unchanged=evaluation_pin,
            read_only_reader_will_report_original_hash_drift=True, economic_cure_established=False)
        with output.open('x') as stream: json.dump(proof, stream, sort_keys=True, indent=2)
        with (backup/'deployment_v1.json').open('x') as stream: json.dump(proof, stream, sort_keys=True, indent=2)
        # No app/server restart or direct entry/exit. Existing manager restarts its singleton.
        subprocess.run(['docker','exec','ix-trading-v4-manager-1','python3','-c',
                        f'import os,signal;os.kill({old_pid},signal.SIGTERM)'], check=True, timeout=10)
        print(json.dumps(proof))
    except BaseException:
        # Before a successful receipt, restore all replaced existing modules.
        # The unused new helper can remain; no old source imports it.
        if backup is not None and not output.exists():
            for relative in reversed(changed):
                if relative not in OLD: continue
                saved = backup/relative
                if sha(saved) != OLD[relative]: raise RuntimeError('rollback_backup_drift')
                target = ROOT/relative
                fd, name = tempfile.mkstemp(prefix='.exit_observation_rollback_', dir=target.parent)
                os.close(fd); temporary = Path(name)
                shutil.copy2(saved, temporary)
                properties = saved.stat(); os.chown(temporary, properties.st_uid, properties.st_gid)
                os.replace(temporary, target)
        raise
    finally:
        if lock.stdin: lock.stdin.close()
        lock.wait(timeout=10)


if __name__ == '__main__': main()

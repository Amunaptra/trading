"""Scoped manager-locked external-recovery cutover; retain natural positions."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import time

ROOT = Path('/srv/ai-server/trading')
STAGE = Path('/tmp/external_recovery_integration')
POLICY = ROOT / 'execution_layer_v4/config/successor_demo_activation_v2.json'
STAGED = ROOT / 'backups/external_recovery_integration_stage_20261008T230024Z'
REPLAY = ROOT / 'research_lab/reports/successor_external_recovery_replay_20261008T230254Z.json'
FILES = (
    'execution_layer_v4/successor_demo_gateway_v2.py',
    'execution_layer_v4/src/successor_dispatch_v2.py',
    'execution_layer_v4/src/successor_reservations_v2.py',
    'execution_layer_v4/src/successor_external_close_v2.py',
    'execution_layer_v4/tests/test_successor_external_close_v2.py',
    'execution_layer_v4/tests/test_successor_external_reader_v2.py',
    'execution_layer_v4/tests/test_successor_external_recovery_v2.py',
    'execution_layer_v4/tests/test_successor_exit_race_v2.py',
)
BASELINE = dict(zip(FILES[:3], (
    'a7c292385d0c0fe3c7f9c49a3e4ee2a716b7a0ca329323a0e546d85c232944c5',
    '66ae9cb5230d917090b1bbf8e1b0035579c412cb1d41529c953c6a45bed70aed',
    'fe4be042287a3787d49c0414cc588d187a43872df37aa1fd3192a9d0619d46f3')))
SEALED = {
    'execution_layer_v4/successor_demo_consumer_v2.py': 'ec7e28353f0e5da8bc8b5a13d075337f0e5348de6f9abb819d4a0551828136e4',
    'execution_layer_v4/src/successor_demo_transport_v2.py': '36ad483a3559deadb48f78e69f2f5a6e78741786d356eda77096074cf5b05b29',
    'execution_layer_v4/src/successor_exit_execution_v2.py': '601bb422f678e3f68019837dd0fb69cdfcd3a2170ebbdc2b87847667e8bc83c3',
    'execution_layer_v4/config/settings.json': 'a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690',
}
MODULES = ['execution_layer_v4.tests.test_successor_' + name + '_v2' for name in (
    'dispatch', 'consumer_parallel', 'consumer_batch', 'protection', 'protection_lot',
    'partial_exit', 'external_close', 'external_reader', 'external_recovery',
    'exit_race', 'exit_execution', 'evaluation', 'reservations')]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def validated_sources(stage, replay, log):
    if (stage.get('passed') is not True or stage.get('network') != 'none'
            or stage.get('canonical_code_changed') is not False
            or stage.get('exchange_writes') != 0 or stage.get('ledger_writes') != 0
            or stage.get('result_lines') != ['EXACT_RESULT 106 0 True']
            or 'Ran 106 tests' not in log or '\nOK\n' not in log or 'skipped=' in log
            or set(stage.get('local_sources', {})) != set(FILES)):
        raise ValueError('exact_106_staging_required')
    hashes = stage['local_sources']
    if (replay.get('evidence_type') != 'ACTUAL_ENA_FRESH_SIGNED_READ_REAL_DISPATCHER_DISPOSABLE_LEDGER'
            or replay.get('result') != dict(status='CLOSED', released=True, classification='EXTERNAL_INTERVENTION')
            or replay.get('repeat', {}).get('released') is not False
            or replay.get('canonical_row_unchanged') is not True
            or replay.get('canonical_code_changed') is not False
            or replay.get('exchange_writes') != 0 or replay.get('canonical_ledger_writes') != 0
            or replay.get('external_closure', {}).get('strategy_evaluation_eligible') is not False
            or replay.get('source_hashes') != {Path(name).name: hashes[name] for name in FILES[:4]}):
        raise ValueError('exact_actual_ENA_replay_required')
    return hashes


def refresh_child(pid):
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 5
    while Path('/proc', str(pid)).exists():
        if time.monotonic() >= deadline:
            raise ValueError('old_consumer_drain_timeout_entries_paused')
        time.sleep(.05)
    with (ROOT / 'execution_layer_v4/logs/successor_demo_consumer_v2.log').open('a') as log:
        return subprocess.Popen(['python3', '-m', 'execution_layer_v4.successor_demo_consumer_v2',
            '--root', str(ROOT)], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log,
            stderr=subprocess.STDOUT, start_new_session=True).pid


def main():
    from tools.successor_writer_namespace import require_manager_namespace
    old_pid = require_manager_namespace()  # Before constructor, lock or mutation.
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.successor_protected_refresh_boundary import verified_boundary
    from tools.verify_successor_full_universe import account_evidence, verify
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('install', 'enable', 'rollback'))
    parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    stage = json.loads((STAGED / 'proof.json').read_text())
    replay = json.loads(REPLAY.read_text())
    hashes = validated_sources(stage, replay, (STAGED / 'linux-tests.txt').read_text())
    for name, expected in SEALED.items():
        if sha(ROOT / name) != expected:
            raise ValueError('sealed_source_drift:' + name)
    with maintenance_lock():
        if not 20 <= int(time.time()) % 300 <= 200:
            raise ValueError('outside_maintenance_window_no_change')
        ledger_path = ROOT / 'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
        ledger = SuccessorReservations(ledger_path)
        rows = ledger.active()
        boundary = verified_boundary(rows, account_evidence(ROOT))
        policy = json.loads(POLICY.read_text())
        if args.mode == 'rollback':
            backup = args.backup
            if backup is None or backup.resolve().parent != ROOT / 'backups' or not backup.name.startswith('external_recovery_integration_install_'):
                raise ValueError('exact_install_backup_required')
            original = json.loads((backup / 'activation.json').read_text())
            if (policy not in (original, dict(original, orders_enabled=False))
                    or any(sha(ROOT / name) != expected for name, expected in hashes.items())
                    or any(sha(backup / name) != expected for name, expected in BASELINE.items())):
                raise ValueError('rollback_source_or_policy_drift')
            atomic(POLICY, dict(original, orders_enabled=False))
            for name in BASELINE:
                target = ROOT / name
                pending = target.with_suffix('.external-recovery-rollback')
                shutil.copy2(backup / name, pending)
                pending.chmod(target.stat().st_mode & 0o777)
                pending.replace(target)
            child_pid = refresh_child(old_pid)
            atomic(backup / 'rollback.json', dict(original_financial_sources_restored=True,
                entries_stay_paused=True, ledger_restored=False, new_module_tests_retained_inert=True,
                protected_boundary=boundary, child_pid=child_pid, app_restarts=0))
            print(json.dumps(dict(backup=str(backup), rolled_back=True, orders_enabled=False,
                protected_symbols=[row['symbol'] for row in boundary])))
            return
        if args.mode == 'enable':
            backup = args.backup
            if backup is None or backup.resolve().parent != ROOT / 'backups' or not backup.name.startswith('external_recovery_integration_install_'):
                raise ValueError('exact_install_backup_required')
            proof = json.loads((backup / 'proof.json').read_text())
            original = json.loads((backup / 'activation.json').read_text())
            if (proof.get('passed') is not True or proof.get('installed_hashes') != hashes
                    or policy != dict(original, orders_enabled=False)
                    or any(sha(ROOT / name) != expected for name, expected in hashes.items())):
                raise ValueError('exact_installed_paused_policy_required')
            allowed = {row['candidate_id'] for row in proof['protected_boundary']}
            verified_boundary(rows, account_evidence(ROOT), allowed)
            status = json.loads((ROOT / 'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
            if (not 0 <= int(time.time() * 1000) - status['generated_at_ms'] < 5000
                    or status.get('state') != 'ENTRY_DISABLED_RECOVERY_ONLY'
                    or status.get('counters', {}).get('started_at_ms', 0) < proof['refresh_started_at_ms']
                    or status.get('demo_quotes', {}).get('connected_connection_count') != 16):
                raise ValueError('fresh_new_paused_consumer_required')
            accepted = verify(ROOT)
            if not accepted['accepted']:
                raise ValueError('runtime_verification_failed')
            atomic(POLICY, original)
            atomic(backup / 'enabled.json', dict(original_policy_restored_exact=True,
                current_owner_pid=old_pid, protected_boundary=boundary, exchange_writes_by_tool=0,
                at_utc=datetime.now(timezone.utc).isoformat()))
            print(json.dumps(dict(backup=str(backup), orders_enabled=original['orders_enabled'],
                policy_restored_exact=True, protected_symbols=[row['symbol'] for row in boundary])))
            return
        for name, expected in BASELINE.items():
            if sha(ROOT / name) != expected:
                raise ValueError('tested_preimage_drift:' + name)
        for name in FILES[3:]:
            if (ROOT / name).exists():
                raise ValueError('unexpected_new_file:' + name)
        for name, expected in hashes.items():
            if sha(STAGE / Path(name).name) != expected:
                raise ValueError('stage_drift:' + name)
            compile((STAGE / Path(name).name).read_bytes(), name, 'exec')
        if policy.get('orders_enabled') is not True or policy.get('mode') != 'ACTIVE_DEMO':
            raise ValueError('exact_active_policy_required')
        backup = ROOT / 'backups' / ('external_recovery_integration_install_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir()
        atomic(backup / 'activation.json', policy)
        atomic(backup / 'staging-proof.json', stage)
        shutil.copy2(REPLAY, backup / REPLAY.name)
        shutil.copy2(__file__, backup / Path(__file__).name)
        for name in BASELINE:
            saved = backup / name
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, saved)
        with sqlite3.connect(ledger_path) as source, sqlite3.connect(backup / 'reservations_evidence.sqlite3') as destination:
            source.backup(destination)  # Evidence only, never restored.
        atomic(POLICY, dict(policy, orders_enabled=False))
        refreshed = False
        try:
            for name in FILES:
                target = ROOT / name
                pending = target.with_suffix('.external-recovery-pending')
                shutil.copy2(STAGE / Path(name).name, pending)
                pending.chmod(target.stat().st_mode & 0o777 if target.exists() else 0o644)
                pending.replace(target)
            run = subprocess.run(['python3', '-m', 'unittest', *MODULES], cwd=ROOT,
                capture_output=True, text=True, timeout=30)
            (backup / 'installed-tests.txt').write_text(run.stdout + run.stderr)
            if run.returncode or 'Ran 106 tests' not in run.stderr or 'skipped=' in run.stderr:
                raise ValueError('installed_106_tests_required')
            verified_boundary(ledger.active(), account_evidence(ROOT), {row['candidate_id'] for row in rows})
            at = int(time.time() * 1000)
            refreshed = True
            child_pid = refresh_child(old_pid)
            atomic(backup / 'proof.json', dict(passed=True, tests=106, skips=0,
                original_hashes=BASELINE, installed_hashes=hashes, sealed_unchanged=SEALED,
                staging_backup=str(STAGED), actual_replay=str(REPLAY),
                protected_boundary=boundary, old_pid=old_pid, child_pid=child_pid,
                refresh_started_at_ms=at, external_recovery_atomic=True,
                exchange_writes_by_tool=0, ledger_restored=False, app_restarts=0,
                orders_enabled=False))
        except BaseException:
            if not refreshed:
                for name in BASELINE:
                    shutil.copy2(backup / name, ROOT / name)
            atomic(backup / 'failure.json', dict(entries_stay_paused=True, refresh_started=refreshed))
            raise
        print(json.dumps(dict(backup=str(backup), passed=True, tests=106,
            child_pid=child_pid, orders_enabled=False, protected_symbols=[row['symbol'] for row in boundary])))


if __name__ == '__main__':
    main()

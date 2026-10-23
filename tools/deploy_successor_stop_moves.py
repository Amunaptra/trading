"""Durable stop move cutover; same V4 lock, protected child refresh only."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from tools import deploy_management_snapshot as deployment

ALLOW_EXISTING_PENDING = False


def pending_refresh_evidence(rows, *, allowed=False):
    """No pending mutation: only the narrow reject fix can preserve old claims."""
    from execution_layer_v4.src.successor_stop_moves_v2 import validate_pending
    result = {}
    for row in rows:
        pending = row.get('pending_stop_move')
        if pending is not None:
            if not allowed: raise ValueError('pending_move_no_code_cutover')
            validate_pending(row, pending)
            result[row['candidate_id']] = json.loads(json.dumps(pending))
    return result


def main():
    deployment.LABEL = 'successor_stop_moves'
    deployment.STAGE = Path('/tmp/successor_stop_moves_stage')
    deployment.EXPECTED_STAGE = 216
    deployment.EXPECTED_INSTALLED = 81
    # These original journal guarantees are already explicit in cutover proof.
    deployment.EXTRA_EVIDENCE = {}
    deployment.FILES = ['execution_layer_v4/src/successor_stop_moves_v2.py',
        'execution_layer_v4/src/successor_reservations_v2.py',
        'execution_layer_v4/successor_demo_gateway_v2.py',
        'execution_layer_v4/profit_lock_mirror_once.py',
        'execution_layer_v4/tests/test_successor_stop_moves_v2.py']
    deployment.MODULES += ['execution_layer_v4.tests.test_management_flat_evidence',
        'execution_layer_v4.tests.test_successor_stop_moves_v2']
    if len(sys.argv) > 1 and sys.argv[1] == 'stage':
        deployment.main()
        return
    cutover()


def cutover():
    from tools.deploy_successor_quote_shards import ROOT, POLICY, sha, refresh, consumer_pids
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.verify_successor_full_universe import account_evidence
    from tools.successor_protected_refresh_boundary import verified_boundary
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('install', 'enable', 'pause', 'rollback', 'enable-rollback'))
    parser.add_argument('--proof', type=Path); parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    active = lambda: SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active()

    def start_child():
        ids = refresh()
        deadline = time.monotonic()+5
        while any(Path('/proc', str(pid)).exists() for pid in ids):
            if time.monotonic() >= deadline: raise ValueError('old_consumer_not_exited_entries_paused')
            time.sleep(.05)
        with (ROOT/'execution_layer_v4/logs/successor_demo_consumer_v2.log').open('a') as log:
            child = subprocess.Popen(['python3', '-m', 'execution_layer_v4.successor_demo_consumer_v2',
                '--root', str(ROOT)], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True)
        return {'old_pids': ids, 'requested_pid': child.pid}

    if args.mode == 'install':
        staged = json.loads(args.proof.read_text())
        if (staged.get('passed') is not True or staged.get('tests') != deployment.EXPECTED_STAGE or staged.get('skips') != 0
                or set(staged.get('hashes', {})) != set(deployment.FILES)):
            raise ValueError('exact_actual_image_stage_required')
        boundary_test = subprocess.run(['python3', '-m', 'unittest', 'tools.test_successor_protected_refresh_boundary'],
            cwd=ROOT, capture_output=True, text=True, timeout=20)
        if boundary_test.returncode or 'Ran 8 tests' not in boundary_test.stderr or 'skipped=' in boundary_test.stderr:
            raise ValueError('protected_refresh_boundary_tests_required')
        if not 20 <= int(time.time()) % 300 <= 200:
            print(json.dumps({'status': 'WAITING_MAINTENANCE_WINDOW_NO_CHANGE'}), flush=True)
            deadline = time.monotonic()+130
            while not 20 <= int(time.time()) % 300 <= 200:
                if time.monotonic() >= deadline: raise TimeoutError('maintenance_window_no_change')
                time.sleep(1)
        with maintenance_lock():
            if not 20 <= int(time.time()) % 300 <= 200: raise ValueError('entry_corridor_no_install')
            # Fail BEFORE touching source/policy if no unique refresh target.
            # Recheck in refresh after tests; never relax the one-owner rule.
            preexisting_consumer_pids=consumer_pids()
            if len(preexisting_consumer_pids)!=1:
                raise ValueError('preinstall_single_consumer_required:'+str(len(preexisting_consumer_pids)))
            original = json.loads(POLICY.read_text())
            if original.get('orders_enabled') is not True: raise ValueError('original_active_policy_required')
            settings_hash = sha(ROOT/'execution_layer_v4/config/settings.json')
            rows = active()
            pending_before = pending_refresh_evidence(rows, allowed=ALLOW_EXISTING_PENDING)
            boundary = verified_boundary(rows, account_evidence(ROOT))
            for rel in deployment.FILES:
                if sha(deployment.STAGE/Path(rel).name) != staged['hashes'][rel]: raise ValueError('stage_drift')
                if rel in staged['baseline']:
                    if sha(ROOT/rel) != staged['baseline'][rel]: raise ValueError('preimage_drift')
                elif (ROOT/rel).exists(): raise ValueError('unexpected_new_file')
            backup = ROOT/'backups'/(deployment.LABEL+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir(); atomic(backup/'activation.json', original); atomic(backup/'staging-proof.json', staged)
            atomic(backup/'before-boundary.json', boundary)
            atomic(backup/'pending-before.json', pending_before)
            atomic(backup/'consumer-before.json',dict(pids=preexisting_consumer_pids))
            (backup/'boundary-tests.txt').write_text(boundary_test.stdout+boundary_test.stderr)
            for rel in staged['baseline']:
                saved = backup/rel; saved.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(ROOT/rel, saved)
            atomic(POLICY, dict(original, orders_enabled=False))
            refreshed = False
            try:
                for rel in deployment.FILES:
                    dest = ROOT/rel; pending = dest.with_suffix('.stop-move-pending')
                    shutil.copy2(deployment.STAGE/Path(rel).name, pending)
                    if dest.exists(): pending.chmod(dest.stat().st_mode & 0o777)
                    pending.replace(dest)
                # Fresh interpreter: boundary imports above must not conceal old
                # gateway/ledger code through Python's module cache.
                result = subprocess.run(['python3', '-m', 'unittest', *deployment.MODULES],
                    cwd=ROOT, capture_output=True, text=True, timeout=40)
                (backup/'installed-tests.txt').write_text(result.stdout+result.stderr)
                passed = result.returncode == 0 and f'Ran {deployment.EXPECTED_INSTALLED} tests' in result.stderr and 'skipped=' not in result.stderr
                if not passed: raise ValueError('installed_tests_failed_restore_code')
                if pending_refresh_evidence(active(), allowed=ALLOW_EXISTING_PENDING) != pending_before:
                    raise ValueError('pending_stop_changed_during_code_install')
                if sha(ROOT/'execution_layer_v4/config/settings.json') != settings_hash: raise ValueError('settings_drift')
                installed_ms = int(time.time()*1000)
                refreshed = True
                child = start_child()
                atomic(backup/'proof.json', dict(passed=True, tests=deployment.EXPECTED_INSTALLED, skips=0, staging_tests=deployment.EXPECTED_STAGE,
                    original_hashes=staged['baseline'], installed_hashes=staged['hashes'],
                    settings_hash=settings_hash, installed_at_ms=installed_ms, child=child,
                    protected_refresh=True, before_boundary=boundary, orders_enabled=False,
                    boundary_tests=8, stop_identity_committed_before_post=True,
                    unknown_stop_post_is_not_retried=True, pending_trigger_exit_ownership=True,
                    exchange_writes_by_tool=0, app_restarts=0, ledger_restored=False,
                    existing_pending_preserved_exact=True,
                    action_corridor_unchanged=True, write_budget_seconds=60, **deployment.EXTRA_EVIDENCE))
            except BaseException as exc:
                atomic(backup/'failure.json',dict(error_type=type(exc).__name__,
                    safe_reason=str(exc) if isinstance(exc,ValueError) and str(exc).startswith('exact_single_consumer_required:') else None,
                    refresh_started=refreshed,current_consumer_pids=consumer_pids(),
                    preexisting_consumer_pids=preexisting_consumer_pids))
                if not refreshed:
                    for rel in staged['baseline']: shutil.copy2(backup/rel, ROOT/rel)
                    atomic(POLICY, original)
                # Once refresh starts, preserve paused entries for exact operator
                # recovery; never re-enable an unknown child or restore a ledger.
                raise
        print(json.dumps({'backup': str(backup), 'passed': True, 'orders_enabled': False}), flush=True)
        return
    backup = args.backup
    if backup is None or backup.resolve().parent != ROOT/'backups': raise ValueError('exact_backup_required')
    proof = json.loads((backup/'proof.json').read_text()); original = json.loads((backup/'activation.json').read_text())
    with maintenance_lock():
        if args.mode == 'pause':
            if json.loads(POLICY.read_text()) != original: raise ValueError('original_policy_drift')
            atomic(POLICY, dict(original, orders_enabled=False))
            print('New entries paused; existing exchange protection and management unchanged.')
            return
        if json.loads(POLICY.read_text()) != dict(original, orders_enabled=False): raise ValueError('paused_policy_drift')
        expected_hashes = proof['installed_hashes']
        rollback = None
        if args.mode == 'enable-rollback':
            rollback = json.loads((backup/'rollback.json').read_text())
            expected_hashes = rollback['restored_hashes']
        if any(sha(ROOT/rel) != h for rel, h in expected_hashes.items()): raise ValueError('installed_code_drift')
        if sha(ROOT/'execution_layer_v4/config/settings.json') != proof['settings_hash']: raise ValueError('settings_drift')
        rows = active()
        pending_before = json.loads((backup/'pending-before.json').read_text()) if (backup/'pending-before.json').exists() else {}
        for candidate, pending in pending_refresh_evidence(rows, allowed=ALLOW_EXISTING_PENDING).items():
            if pending_before.get(candidate) != pending: raise ValueError('pending_stop_identity_changed_during_refresh')
        boundary = verified_boundary(rows, account_evidence(ROOT), {r['candidate_id'] for r in proof['before_boundary']})
        if args.mode == 'rollback':
            if any(r.get('pending_stop_move') for r in rows): raise ValueError('resolve_pending_move_before_rollback')
            for rel, h in proof['original_hashes'].items():
                if sha(backup/rel) != h: raise ValueError('rollback_backup_drift')
            for rel in proof['original_hashes']: shutil.copy2(backup/rel, ROOT/rel)
            rollback_ms = int(time.time()*1000)
            child = start_child()
            atomic(backup/'rollback.json', dict(restored_hashes=proof['original_hashes'],
                installed_at_ms=rollback_ms, child=child, orders_enabled=False))
            print('Original code restored; entries stay paused, no ledger/history restoration.')
            return
        state = json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        quotes = state.get('demo_quotes', {})
        if (proof.get('passed') is not True or int(time.time()*1000)-state['generated_at_ms'] > 5000
                or state.get('counters', {}).get('started_at_ms', 0) < (rollback or proof)['installed_at_ms']
                or quotes.get('connected_connection_count') != 16 or quotes.get('fresh_symbol_count', 0) <= 0
                or any(r.get('recovery_required') for r in state.get('active_reservations', []))):
            raise ValueError('fresh_reloaded_protected_consumer_required')
        atomic(POLICY, original)
        atomic(backup/('rollback-enabled.json' if rollback else 'enabled.json'), dict(original_policy_restored_exact=True, after_boundary=boundary,
            quotes=quotes, at_utc=datetime.now(timezone.utc).isoformat()))
    print('Original activation restored exactly; only protected consumer child refreshed.', flush=True)


if __name__ == '__main__': main()

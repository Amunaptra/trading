"""Manager-locked identity-only cutover; existing exchange protections stay live."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path('/srv/ai-server/trading')
STAGE = Path('/tmp/unicode_protection_identity')
STAGED = ROOT/'backups/unicode_protection_identity_stage_20261009T082026Z'
PARENT = ROOT/'backups/external_recovery_integration_install_20261008T230537Z'
POLICY = ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json'


def checked_stage(proof):
    if (proof.get('passed') is not True
            or proof.get('result') != dict(tests=161, skips=0, passed=True)
            or proof.get('network') != 'none'
            or proof.get('canonical_code_changed') is not False
            or any(proof.get(k) != 0 for k in ('exchange_calls','ledger_writes','service_restarts'))
            or len(proof.get('baseline', {})) != 3 or len(proof.get('hashes', {})) != 5):
        raise ValueError('exact_identity_stage_required')
    return proof['hashes'], proof['baseline']


def copy_atomic(source, target):
    pending = target.with_suffix('.identity-pending')
    shutil.copy2(source, pending)
    pending.chmod(target.stat().st_mode & 0o777 if target.exists() else 0o644)
    pending.replace(target)


def main():
    from tools.successor_writer_namespace import require_manager_namespace
    pid = require_manager_namespace()  # Must precede locks or mutations.
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.successor_protected_refresh_boundary import verified_boundary
    from tools.verify_successor_full_universe import account_evidence, verify
    from tools.test_successor_parallel_demo import validate_installed
    from tools.deploy_external_recovery_integration import refresh_child, sha
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    parser=argparse.ArgumentParser()
    parser.add_argument('mode', choices=('install','enable','rollback'))
    parser.add_argument('--backup',type=Path)
    args=parser.parse_args()
    stage=json.loads((STAGED/'proof.json').read_text())
    hashes, baseline=checked_stage(stage)
    parent=validate_installed(ROOT,PARENT)
    if set(hashes)&set(parent['hashes']):
        raise ValueError('identity_change_requires_ancestry_migration')
    with maintenance_lock():
        if not 20 <= int(time.time()) % 300 <= 200:
            raise ValueError('outside_maintenance_window_no_change')
        ledger=SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
        rows=ledger.active()
        boundary=verified_boundary(rows,account_evidence(ROOT))
        policy=json.loads(POLICY.read_text())
        if args.mode!='install':
            backup=args.backup
            if (backup is None or backup.resolve().parent != ROOT/'backups'
                    or not backup.name.startswith('unicode_protection_identity_install_')):
                raise ValueError('exact_identity_install_backup_required')
            proof=json.loads((backup/'proof.json').read_text())
            original=json.loads((backup/'activation.json').read_text())
            if (proof.get('passed') is not True or proof.get('installed_hashes')!=hashes
                    or any(sha(ROOT/n)!=h for n,h in hashes.items())):
                raise ValueError('installed_identity_drift')
            if args.mode=='rollback':
                if policy not in (original,dict(original,orders_enabled=False)):
                    raise ValueError('rollback_policy_drift')
                if any(sha(backup/n)!=h for n,h in baseline.items()):
                    raise ValueError('rollback_preimage_drift')
                atomic(POLICY,dict(original,orders_enabled=False))
                for name in baseline:copy_atomic(backup/name,ROOT/name)
                child=refresh_child(pid)
                atomic(backup/'rollback.json',dict(entries_stay_paused=True,
                    child_pid=child,ledger_restored=False,new_inert_files_retained=True))
                print(json.dumps(dict(rolled_back=True,orders_enabled=False,child_pid=child)))
                return
            if policy!=dict(original,orders_enabled=False):
                raise ValueError('exact_paused_identity_policy_required')
            verified_boundary(rows,account_evidence(ROOT),
                {r['candidate_id'] for r in proof['protected_boundary']})
            status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
            if (not 0 <= int(time.time()*1000)-status['generated_at_ms'] < 5000
                    or status.get('state')!='ENTRY_DISABLED_RECOVERY_ONLY'
                    or status.get('counters',{}).get('started_at_ms',0)<proof['refresh_started_at_ms']
                    or status.get('demo_quotes',{}).get('connected_connection_count')!=16):
                raise ValueError('fresh_paused_identity_consumer_required')
            if not verify(ROOT)['accepted']:raise ValueError('runtime_verification_failed')
            atomic(POLICY,original)
            atomic(backup/'enabled.json',dict(original_policy_restored_exact=True,
                protected_boundary=boundary,current_owner_pid=pid,exchange_writes_by_tool=0))
            print(json.dumps(dict(enabled=True,backup=str(backup),
                protected_symbols=[r['symbol'] for r in boundary])))
            return
        if policy.get('orders_enabled') is not True or policy.get('mode')!='ACTIVE_DEMO':
            raise ValueError('active_demo_identity_precondition')
        if any(sha(ROOT/n)!=h for n,h in baseline.items()):
            raise ValueError('identity_preimage_drift')
        for name,h in hashes.items():
            if sha(STAGE/Path(name).name)!=h:raise ValueError('identity_staged_source_drift')
            compile((STAGE/Path(name).name).read_bytes(),name,'exec')
            if name not in baseline and (ROOT/name).exists():
                raise ValueError('unexpected_identity_new_file')
        backup=ROOT/'backups'/('unicode_protection_identity_install_'+
            datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir()
        atomic(backup/'activation.json',policy)
        atomic(backup/'staging-proof.json',stage)
        shutil.copy2(__file__,backup/Path(__file__).name)
        for name in baseline:
            saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(ROOT/name,saved)
        atomic(POLICY,dict(policy,orders_enabled=False))
        refreshed=False
        try:
            for name in hashes:copy_atomic(STAGE/Path(name).name,ROOT/name)
            run=subprocess.run(['python3','-m','unittest',*stage['modules']],cwd=ROOT,
                capture_output=True,text=True,timeout=45)
            (backup/'installed-tests.txt').write_text(run.stdout+run.stderr)
            if run.returncode or 'Ran 161 tests' not in run.stderr or 'skipped=' in run.stderr:
                raise ValueError('installed_161_identity_tests_required')
            validate_installed(ROOT,PARENT)
            verified_boundary(ledger.active(),account_evidence(ROOT),
                {r['candidate_id'] for r in rows})
            at=int(time.time()*1000);refreshed=True
            child=refresh_child(pid)
            atomic(backup/'proof.json',dict(passed=True,tests=161,skips=0,
                original_hashes=baseline,installed_hashes=hashes,
                parent_hashes_unchanged=parent['hashes'],protected_boundary=boundary,
                old_pid=pid,child_pid=child,refresh_started_at_ms=at,
                exchange_writes_by_tool=0,ledger_restored=False,app_restarts=0,
                actual_unicode_protected_fill_proven=False))
        except BaseException:
            if not refreshed:
                for name in baseline:copy_atomic(backup/name,ROOT/name)
            atomic(backup/'failure.json',dict(entries_stay_paused=True,refresh_started=refreshed))
            raise
        print(json.dumps(dict(passed=True,backup=str(backup),child_pid=child,
            orders_enabled=False,protected_symbols=[r['symbol'] for r in boundary])))


if __name__=='__main__':main()

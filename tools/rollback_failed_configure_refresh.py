"""Recover terminal pre-signal configure install failure; no restart/history restore."""
import argparse
import json
from pathlib import Path
import os
import shutil
import time
from tools.deploy_closed_hot_first import ROOT,sha


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.verify_successor_full_universe import account_evidence
    from tools.successor_protected_refresh_boundary import verified_boundary
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    from inspect_successor_refresh_inventory import inventory
    parser=argparse.ArgumentParser();parser.add_argument('--backup',type=Path,required=True);args=parser.parse_args()
    b=args.backup
    if b.resolve().parent!=ROOT/'backups' or not b.name.startswith('successor_configure_exact_20'):
        raise ValueError('exact_failed_configure_backup_required')
    if (b/'proof.json').exists():raise ValueError('completed_install_requires_normal_rollback')
    staged=json.loads((b/'staging-proof.json').read_text())
    if staged.get('passed') is not True or staged.get('tests')!=291 or staged.get('skips')!=0:
        raise ValueError('exact_completed_staging_required')
    log=(b/'installed-tests.txt').read_text()
    if 'Ran 74 tests' not in log or not log.rstrip().endswith('OK') or 'skipped=' in log:
        raise ValueError('actual_installed_tests_required')
    gateway='execution_layer_v4/successor_demo_gateway_v2.py'
    added='execution_layer_v4/tests/test_successor_configure_exact_v2.py'
    if set(staged['baseline'])!={gateway} or set(staged['hashes'])!={gateway,added}:
        raise ValueError('exact_two_file_inventory_required')
    with maintenance_lock():
        original=json.loads((b/'activation.json').read_text())
        policy=ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json'
        if original.get('orders_enabled') is not True or json.loads(policy.read_text())!=dict(original,orders_enabled=False):
            raise ValueError('exact_paused_original_policy_required')
        processes=inventory()
        if processes['exact_count']!=1:raise ValueError('single_old_consumer_required')
        pid=next(r['pid'] for r in processes['matches'] if r['exact'])
        stat=Path('/proc',str(pid),'stat').read_text().rsplit(')',1)[1].split()
        age=float(Path('/proc/uptime').read_text().split()[0])-int(stat[19])/os.sysconf('SC_CLK_TCK')
        if time.time()-age >= (b/'activation.json').stat().st_mtime-1:
            raise ValueError('consumer_must_predate_failed_install')
        rows=SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active()
        verified_boundary(rows,account_evidence(ROOT),set())
        for rel,value in staged['hashes'].items():
            if sha(ROOT/rel)!=value:raise ValueError('installed_source_drift')
        if sha(b/gateway)!=staged['baseline'][gateway]:raise ValueError('backup_preimage_drift')
        saved=b/'failed-added-test.py';shutil.copy2(ROOT/added,saved)
        pending=(ROOT/gateway).with_suffix('.failed-refresh-rollback')
        shutil.copy2(b/gateway,pending);pending.replace(ROOT/gateway)
        # Only the exact newly-added test is removed; recoverable in this backup.
        (ROOT/added).unlink()
        atomic(policy,original)
        proof=dict(status='FAILED_REFRESH_PREIMAGE_AND_POLICY_RESTORED',old_consumer_pid=pid,
            process_inventory=processes,restored_gateway_sha=sha(ROOT/gateway),
            original_policy_restored_exact=True,exchange_writes=0,process_signals=0,history_restored=False,
            removed_own_new_test=str(ROOT/added),saved_new_test=str(saved))
        atomic(b/'failed-refresh-rollback.json',proof)
    print(json.dumps(dict(backup=str(b),**proof)))


if __name__=='__main__':main()

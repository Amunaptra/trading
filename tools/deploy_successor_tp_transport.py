"""Scoped generic TP transport support, not natural LIMIT-TP activation.

No config/risk/SL/TP strategy mutation. Flat Demo + shared V4 lock required.
Rollback restores only the existing protection builder, never a ledger.
"""
import argparse
from datetime import datetime,timezone
import json
import re
from pathlib import Path
import shutil
import subprocess

from tools.deploy_successor_quote_shards import ROOT, POLICY, sha, refresh


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.verify_successor_full_universe import account_evidence
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('install','enable','rollback'))
    parser.add_argument('--staging-proof',type=Path)
    parser.add_argument('--expected-protection-sha')
    parser.add_argument('--backup',type=Path)
    args=parser.parse_args()
    active=lambda:SuccessorReservations(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active()
    if args.mode=='install':
        staging=json.loads(args.staging_proof.read_text())
        if not staging.get('passed') or staging.get('skips')!=0:raise ValueError('staging_tests_required')
        previous=json.loads((ROOT/'backups/successor_tp_transport_20261006T113636Z/tests.json').read_text())
        for name,expected in previous['hashes'].items():
            if sha(ROOT/name)!=expected:raise ValueError('canonical_code_drift:'+name)
        baseline=staging.get('baseline_hashes',{})
        if not baseline or any(sha(ROOT/name)!=expected for name,expected in baseline.items()):
            raise ValueError('staging_baseline_drift')
        files=list(staging['hashes'])
        for name,expected in staging['hashes'].items():
            staged=Path('/tmp/successor_tp_stage')/Path(name).name
            if sha(staged)!=expected:raise ValueError('staged_code_drift:'+name)
            compile(staged.read_bytes(),name,'exec')
        with maintenance_lock():
            if active():raise ValueError('active_reservation_no_refresh')
            account=account_evidence(ROOT)
            if account['account_positions_count']:raise ValueError('account_not_flat_no_refresh')
            original=json.loads(POLICY.read_text())
            if original.get('orders_enabled') is not True:raise ValueError('original_active_policy_required')
            existing=ROOT/'execution_layer_v4/protect_position_once.py'
            if sha(existing)!=args.expected_protection_sha:raise ValueError('protection_preimage_drift')
            backup=ROOT/'backups'/('successor_tp_transport_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir();before={}
            for name in files:
                path=ROOT/name;before[name]=sha(path) if path.exists() else None
                if path.exists():
                    saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,saved)
            atomic(backup/'activation.json',original)
            atomic(backup/'before.json',dict(hashes=before,account=account,natural_tp_policy_changed=False))
            atomic(POLICY,dict(original,orders_enabled=False))
            for name in files:
                path=ROOT/name;path.parent.mkdir(parents=True,exist_ok=True)
                pending=path.with_suffix('.tp-pending');shutil.copy2(Path('/tmp/successor_tp_stage')/path.name,pending);pending.replace(path)
            refreshed=refresh()
        result=subprocess.run(['python','-m','unittest',*staging['modules']],cwd=ROOT,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        (backup/'linux-tests.txt').write_text(result.stdout)
        seal=dict(baseline);seal.update({name:sha(ROOT/name) for name in files})
        passed=result.returncode==0 and not re.search(r'skipped=\d+',result.stdout)
        atomic(backup/'tests.json',dict(passed=passed,hashes=seal,modules=staging['modules'],tests=staging['tests'],skips=0 if passed else None))
        print(json.dumps(dict(backup=str(backup),tests_passed=passed,refreshed_child=refreshed,
            natural_tp_policy_changed=False,orders_enabled=False)),flush=True)
        print(result.stdout,flush=True)
        if not passed:raise ValueError('actual_image_tests_failed_entries_stay_paused')
        return
    backup=args.backup
    if backup is None or backup.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
    with maintenance_lock():
        original=json.loads((backup/'activation.json').read_text())
        if json.loads(POLICY.read_text())!=dict(original,orders_enabled=False):raise ValueError('activation_drift')
        if active() or account_evidence(ROOT)['account_positions_count']:raise ValueError('not_flat_no_enable_or_rollback')
        seal=json.loads((backup/'tests.json').read_text())
        if any(sha(ROOT/name)!=expected for name,expected in seal['hashes'].items()):raise ValueError('tested_code_drift')
        if args.mode=='rollback':
            before=json.loads((backup/'before.json').read_text())
            restored=[]
            for relative,expected in before['hashes'].items():
                if expected is None:continue
                if sha(backup/relative)!=expected:raise ValueError('rollback_preimage_drift:'+relative)
            for relative,expected in before['hashes'].items():
                if expected is not None:
                    shutil.copy2(backup/relative,ROOT/relative);restored.append(relative)
            print(json.dumps(dict(restored=restored,refreshed_child=refresh(),orders_enabled=False,
                inactive_helper_files_retained=True,ledger_restored=False)))
            return
        if not seal['passed']:raise ValueError('actual_image_tests_required')
        import time
        status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
        quotes=status.get('demo_quotes',{})
        if (int(time.time()*1000)-status['generated_at_ms']>5000
                or quotes.get('connected_connection_count')!=16 or quotes.get('fresh_symbol_count',0)==0):
            raise ValueError('fresh_full_demo_quotes_required')
        atomic(POLICY,original)
        atomic(backup/'enabled.json',dict(policy_restored_exact=True,natural_tp_policy_changed=False,
            quotes=quotes,account_flat=True))
        print(json.dumps(dict(policy_restored_exact=True,orders_enabled=True,natural_tp_policy_changed=False)))


if __name__=='__main__':main()

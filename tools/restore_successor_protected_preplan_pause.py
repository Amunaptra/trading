"""Restore aborted pre-plan test pause without touching natural positions."""
import argparse
from datetime import datetime, timezone
import json
import time
from pathlib import Path


def validate(proof, original, current):
    single=(proof.get('symbols')==['ETHUSDT'] and proof.get('capacity_target')==1
        and sum(bool(proof.get(k)) for k in ('single_limit_probe','nonfill_probe','unicode_identity_probe'))==1
        and not proof.get('unicode_identity_probe') and not proof.get('protection_lot_probe'))
    pair=proof.get('symbols')==['ETHUSDT','SOLUSDT'] and proof.get('capacity_target')==2
    if (proof.get('test_kind') != 'SYNTHETIC_DEMO_ENGINEERING_ONLY'
            or proof.get('status') != 'BATCH_FAILED_ENTRIES_PAUSED'
            or proof.get('failure_phase') != 'PRE_BOUNDARY_FRESH_ACCOUNT'
            or proof.get('error_code') != 'authenticated_demo_account_unavailable'
            or not (single or pair)
            or not proof.get('before_boundary')
            or any(proof.get(k) for k in ('plans', 'attempts', 'cleanup'))):
        raise ValueError('exact_never_planned_protected_test_required')
    if (original.get('mode') != 'ACTIVE_DEMO' or original.get('orders_enabled') is not True
            or current != dict(original, orders_enabled=False)):
        raise ValueError('exact_original_paused_policy_required')


def main():
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.test_successor_parallel_demo import validate_installed
    from tools.successor_protected_refresh_boundary import verified_boundary
    from tools.verify_successor_full_universe import account_evidence
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    from execution_layer_v4.successor_demo_gateway_v2 import data
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    root = Path('/srv/ai-server/trading')
    parser = argparse.ArgumentParser()
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    if args.report.resolve().parent != (root / 'research_lab/reports').resolve():
        raise ValueError('exact_report_required')
    proof = json.loads(args.report.read_text())
    original = json.loads((root / 'backups' / args.report.stem / 'activation.json').read_text())
    policy = root / 'execution_layer_v4/config/successor_demo_activation_v2.json'
    with maintenance_lock():
        current = json.loads(policy.read_text())
        validate(proof, original, current)
        validate_installed(root, Path(proof['stage_backup']))
        from tools.test_successor_parallel_demo import sha
        if any(sha(root/name)!=value for name,value in proof.get('stage_hashes',{}).items()):
            raise ValueError('original_test_source_drift')
        ledger = SuccessorReservations(root / 'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
        allowed = {r['candidate_id'] for r in proof['before_boundary']}
        boundary = verified_boundary(ledger.active(), account_evidence(root), allowed)
        if {r['candidate_id'] for r in boundary} != allowed:
            raise ValueError('original_natural_inventory_changed')
        client = DemoTransport(json.loads((root / 'execution_layer_v4/config/settings.json').read_text()))
        for symbol in proof['symbols']:
            with client.read_deadline(int(time.time()*1000)+5000):
                orders = data(client.open_orders(symbol))
            with client.read_deadline(int(time.time()*1000)+5000):
                algos = data(client.open_algo_orders(symbol))
            if isinstance(algos, dict):
                algos = algos.get('orders')
            if orders != [] or algos != [] or any(r['symbol'] == symbol for r in boundary):
                raise ValueError('test_symbols_not_fresh_empty')
        if json.loads(policy.read_text()) != current:
            raise ValueError('concurrent_policy_change')
        backup = root / 'backups' / ('protected_preplan_pause_recovery_' +
                                    datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir()
        atomic(backup / 'paused_activation.json', current)
        atomic(backup / 'original_activation.json', original)
        atomic(backup / 'source-report.json', proof)
        atomic(policy, original)
        result = dict(original_policy_restored_exact=json.loads(policy.read_text()) == original,
            protected_boundary=boundary, test_symbols_empty=True, exchange_writes=0,
            process_restarts=0, ledger_restored=False, test_passed=False)
        atomic(backup / 'proof.json', result)
        print(json.dumps(dict(backup=str(backup), **result)), flush=True)


if __name__ == '__main__':
    main()

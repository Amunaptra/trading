"""Restore an exact aborted pre-plan Demo test policy after fresh empty proof.

No exchange writes, cancellations, process signals or ledger/history restore.
Unknown reads leave the existing pause unchanged.
"""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path


def validate_preplan(proof, original, current):
    if (proof.get('test_kind') != 'SYNTHETIC_DEMO_ENGINEERING_ONLY'
            or proof.get('status') != 'BATCH_FAILED_ENTRIES_PAUSED'
            or proof.get('before_boundary') != []
            or any(proof.get(k) for k in ('plans', 'attempts', 'cleanup'))
            or proof.get('capacity_target') != 10
            or len(set(proof.get('symbols', []))) != 10):
        raise ValueError('exact_aborted_preplan_test_required')
    if (original.get('mode') != 'ACTIVE_DEMO' or original.get('orders_enabled') is not True
            or current != dict(original, orders_enabled=False)):
        raise ValueError('exact_original_and_paused_policy_required')


def validate_empty(account, orders, algos, active):
    if not isinstance(account, dict) or not isinstance(account.get('positions'), list):
        raise ValueError('authenticated_account_schema_required')
    if any(Decimal(str(row['positionAmt'])) != 0 for row in account['positions']):
        raise ValueError('account_not_flat')
    if not isinstance(orders, list) or not isinstance(algos, list) or orders or algos or active:
        raise ValueError('empty_exchange_orders_and_durable_owners_required')


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.test_successor_parallel_demo import validate_installed
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway, data, milliseconds
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations

    root = Path('/srv/ai-server/trading')
    parser = argparse.ArgumentParser()
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    if args.report.resolve().parent != (root/'research_lab/reports').resolve():
        raise ValueError('exact_report_path_required')
    proof = json.loads(args.report.read_text())
    test_backup = root/'backups'/args.report.stem
    original = json.loads((test_backup/'activation.json').read_text())
    policy_path = root/'execution_layer_v4/config/successor_demo_activation_v2.json'
    gateway = DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    ledger = SuccessorReservations(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    evidence = dict(source_report=str(args.report), exchange_writes=0, status='READING_EMPTY_BOUNDARY')
    output = root/'research_lab/reports'/('successor_preplan_pause_recovery_'+stamp+'.json')
    with maintenance_lock():
        current = json.loads(policy_path.read_text())
        validate_preplan(proof, original, current)
        validate_installed(root, Path(proof['stage_backup']))
        try:
            # Existing transport permits bounded GET-only retry; no write retry.
            def read(call):
                with gateway.client.read_deadline(milliseconds()+7400):
                    return data(call())
            account = read(gateway.client.account)
            orders = read(gateway.client.open_orders)
            algos = read(gateway.client.open_algo_orders)
            if isinstance(algos, dict):
                if 'orders' not in algos: raise ValueError('algo_order_schema_required')
                algos = algos['orders']
            validate_empty(account, orders, algos, ledger.active())
            if json.loads(policy_path.read_text()) != current:
                raise ValueError('concurrent_policy_change_no_restore')
            backup = root/'backups'/('successor_preplan_pause_recovery_'+stamp)
            backup.mkdir()
            atomic(backup/'paused_activation.json', current)
            atomic(backup/'original_activation.json', original)
            atomic(policy_path, original)
            evidence.update(status='ORIGINAL_POLICY_RESTORED_FRESH_EMPTY_BOUNDARY',
                backup=str(backup), account_flat=True, global_orders_empty=True,
                global_algos_empty=True, durable_active_empty=True,
                original_policy_restored_exact=json.loads(policy_path.read_text()) == original)
        except Exception as exc:
            evidence.update(status='RECOVERY_FAILED_PAUSE_RETAINED', error_type=type(exc).__name__,
                # Our own validation codes only; no raw HTTP payload or credentials.
                reason=str(exc)[:160] if isinstance(exc, ValueError) else 'UNEXPECTED_ERROR')
            atomic(output, evidence)
            raise
        atomic(output, evidence)
    print(json.dumps(dict(report=str(output), **evidence)))


if __name__ == '__main__':
    main()

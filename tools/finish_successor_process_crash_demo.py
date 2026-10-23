"""Exact terminal test cleanup, run INSIDE manager's current lock namespace."""
import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace


def main():
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.test_successor_parallel_demo import flat_capacity_boundary, validate_installed
    from tools.test_successor_full_universe_demo import cleanup_owned_test
    root = Path('/srv/ai-server/trading')
    parser = argparse.ArgumentParser()
    parser.add_argument('--control', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if args.control.resolve().parent != root / 'research_lab/reports':
        raise ValueError('exact_report_required')
    proof = json.loads(args.control.read_text())
    plan = proof['plan']
    if (proof.get('test_kind') != 'ACTUAL_DEMO_ABRUPT_ENTRY_PROCESS_ENGINEERING_ONLY'
            or proof.get('status') != 'TEST_FAILED_ENTRIES_PAUSED'
            or proof.get('economic_validation') is not False
            or type(proof.get('finished_at_ms')) is not int
            or plan.get('synthetic_test') is not True or plan.get('symbol') != 'ETHUSDT'):
        raise ValueError('exact_terminal_engineering_test_required')
    validate_installed(root, Path(proof['source_backup']))
    # The original test ran in sync container: inspect that namespace from host
    # BEFORE this manager-local repair; no attempt to stop a possibly live job.
    policy = root / 'execution_layer_v4/config/successor_demo_activation_v2.json'
    ledger = SuccessorReservations(root / 'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
    gateway = DemoGateway(json.loads((root / 'execution_layer_v4/config/settings.json').read_text()))
    with maintenance_lock():
        if json.loads(policy.read_text()) != proof['paused_policy']:
            raise ValueError('exact_test_pause_required')
        rows = [r for r in ledger.active() if r['candidate_id'] == plan['candidate_id']]
        if (len(rows) != 1 or rows[0]['signal_plan'] != plan or rows[0]['state'] != 'FILLED'
                or not rows[0].get('verified_protection')):
            raise ValueError('exact_protected_test_row_required')
        if not args.apply:
            print(json.dumps(dict(ready=True, candidate_id=plan['candidate_id'], exchange_writes=0)))
            return
        instance = SimpleNamespace(full_test_plan=plan, ledger=ledger, gateway=gateway,
                                   full_test_cancel_attempts=set())
        cleanup = cleanup_owned_test(instance)
        proof['post_failure_cleanup'] = cleanup
        atomic(args.control, proof)
        if cleanup.get('status') != 'OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED':
            raise ValueError('cleanup_not_verified_no_restore')
        flat_capacity_boundary(gateway, ledger.active())
        if json.loads(policy.read_text()) != proof['paused_policy']:
            raise ValueError('policy_drift_no_restore')
        atomic(policy, proof['original_policy'])
        proof['post_failure_policy_restored_exact'] = True
        proof['repair_pid'] = os.getpid()
        atomic(args.control, proof)
        print(json.dumps(dict(cleanup=cleanup['status'], policy_restored=True,
                              test_passed=False, candidate_id=plan['candidate_id'])))
    gateway.pool.shutdown(wait=True)


if __name__ == '__main__':
    main()

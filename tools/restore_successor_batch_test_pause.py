"""Recover exact terminal engineering batch pause; no exchange writes."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path


def validate(proof,original,current,rows,now):
    plans=proof.get('plans',[])
    ids={p['candidate_id']:p for p in plans}
    if (proof.get('test_kind')!='SYNTHETIC_DEMO_ENGINEERING_ONLY'
            or proof.get('status')!='BATCH_FAILED_ENTRIES_PAUSED'
            or proof.get('before_boundary')!=[] or len(ids)!=10 or len(plans)!=10
            or len({p['symbol'] for p in plans})!=10 or proof.get('capacity_target')!=10
            or original.get('mode')!='ACTIVE_DEMO' or original.get('orders_enabled') is not True
            or current!=dict(original,orders_enabled=False)):
        raise ValueError('exact_failed_ten_batch_and_paused_policy_required')
    allowed={'OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED','NO_ACTIVE_OWNED_TEST_RESERVATION',
             'UNKNOWN_OR_UNPROTECTED_REQUIRES_DURABLE_RECOVERY'}
    cleanup=proof.get('cleanup',[])
    if (len(cleanup)!=10 or {c['candidate_id'] for c in cleanup}!=set(ids)
            or any(c['result'].get('status') not in allowed for c in cleanup)):
        raise ValueError('exact_terminal_cleanup_evidence_required')
    for row in rows:
        plan=ids.get(row.get('candidate_id'))
        if (not plan or row.get('state')!='RESERVED' or row.get('submitted_at_ms') is not None
                or row.get('intent') or row.get('expires_at_ms',now+1)>now
                or row.get('signal_plan')!=plan):
            raise ValueError('only_exact_expired_never_claimed_test_reservations_may_release')


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.test_successor_parallel_demo import validate_installed,flat_capacity_boundary
    from tools.restore_successor_preplan_test_pause import validate_empty
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,data,milliseconds
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    root=Path('/srv/ai-server/trading')
    parser=argparse.ArgumentParser();parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    if args.report.resolve().parent!=(root/'research_lab/reports').resolve():raise ValueError('exact_report_required')
    proof=json.loads(args.report.read_text())
    original=json.loads((root/'backups'/args.report.stem/'activation.json').read_text())
    policy=root/'execution_layer_v4/config/successor_demo_activation_v2.json'
    ledger=SuccessorReservations(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')
    gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    with maintenance_lock():
        current=json.loads(policy.read_text());rows=ledger.active();now=milliseconds()
        validate(proof,original,current,rows,now)
        validate_installed(root,Path(proof['stage_backup']))
        def read(call):
            with gateway.client.read_deadline(milliseconds()+7400):return data(call())
        account=read(gateway.client.account);orders=read(gateway.client.open_orders);algos=read(gateway.client.open_algo_orders)
        if isinstance(algos,dict):algos=algos.get('orders')
        validate_empty(account,orders,algos,[])
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        backup=root/'backups'/('successor_batch_pause_recovery_'+stamp);backup.mkdir()
        atomic(backup/'paused_activation.json',current);atomic(backup/'original_activation.json',original)
        atomic(backup/'expired-reservations.json',rows)
        for row in rows:
            result=ledger.claim_submit(candidate_id=row['candidate_id'],
                signal_plan_hash=row['signal_plan']['plan_hash'],now_ms=milliseconds())
            if result.get('status')!='EXPIRED_UNSENT' or result.get('first_attempt') is not False:
                raise ValueError('expired_claim_must_never_authorize_submit')
        flat_capacity_boundary(gateway,ledger.active())
        if json.loads(policy.read_text())!=current:raise ValueError('policy_drift_no_restore')
        atomic(policy,original)
        receipt=dict(status='ORIGINAL_POLICY_RESTORED_FRESH_EMPTY_BOUNDARY',source_report=str(args.report),
            exchange_writes=0,original_policy_restored_exact=True,expired_unsent_count=len(rows),
            backup=str(backup),financial_history_restored=False)
        output=root/'research_lab/reports'/('successor_batch_pause_recovery_'+stamp+'.json')
        atomic(output,receipt);print(json.dumps(dict(report=str(output),**receipt)))


if __name__=='__main__':main()

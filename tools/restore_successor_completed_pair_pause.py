"""Restore only a terminal two-entry test after a failed final GET.

No exchange writes or ledger restoration. Retain the failed original receipt.
"""
import argparse
from contextlib import closing
from datetime import datetime,timezone
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import time


def validate(proof, original, current):
    plans=proof.get('plans',[]); attempts=proof.get('attempts',[]); cleanup=proof.get('cleanup',[])
    ids={p['candidate_id'] for p in plans}
    if (proof.get('test_kind')!='SYNTHETIC_DEMO_ENGINEERING_ONLY'
            or proof.get('status')!='BATCH_DRAINED' or proof.get('phase')!='FINAL_FRESH_EMPTY_BOUNDARY'
            or proof.get('capacity_target')!=2 or proof.get('symbols')!=['ETHUSDT','SOLUSDT']
            or len(plans)!=2 or len(ids)!=2 or len(attempts)!=2 or len(cleanup)!=2
            or {a.get('candidate_id') for a in attempts}!=ids
            or {c.get('candidate_id') for c in cleanup}!=ids
            or any(a.get('status')!='PROTECTED_OPEN' for a in attempts)
            or any(c['result'].get('status')!='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED' for c in cleanup)
            or original.get('mode')!='ACTIVE_DEMO' or original.get('orders_enabled') is not True
            or current!=dict(original,orders_enabled=False)):
        raise ValueError('exact_completed_pair_final_read_failure_required')


def main():
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.test_successor_parallel_demo import validate_installed,sha
    from tools.successor_protected_refresh_boundary import verified_boundary
    from tools.verify_successor_full_universe import account_evidence
    from execution_layer_v4.src.successor_reservations_v2 import ACTIVE
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_gateway_v2 import data
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    root=Path('/srv/ai-server/trading'); parser=argparse.ArgumentParser()
    parser.add_argument('--report',type=Path,required=True); args=parser.parse_args()
    if args.report.resolve().parent!=(root/'research_lab/reports').resolve():raise ValueError('exact_report_required')
    proof=json.loads(args.report.read_text())
    original=json.loads((root/'backups'/args.report.stem/'activation.json').read_text())
    policy=root/'execution_layer_v4/config/successor_demo_activation_v2.json'
    with maintenance_lock():
        current=json.loads(policy.read_text()); validate(proof,original,current)
        validate_installed(root,Path(proof['stage_backup']))
        if any(sha(root/n)!=h for n,h in proof['stage_hashes'].items()):raise ValueError('financial_source_drift')
        with closing(sqlite3.connect('file:'+str(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')+'?mode=ro',uri=True)) as db:
            db.execute('PRAGMA query_only=ON')
            rows=[dict(json.loads(p),state=s) for s,p in db.execute('SELECT state,payload FROM reservations WHERE state IN (?,?,?,?)',ACTIVE)]
            owners=[]
            for plan in proof['plans']:
                records=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(plan['candidate_id'],)).fetchall()
                if len(records)!=1 or records[0][0]!='CLOSED':raise ValueError('exact_test_owner_not_closed')
                owner=json.loads(records[0][1])
                attempt=next(a for a in proof['attempts'] if a['candidate_id']==plan['candidate_id'])
                if owner.get('signal_plan')!=plan or not plan.get('synthetic_test') or owner['entry_order']['orderId']!=attempt['entry_order_id']:
                    raise ValueError('exact_closed_engineering_owner_required')
                owners.append(owner)
        client=DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
        def get(path,params):
            with client.read_deadline(int(time.time()*1000)+5000):return data(client.demo_get(path,params))
        exits=[]
        for owner in owners:
            expected=next(c['result']['exit_order'] for c in proof['cleanup'] if c['candidate_id']==owner['candidate_id'])
            actual=get('/fapi/v1/order',dict(symbol=owner['symbol'],orderId=expected['orderId']))
            if (actual.get('orderId')!=expected['orderId'] or actual.get('clientOrderId')!=expected['clientOrderId']
                    or actual.get('symbol')!=owner['symbol'] or actual.get('positionSide')!='BOTH'
                    or actual.get('side')!=('SELL' if owner['entry_order']['side']=='BUY' else 'BUY')
                    or actual.get('status')!='FILLED' or actual.get('reduceOnly') not in (True,'true')
                    or Decimal(actual['executedQty'])!=Decimal(owner['entry_order']['executedQty'])):
                raise ValueError('fresh_exact_owned_full_exit_required')
            exits.append(actual)
            if get('/fapi/v1/openOrders',dict(symbol=owner['symbol']))!=[]:raise ValueError('test_orders_not_empty')
            algos=get('/fapi/v1/openAlgoOrders',dict(symbol=owner['symbol']))
            if isinstance(algos,dict):algos=algos.get('orders')
            if algos!=[]:raise ValueError('test_algos_not_empty')
        allowed={p['candidate_id'] for p in proof['before_boundary']}
        boundary=verified_boundary(rows,account_evidence(root),allowed)
        if any(p['symbol'] in proof['symbols'] for p in boundary):raise ValueError('test_positions_not_empty')
        if json.loads(policy.read_text())!=current:raise ValueError('concurrent_policy_change')
        backup=root/'backups'/('completed_pair_pause_recovery_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(); atomic(backup/'paused_activation.json',current); atomic(backup/'original_activation.json',original)
        atomic(backup/'source-report.json',proof); atomic(policy,original)
        result=dict(original_policy_restored_exact=json.loads(policy.read_text())==original,
            protected_boundary=boundary, verified_exits=exits, test_symbols_empty=True,
            exchange_writes=0, ledger_restored=False, process_restarts=0, original_test_passed=False)
        atomic(backup/'proof.json',result)
        print(json.dumps(dict(backup=str(backup),restored=result['original_policy_restored_exact'],
            natural_protected=len(boundary),exchange_writes=0,original_test_passed=False)),flush=True)


if __name__=='__main__':main()

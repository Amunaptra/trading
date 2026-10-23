"""Restore a failed nonfill test's pause only after exact terminal/empty proof.

Never sends/cancels/closes an exchange order. Preserve the failed test report.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
import time


def validate(proof,original,current):
    if (proof.get('test_kind')!='SYNTHETIC_DEMO_ENGINEERING_ONLY'
        or proof.get('status')!='BATCH_DRAINED' or proof.get('phase') not in ('SUPPLEMENTAL_LIMIT_NONFILL','FINAL_FRESH_EMPTY_BOUNDARY')
        or proof.get('symbols')!=['ETHUSDT'] or proof.get('capacity_target')!=1
        or proof.get('nonfill_probe') is not True
        or any(proof.get(k) for k in ('capacity10','unicode_identity_probe','single_limit_probe','protection_lot_probe'))
        or len(proof.get('plans',[]))!=1 or len(proof.get('attempts',[]))!=1
        or len(proof.get('cleanup',[]))!=1
        or proof['attempts'][0].get('status')!='PROTECTED_OPEN'
        or proof['cleanup'][0]['candidate_id']!=proof['attempts'][0]['candidate_id']
        or proof['cleanup'][0]['result'].get('status')!='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED'
        or proof['supplemental'].get('response',{}).get('ok') is not True):
        raise ValueError('exact_owned_nonfill_cleanup_failure_required')
    supplemental=proof['supplemental']
    if proof['phase']=='SUPPLEMENTAL_LIMIT_NONFILL':
        if supplemental.get('nonfill_verified') is not False:
            raise ValueError('unverified_supplemental_branch_required')
    elif (supplemental.get('nonfill_verified') is not True
            or supplemental.get('cleanup_verified') is not True
            or supplemental.get('child_cancel',{}).get('verified') is not True
            or supplemental.get('production_child_verification',{}).get('successor_child_verified') is not True):
        raise ValueError('exact_verified_triggered_cleanup_required')
    if original.get('mode')!='ACTIVE_DEMO' or original.get('orders_enabled') is not True or current!=dict(original,orders_enabled=False):
        raise ValueError('exact_original_paused_policy_required')


def terminal(parent):
    if (parent.get('algoStatus') not in ('CANCELED','EXPIRED')
            or parent.get('actualOrderId') not in ('',None,0,'0')
            or parent.get('triggerTime')!=0):
        raise ValueError('untriggered_terminal_supplemental_required')


def triggered_terminal(request,parent,child,expected_child_id):
    from decimal import Decimal
    from tools.successor_limit_nonfill_probe import validate_child
    validate_child(request,parent,child)
    if (parent.get('algoStatus') not in ('TRIGGERED','FINISHED')
            or str(parent.get('actualOrderId'))!=str(expected_child_id)
            or child.get('status')!='CANCELED'
            or Decimal(str(child.get('executedQty',-1)))!=0
            or not parent.get('triggerTime')):
        raise ValueError('exact_triggered_zero_fill_canceled_child_required')


def main():
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.test_successor_parallel_demo import validate_installed,sha
    from tools.successor_limit_nonfill_probe import validate_conditional
    from tools.successor_protected_refresh_boundary import verified_boundary
    from tools.verify_successor_full_universe import account_evidence
    from execution_layer_v4.src.successor_reservations_v2 import ACTIVE
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_gateway_v2 import data
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    root=Path('/srv/ai-server/trading');parser=argparse.ArgumentParser()
    parser.add_argument('--report',type=Path,required=True);args=parser.parse_args()
    if args.report.resolve().parent!=(root/'research_lab/reports').resolve():raise ValueError('exact_report_required')
    proof=json.loads(args.report.read_text());original=json.loads((root/'backups'/args.report.stem/'activation.json').read_text())
    policy=root/'execution_layer_v4/config/successor_demo_activation_v2.json'
    with maintenance_lock():
        current=json.loads(policy.read_text());validate(proof,original,current)
        validate_installed(root,Path(proof['stage_backup']))
        if any(sha(root/n)!=h for n,h in proof['stage_hashes'].items()):raise ValueError('financial_source_drift')
        request=proof['supplemental']['request'];ack=proof['supplemental']['response']['data']
        validate_conditional(request,ack)
        client=DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
        def get(path,params):
            with client.read_deadline(int(time.time()*1000)+5000):return data(client.demo_get(path,params))
        parent=get('/fapi/v1/algoOrder',{'algoId':ack['algoId']})
        validate_conditional(request,parent)
        if str(parent['algoId'])!=str(ack['algoId']):raise ValueError('exact_ack_order_required')
        child=None
        if proof['phase']=='FINAL_FRESH_EMPTY_BOUNDARY':
            expected_child=proof['supplemental']['production_child_verification']['actualOrderId']
            child=get('/fapi/v1/order',{'symbol':'ETHUSDT','orderId':expected_child})
            triggered_terminal(request,parent,child,expected_child)
        else:
            terminal(parent)
        cid=proof['attempts'][0]['candidate_id']
        with sqlite3.connect('file:'+str(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')+'?mode=ro',uri=True) as db:
            saved=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(cid,)).fetchone()
            rows=[dict(json.loads(p),state=s) for s,p in db.execute('SELECT state,payload FROM reservations WHERE state IN (?,?,?,?)',ACTIVE)]
        if not saved or saved[0]!='CLOSED':raise ValueError('test_owner_not_durably_closed')
        row=json.loads(saved[1]);entry=row['entry_order']
        if (row['symbol']!='ETHUSDT' or row['signal_plan'].get('synthetic_test') is not True
                or entry['orderId']!=proof['attempts'][0]['entry_order_id']):raise ValueError('exact_closed_engineering_owner_required')
        expected=proof['cleanup'][0]['result']['exit_order']
        exit_order=get('/fapi/v1/order',{'symbol':'ETHUSDT','orderId':expected['orderId']})
        from decimal import Decimal
        if (exit_order.get('orderId')!=expected['orderId'] or exit_order.get('status')!='FILLED'
                or exit_order.get('symbol')!='ETHUSDT' or exit_order.get('side')!='BUY'
                or exit_order.get('positionSide')!='BOTH' or exit_order.get('reduceOnly') not in (True,'true')
                or Decimal(exit_order['executedQty'])!=Decimal(entry['executedQty'])):
            raise ValueError('exact_full_owned_exit_required')
        allowed={x['candidate_id'] for x in proof['before_boundary']}
        boundary=verified_boundary(rows,account_evidence(root),allowed)
        if any(x['symbol']=='ETHUSDT' for x in boundary):raise ValueError('test_position_not_empty')
        if get('/fapi/v1/openOrders',{'symbol':'ETHUSDT'})!=[]:raise ValueError('test_orders_not_empty')
        algos=get('/fapi/v1/openAlgoOrders',{'symbol':'ETHUSDT'})
        if isinstance(algos,dict):algos=algos.get('orders')
        if algos!=[]:raise ValueError('test_algos_not_empty')
        if json.loads(policy.read_text())!=current:raise ValueError('concurrent_activation_change')
        backup=root/'backups'/('nonfill_cleanup_pause_recovery_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir();atomic(backup/'paused_activation.json',current);atomic(backup/'original_activation.json',original)
        atomic(backup/'source-report.json',proof)
        atomic(policy,original)
        result=dict(original_policy_restored_exact=json.loads(policy.read_text())==original,
            terminal_supplemental=parent,verified_exit=exit_order,protected_boundary=boundary,
            verified_canceled_child=child,triggered_nonfill_component_proven=child is not None,
            test_passed=False,exchange_writes=0,ledger_restored=False,process_restarts=0)
        atomic(backup/'proof.json',result)
        print(json.dumps(dict(backup=str(backup),restored=result['original_policy_restored_exact'],
                             natural_protected=len(boundary),exchange_writes=0,test_passed=False)))


if __name__=='__main__':main()

"""Exact operator-confirmed ENA manual close; no exchange writes or new entries.

Only this candidate/order pair is authorized by the incident evidence. Preserve
execution_incident and all historical ownership. Never restore the backup DB.
"""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import shutil

ROOT=Path('/srv/ai-server/trading')
CANDIDATE='2ed943fd29a4d38851ff0721f99bf95571c23a4e68d56380df4ed3839d857e7c'
PLAN='073f8f111195'  # exact stored prefix plus full plan identity retained below
ENTRY=520212383
EXIT=520256654
CLIENT='10hY39EQ6no9hhLeUu0tC5'


def validate(owner,entry,exit_order,position,trades,normal,algos):
    if (owner['candidate_id']!=CANDIDATE or owner['symbol']!='ENAUSDT'
            or owner['entry_order']['orderId']!=ENTRY
            or owner['intent']['entry_order_id']!=ENTRY
            or not owner['intent']['plan_hash'].startswith(PLAN)
            or not owner.get('execution_incident')):
        raise ValueError('exact_incident_owner_required')
    if (entry.get('orderId')!=ENTRY or entry.get('clientOrderId')!=owner['entry_order']['clientOrderId']
            or entry.get('symbol')!='ENAUSDT' or entry.get('status')!='FILLED'
            or entry.get('side')!='BUY' or Decimal(entry['executedQty'])!=Decimal('484')
            or Decimal(entry['avgPrice'])!=Decimal(owner['entry_order']['avgPrice'])):
        raise ValueError('exact_exchange_entry_required')
    if (exit_order.get('orderId')!=EXIT or exit_order.get('clientOrderId')!=CLIENT
            or exit_order.get('symbol')!='ENAUSDT' or exit_order.get('positionSide')!='BOTH'
            or exit_order.get('status')!='FILLED' or exit_order.get('side')!='SELL'
            or exit_order.get('reduceOnly') is not True
            or Decimal(exit_order['executedQty'])!=Decimal('484')
            or int(exit_order['updateTime'])<=int(entry['updateTime'])):
        raise ValueError('exact_confirmed_manual_exit_required')
    if (position.get('symbol')!='ENAUSDT' or position.get('positionSide')!='BOTH'
            or Decimal(position['positionAmt'])!=0 or normal or algos):
        raise ValueError('fresh_flat_empty_test_symbol_required')
    relevant=[t for t in trades if int(t['time'])>=int(entry['time'])]
    if {t['orderId'] for t in relevant}!={ENTRY,EXIT} or len({t['id'] for t in relevant})!=len(relevant):
        raise ValueError('exclusive_entry_exit_trade_sequence_required')
    for oid,side in ((ENTRY,'BUY'),(EXIT,'SELL')):
        fills=[t for t in relevant if t['orderId']==oid]
        if (sum((Decimal(t['qty']) for t in fills),Decimal(0))!=Decimal('484')
                or any(t['symbol']!='ENAUSDT' or t['side']!=side or t['positionSide']!='BOTH' for t in fills)):
            raise ValueError('complete_exact_fills_required')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    from tools.successor_writer_namespace import require_manager_namespace
    writer=require_manager_namespace()
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport,DEMO
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    path=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    client=DemoTransport(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    original=client._request
    def get_only(method,base,endpoint,*a,**kw):
        if method!='GET' or base!=DEMO:raise ValueError('manual_reconcile_get_only')
        return original(method,base,endpoint,*a,**kw)
    client._request=get_only
    def get(endpoint,params):
        answer=client.demo_get(endpoint,params)
        if answer.get('ok') is not True:raise ValueError('manual_reconcile_exchange_read_unavailable')
        return answer['data']
    with maintenance_lock():
        with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
            state,stored_hash,raw=db.execute('SELECT state,plan_hash,payload FROM reservations WHERE candidate=?',(CANDIDATE,)).fetchone()
            owner=json.loads(raw)
            if state=='CLOSED':
                if owner.get('exit_order',{}).get('orderId')!=EXIT:raise ValueError('different_closure_no_change')
                print(json.dumps(dict(status='ALREADY_RECONCILED',ledger_writes=0,exchange_writes=0)))
                return
            if state!='FILLED' or stored_hash!=owner['intent']['plan_hash']:
                raise ValueError('same_durable_filled_owner_required')
            entry=get('/fapi/v1/order',dict(symbol='ENAUSDT',orderId=ENTRY))
            exit_order=get('/fapi/v1/order',dict(symbol='ENAUSDT',orderId=EXIT))
            positions=get('/fapi/v3/positionRisk',dict(symbol='ENAUSDT'))
            matches=[p for p in positions if p['symbol']=='ENAUSDT' and p['positionSide']=='BOTH']
            if not matches:
                positions=get('/fapi/v2/positionRisk',dict(symbol='ENAUSDT'))
                matches=[p for p in positions if p['symbol']=='ENAUSDT' and p['positionSide']=='BOTH']
            if len(matches)!=1:raise ValueError('exact_authenticated_position_required')
            position=matches[0]
            trades=get('/fapi/v1/userTrades',dict(symbol='ENAUSDT',limit=1000))
            if len(trades)>=1000:raise ValueError('trade_window_bound_no_change')
            normal=get('/fapi/v1/openOrders',dict(symbol='ENAUSDT'))
            algos=get('/fapi/v1/openAlgoOrders',dict(symbol='ENAUSDT'))
            if isinstance(algos,dict):algos=algos['orders']
            validate(owner,entry,exit_order,position,trades,normal,algos)
            if not args.apply:
                print(json.dumps(dict(status='EXACT_MANUAL_CLOSURE_READY',candidate=CANDIDATE,
                    exit_order_id=EXIT,exchange_writes=0,ledger_writes=0,writer_pid=writer)))
                return
            backup=ROOT/'backups'/('successor_ena_manual_close_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir()
            shutil.copy2(__file__,backup/'reconcile_successor_ena_manual_close.py')
            with sqlite3.connect(backup/'reservations_evidence.sqlite3') as target:db.backup(target)
            atomic(backup/'before.json',dict(state=state,plan_hash=stored_hash,owner=owner))
        proof=dict(operator_confirmed_manual_intervention=True,candidate_id=CANDIDATE,
            plan_hash=stored_hash,entry_order=entry,manual_exit_order=exit_order,position=position,
            execution_incident_preserved=owner['execution_incident'],exchange_writes=0,
            strategy_evaluation_eligible=False,spx_orders_untouched=True,backup=str(backup),writer_pid=writer)
        # Existing exact full-fill closure method; no ownership-rule relaxation.
        proof['closure']=SuccessorReservations(path).save_closure(candidate_id=CANDIDATE,
            position=position,exit_order=exit_order)
        atomic(backup/'proof.json',proof)
        atomic(ROOT/'research_lab/reports'/('successor_ena_manual_close_'+backup.name.rsplit('_',1)[-1]+'.json'),proof)
        print(json.dumps(proof),flush=True)


if __name__=='__main__':main()

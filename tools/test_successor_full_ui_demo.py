"""Actual protected Demo entry observed in V4 UI, with lock-free lifecycle wait."""
from decimal import Decimal,ROUND_DOWN,ROUND_UP
import json
from pathlib import Path
import time
from urllib.request import urlopen
import argparse
from execution_layer_v4.successor_demo_consumer_v2 import Consumer,write_lock,atomic
from execution_layer_v4.successor_demo_gateway_v2 import milliseconds
from research_lab.cpc_successor_v1.signal_plan_v2 import candidate_identity,digest,ENGINE
try:from test_successor_full_universe_demo import cleanup_owned_test
except ModuleNotFoundError:from tools.test_successor_full_universe_demo import cleanup_owned_test
from tools.repair_successor_velvet_incident import maintenance_lock

def matched_ui_position(snapshot,row,plan):
    """Bind normalized UI position geometry to exact verified Algo identities.

    Position rows do not expose entry IDs; order rows do. Never accept a
    merely positive ETH position/count pair as proof of this controlled entry.
    """
    try:
        orders=snapshot.get('open_orders',[])
        if not isinstance(orders,list):return None
        legs=row['verified_protection']
        if ({leg.get('orderType',leg.get('type')) for leg in legs}
                != {'STOP_MARKET','TAKE_PROFIT_MARKET'}):return None
        for leg in legs:
            actual=next((order for order in orders if isinstance(order,dict)
                and str(order.get('order_id'))==str(leg['algoId'])
                and order.get('client_order_id')==leg['clientAlgoId']
                and order.get('symbol')==plan['symbol']),None)
            if (not actual or actual.get('status')!='NEW'
                    or actual.get('side')!=leg['side']
                    or actual.get('type')!=leg.get('orderType',leg.get('type'))
                    or actual.get('reduce_only') not in (True,'true')
                    or Decimal(str(actual.get('stop_price')))!=Decimal(str(leg['triggerPrice']))):
                return None
        for position in snapshot.get('positions',[]):
            if (position.get('symbol')==plan['symbol'] and position.get('side')==plan['side']
                    and position.get('engine')==ENGINE
                    and position.get('state')=='PROTECTED_OPEN'
                    and position.get('stale_exchange_read') is not True
                    and Decimal(str(position.get('entry_actual')))==Decimal(str(row['entry_order']['avgPrice']))
                    and abs(Decimal(str(position.get('qty'))))==Decimal(str(row['entry_order']['executedQty']))
                    and Decimal(str(position.get('stop_actual')))==Decimal(plan['stop_price'])
                    and Decimal(str(position.get('tp1_plan')))==Decimal(plan['target_price'])
                    and position.get('stop_order_count',0)>=1 and position.get('tp_order_count',0)>=1):
                return position
    except (KeyError,ValueError,TypeError,ArithmeticError):
        return None
    return None

def main():
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--discard-entry-ack',action='store_true')
    args=parser.parse_args()
    root=Path('/srv/ai-server/trading'); symbol='ETHUSDT'
    report=root/'research_lab/reports/successor_full_actual_ui_demo_retry3_20261006.json'
    if report.exists():raise ValueError('new_report_required')
    if args.discard_entry_ack:
        try:from test_successor_full_lost_ack_demo import LostAckConsumer
        except ModuleNotFoundError:from tools.test_successor_full_lost_ack_demo import LostAckConsumer
        consumer=LostAckConsumer(root)
    else:consumer=Consumer(root)
    gateway=consumer.gateway
    if consumer.activation().get('orders_enabled') is not False or consumer.ledger.active():
        raise ValueError('paused_flat_ledger_required')
    if Decimal(gateway.position(symbol)['positionAmt'])!=0:raise ValueError('test_symbol_must_be_flat')
    facts=gateway.prerequisites(symbol)
    gateway.market(symbol,deadline_ms=milliseconds()+5000)
    template=json.loads((root/'research_lab/reports/successor_full_demo_short_20261006.json').read_text())['plan']
    boundary=(milliseconds()//300000+1)*300000
    print(json.dumps(dict(status='UI_ENGINEERING_WAITING_REAL_BOUNDARY',boundary_ms=boundary)),flush=True)
    while milliseconds()<boundary:time.sleep(.2)
    proof=dict(test_kind='ACTUAL_DEMO_UI_ENGINEERING_ONLY',economic_validation=False,natural_entries_enabled=False)
    cleanup=None
    try:
        with write_lock() as acquired:
            if not acquired:raise ValueError('lock_busy_no_order')
            if consumer.activation().get('orders_enabled') is not False:raise ValueError('entries_must_remain_paused')
            quote=gateway.market(symbol,deadline_ms=boundary+14999); tick=Decimal(facts['rules']['tick_size'])
            entry=Decimal(quote['best_bid']); now=milliseconds()
            plan=dict(template,close_time=boundary-1,prepared_at_ms=now,expires_at_ms=boundary+14999,
                candidate_id=candidate_identity(symbol,'short',boundary-1),entry_reference=str(entry),
                stop_price=str((entry*Decimal('1.01')/tick).to_integral_value(rounding=ROUND_UP)*tick),
                target_price=str((entry*Decimal('.98')/tick).to_integral_value(rounding=ROUND_DOWN)*tick),
                frozen_breakout_level=str(entry*Decimal('1.005')),source_evidence_id=digest(quote),
                join_evidence_id=digest(['controlled-ui-short',boundary]))
            plan.pop('plan_hash',None);plan['plan_hash']=digest(plan)
            consumer.full_test_plan=plan
            result=consumer.prepare_and_dispatch(plan,policy=dict(consumer.activation(),mode='CONTROLLED_DEMO_TEST',orders_enabled=True),synthetic_test=True)
            proof.update(plan=plan,entry_result=result)
            if result.get('status')!='PROTECTED_OPEN':raise ValueError('actual_protected_fill_required')
            row=next(r for r in consumer.ledger.active() if r['candidate_id']==plan['candidate_id'])
            consumer.full_test_owned_row=row
            proof.update(verified_protection=row['verified_protection'],entry_order=row['entry_order'])
            atomic(report,proof)
        # Lifecycle must be able to reconcile; NEVER wait for it holding its write lock.
        deadline=time.monotonic()+45; matched=None; observations=[]
        while time.monotonic()<deadline:
            try:
                with urlopen('http://192.168.100.197:8094/api/snapshot',timeout=5) as response:
                    raw=response.read(4*1024*1024+1)
                if len(raw)>4*1024*1024:raise ValueError('ui_snapshot_bound')
                snapshot=json.loads(raw)
                positions=[p for p in snapshot.get('positions',[]) if p.get('symbol')==symbol and p.get('side')=='short']
                observations.append(dict(at_ms=milliseconds(),rows=positions,
                    test_symbol_orders=[order for order in snapshot.get('open_orders',[])
                        if order.get('symbol')==symbol]))
                matched=matched_ui_position(snapshot,row,plan)
                if matched:break
            except Exception as exc:observations.append(dict(at_ms=milliseconds(),error_type=type(exc).__name__))
            time.sleep(1)
        proof.update(ui_observations=observations,ui_matched_position=matched,ui_verified=bool(matched),
            ui_identity_contract='EXACT_ENTRY_QTY_GEOMETRY_AND_VERIFIED_ALGO_IDS_CLIENT_IDS')
        atomic(report,proof)
    finally:
        if getattr(consumer,'full_test_plan',None):
            with maintenance_lock():
                if consumer.activation().get('orders_enabled') is not False:raise ValueError('entries_changed_before_cleanup')
                cleanup=cleanup_owned_test(consumer)
        else:cleanup=dict(status='NO_TEST_PLAN_NO_EXCHANGE_CLEANUP_REQUIRED',exchange_writes=0)
        proof['cleanup']=cleanup;atomic(report,proof)
    if not proof.get('ui_verified') or cleanup.get('status')!='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED':
        raise ValueError('ui_or_cleanup_acceptance_failed')
    proof['status']='ACTUAL_DEMO_V4_UI_ENGINE_STOP_TP_OWNED_EXIT_FLAT_VERIFIED'
    atomic(report,proof);print(json.dumps(proof),flush=True)

if __name__=='__main__':main()

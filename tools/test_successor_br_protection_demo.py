"""Controlled BR SHORT Demo E2E; never enables natural entry activation.

Fresh real 5m boundary, original15s deadline, <=100notional, synthetic cohort.
Proves actual exchange entry/fill/original SL+TP/owned close/cleanup. No PnL edge.
"""
from decimal import Decimal,ROUND_DOWN,ROUND_UP
import argparse
import json
from pathlib import Path
import time
from execution_layer_v4.successor_demo_consumer_v2 import Consumer,write_lock,atomic
from execution_layer_v4.successor_demo_gateway_v2 import milliseconds,data
from research_lab.cpc_successor_v1.signal_plan_v2 import ENGINE,SCHEMA,candidate_identity,digest

ROOT=Path('/srv/ai-server/trading')
REPORT=ROOT/'research_lab/reports/successor_br_controlled_protection_test.json'

def main():
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    parser=argparse.ArgumentParser()
    parser.add_argument('--reject-protection-test',action='store_true',
        help='Inject local protection rejection; actual Demo fill must be safely closed.')
    parser.add_argument('--symbol',choices=('BRUSDT','ETHUSDT'),default='BRUSDT')
    options=parser.parse_args()
    report=ROOT/'research_lab/reports/successor_protection_rejection_demo_test.json' if options.reject_protection_test else REPORT
    consumer=Consumer(ROOT);gateway=consumer.gateway;symbol=options.symbol
    if consumer.activation()['orders_enabled'] is not False or consumer.ledger.active():
        raise ValueError('paused_clean_consumer_required')
    account=gateway.account()
    if any(Decimal(r['positionAmt'])!=0 for r in account['positions'] if r['symbol']==symbol):
        raise ValueError('test_symbol_must_be_flat')
    facts=gateway.prerequisites(symbol);gateway.market(symbol)
    boundary=(milliseconds()//300000+1)*300000
    print(json.dumps(dict(status='READS_WARMED_WAITING_TEST_BOUNDARY',boundary_ms=boundary,orders_enabled=False)),flush=True)
    while milliseconds()<boundary:time.sleep(.2)
    with write_lock() as acquired:
        if not acquired:raise ValueError('shared_lock_busy_no_order')
        if consumer.activation()['orders_enabled'] is not False:raise ValueError('natural_entries_must_remain_paused')
        quote=gateway.market(symbol);now=milliseconds();entry=Decimal(quote['best_bid']);tick=Decimal(facts['rules']['tick_size'])
        stop=(entry*Decimal('1.01')/tick).to_integral_value(rounding=ROUND_UP)*tick
        target=(entry*Decimal('.98')/tick).to_integral_value(rounding=ROUND_DOWN)*tick
        # Deliberately exercise representation noise at an exact grid point,
        # not a changed strategy target or a larger transport tolerance.
        target_raw=target+Decimal('1e-17')
        plan=dict(schema_version=SCHEMA,engine=ENGINE,timeframe='5m',runtime_authority='NONE',
            execution_authority='NONE',eligible_for_execution=False,executable=False,orders_enabled=False,
            economic_validation=False,symbol=symbol,side='short',close_time=boundary-1,prepared_at_ms=now,
            expires_at_ms=boundary-1+15000,candidate_id=candidate_identity(symbol,'short',boundary-1),
            join_evidence_id=digest(['controlled-br-short',boundary]),source_evidence_id=digest(quote),
            membership_sha256=consumer.membership,entry_policy_sha256=consumer.entry_policy,
            entry_reference=str(entry),stop_price=str(stop),target_price=str(target_raw),
            frozen_breakout_level=str(entry*Decimal('1.005')),target_mode='FIXED_PRICE_NOT_RECOMPUTED_FROM_FILL',
            risk_allocation='UNBOUND',synthetic_test=True)
        plan['plan_hash']=digest(plan)
        policy=dict(consumer.activation(),mode='CONTROLLED_DEMO_TEST',orders_enabled=True)
        failure_closes=[]
        if options.reject_protection_test:
            # Fault injection is LOCAL, not an invalid Binance order. Entry,
            # authenticated ownership, reduceOnly exit and flat read are REAL.
            gateway.client.submit_algo_order=lambda request:dict(ok=False,error=dict(code=-2021))
            actual_close=gateway.emergency_close
            def capture_close(*args,**kwargs):
                close=actual_close(*args,**kwargs);failure_closes.append(close);return close
            gateway.emergency_close=capture_close
        result=consumer.prepare_and_dispatch(plan,policy=policy,synthetic_test=True)
        proof=dict(test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',economic_validation=False,
            plan=plan,entry_result=result,natural_entries_enabled=False)
        atomic(report,proof)
        print(json.dumps(dict(status='ENTRY_STAGE_DONE',result=result)),flush=True)
        if options.reject_protection_test:
            proof.update(fault_injection='LOCAL_BOTH_PROTECTION_LEGS_REJECTED_NO_INVALID_EXCHANGE_REQUEST',
                failure_closes=failure_closes)
            atomic(report,proof)
            if (result.get('status')!='FILL_RECONCILIATION_OR_PROTECTION_FAILED'
                    or result.get('emergency_close_verified') is not True or len(failure_closes)!=1
                    or any(r['candidate_id']==plan['candidate_id'] for r in consumer.ledger.active())):
                raise ValueError('injected_failure_not_closed_no_success_claim')
            close=failure_closes[0]
            entry=gateway.lookup(dict(symbol=symbol,newClientOrderId='csv2_'+plan['candidate_id'][:30]))
            if entry['status']!='FOUND' or entry['order']['status']!='FILLED':raise ValueError('actual_test_fill_required')
            remaining=data(gateway.client.open_algo_orders(symbol))
            if isinstance(remaining,dict):remaining=remaining.get('orders',[])
            if remaining:raise ValueError('unexpected_test_symbol_orders')
            proof.update(status='ACTUAL_DEMO_FILL_PROTECTION_REJECTION_OWNED_EXIT_FLAT_VERIFIED',
                entry_order=entry['order'],controlled_exit=close,flat=gateway.position(symbol),
                finished_at_ms=milliseconds(),remaining_test_orders=0)
            atomic(report,proof);print(json.dumps(proof,indent=2),flush=True);return
        if result.get('status')!='PROTECTED_OPEN':raise ValueError('controlled_test_not_protected_no_success_claim')
        row=next(r for r in consumer.ledger.active() if r['candidate_id']==plan['candidate_id'])
        proof['verified_protection']=row['verified_protection'];proof['entry_order']=row['entry_order']
        close=gateway.emergency_close(row['entry_order'],gateway.position(symbol),
            claim_submit=lambda:consumer.ledger.claim_emergency_exit(plan['candidate_id']))
        proof['controlled_exit']=close;atomic(report,proof)
        if not close.get('verified'):raise ValueError('controlled_exit_not_verified_no_retry')
        proof['ledger_closure']=consumer.ledger.save_closure(candidate_id=plan['candidate_id'],position=close['position'],exit_order=close['order'])
        for leg in row['verified_protection']:
            gateway.client.cancel_algo_order(symbol=symbol,algo_id=leg['algoId'])
        remaining=data(gateway.client.open_algo_orders(symbol))
        if isinstance(remaining,dict):remaining=remaining.get('orders',[])
        owned={r['algoId'] for r in row['verified_protection']}
        if any(r['algoId'] in owned for r in remaining):raise ValueError('test_owned_leg_cleanup_not_verified')
        proof.update(status='ACTUAL_DEMO_ENTRY_FILL_SL_TP_CLOSE_CLEANUP_VERIFIED',finished_at_ms=milliseconds(),
            flat=gateway.position(symbol),remaining_test_orders=0)
        atomic(report,proof);print(json.dumps(proof,indent=2),flush=True)

if __name__=='__main__':main()

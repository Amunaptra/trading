"""Operator-authorized SYNTHETIC Demo E2E, NOT a natural/economic cohort.

Fresh test identity is created only at a real 5m boundary. No historic natural
plan is retimed; original 15s deadline and all dispatcher checks still apply.
Existing shared V4 write lock covers settings/entry/protection/exit.
"""
from decimal import Decimal, ROUND_DOWN, ROUND_UP
import argparse
import json
from pathlib import Path
import time

from execution_layer_v4.successor_demo_consumer_v2 import Consumer,write_lock,atomic
from execution_layer_v4.successor_demo_gateway_v2 import milliseconds
from research_lab.cpc_successor_v1.signal_plan_v2 import ENGINE,SCHEMA,candidate_identity,digest


def main():
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    root=Path('/srv/ai-server/trading'); consumer=Consumer(root)
    parser=argparse.ArgumentParser(); parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    if args.resume:
        proof=json.loads((root/'research_lab/reports/successor_demo_roundtrip_v2_live.json').read_text())
        if proof.get('test_kind')!='SYNTHETIC_DEMO_ENGINEERING_ONLY': raise ValueError('exact_synthetic_proof_required')
        with write_lock() as acquired:
            if not acquired: raise ValueError('shared_lock_busy_resume_later')
            row=next(r for r in consumer.ledger.active() if r['candidate_id']==proof['plan']['candidate_id'])
            request=dict(symbol=row['symbol'],newClientOrderId='sv2exit_'+str(row['entry_order']['orderId']))
            lookup=consumer.gateway.lookup(request)
            if lookup['status']!='FOUND': raise ValueError('exact_exit_not_found_no_resubmit')
            flat=consumer.gateway.position(row['symbol']); closed=dict(verified=Decimal(flat['positionAmt'])==0,order=lookup['order'],position=flat)
            finish(consumer,row,proof,closed)
        return
    policy=dict(schema_version='SuccessorV4DemoActivationV2',environment='binance_futures_demo',
        execution_authority='V4_DEMO_SUCCESSOR_V2',orders_enabled=True,mode='CONTROLLED_DEMO_TEST',
        operator_limits_sha256=digest(consumer.limits),membership_sha256=consumer.membership,
        entry_policy_sha256=consumer.entry_policy,entry_type='LIMIT_IOC',stop_target_owner='ORIGINAL_SIGNAL_PLAN',
        selected_notional_usdt='100',liquidation_buffer_r='1',round_trip_slippage_allowance_bp='6',
        max_quote_age_ms=2000,max_entry_adverse_band_bp='3',max_demo_spread_bp='20',max_public_demo_basis_r='.25')
    consumer.gateway.account(); facts=consumer.gateway.prerequisites('BTCUSDT'); consumer.gateway.market('BTCUSDT')
    consumer.gateway.market('BTCUSDT')
    # Caller session may yield; no blocking sleep longer than 1 second.
    boundary=(milliseconds()//300000+1)*300000
    print(json.dumps(dict(status='READS_WARMED_WAITING_FRESH_TEST_BOUNDARY',boundary_ms=boundary)),flush=True)
    while milliseconds()<boundary: time.sleep(.2)
    proof=dict(test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',economic_validation=False,
        host='192.168.100.197',started_at_ms=milliseconds(),source_outbox_changed=False)
    with write_lock() as acquired:
        if not acquired:
            proof.update(status='SHARED_V4_LOCK_BUSY_NO_ORDER'); print(json.dumps(proof)); return
        quote=consumer.gateway.market('BTCUSDT'); now=milliseconds(); close=boundary-1
        entry=Decimal(quote['best_ask']); tick=Decimal(facts['rules']['tick_size'])
        stop=(entry*Decimal('.99')/tick).to_integral_value(rounding=ROUND_DOWN)*tick
        target=(entry*Decimal('1.02')/tick).to_integral_value(rounding=ROUND_UP)*tick
        plan=dict(schema_version=SCHEMA,engine=ENGINE,timeframe='5m',runtime_authority='NONE',
            execution_authority='NONE',eligible_for_execution=False,executable=False,orders_enabled=False,
            economic_validation=False,symbol='BTCUSDT',side='long',close_time=close,prepared_at_ms=now,
            expires_at_ms=close+15000,candidate_id=candidate_identity('BTCUSDT','long',close),
            join_evidence_id=digest(['synthetic-demo-test',close]),source_evidence_id=digest(quote),
            membership_sha256=consumer.membership,entry_policy_sha256=consumer.entry_policy,
            entry_reference=str(entry),stop_price=str(stop),target_price=str(target),
            frozen_breakout_level=str(entry*Decimal('.995')),target_mode='FIXED_PRICE_NOT_RECOMPUTED_FROM_FILL',
            risk_allocation='UNBOUND',synthetic_test=True)
        plan['plan_hash']=digest(plan)
        atomic(root/'research_lab/reports/successor_demo_roundtrip_v2_plan.json',plan)
        outcome=consumer.prepare_and_dispatch(plan,policy=policy,synthetic_test=True)
        proof.update(entry=outcome,plan=plan,entry_done_at_ms=milliseconds())
        atomic(root/'research_lab/reports/successor_demo_roundtrip_v2_live.json',proof)
        print(json.dumps(dict(status='ENTRY_STAGE_DONE',outcome=outcome)),flush=True)
        if outcome.get('status')=='PROTECTED_OPEN':
            row=next(r for r in consumer.ledger.active() if r['candidate_id']==plan['candidate_id'])
            position=consumer.gateway.position('BTCUSDT')
            closed=consumer.gateway.emergency_close(row['entry_order'],position,
                allow_submit=consumer.ledger.claim_emergency_exit(plan['candidate_id']))
            finish(consumer,row,proof,closed)
            return
        else: proof['status']='TEST_ENTRY_NOT_PROTECTED_NO_SUCCESS_CLAIM'
        proof['finished_at_ms']=milliseconds()
        atomic(root/'research_lab/reports/successor_demo_roundtrip_v2_live.json',proof)
        print(json.dumps(proof),flush=True)


def finish(consumer,row,proof,closed):
    proof['controlled_exit']=closed;proof['verified_protection']=row['verified_protection']
    if closed.get('verified'):
        proof['reservation_closure']=consumer.ledger.save_closure(candidate_id=row['candidate_id'],
            position=closed['position'],exit_order=closed['order'])
        cleanup=[]
        for leg in row['verified_protection']:
            response=consumer.gateway.client.cancel_algo_order(symbol=row['symbol'],algo_id=int(leg['algoId']))
            cleanup.append(dict(algoId=leg['algoId'],ok=bool(response.get('ok'))))
        proof['test_leg_cleanup']=cleanup
        proof['status']='DEMO_ENTRY_FILL_SL_TP_CLOSE_VERIFIED'
    else: proof['status']='CONTROLLED_EXIT_NOT_VERIFIED_RECOVERY_REQUIRED'
    proof['finished_at_ms']=milliseconds()
    atomic(consumer.root/'research_lab/reports/successor_demo_roundtrip_v2_live.json',proof)
    print(json.dumps(proof),flush=True)


if __name__=='__main__':main()

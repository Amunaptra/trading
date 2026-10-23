"""Ten actual Demo preparation GETs through the full consumer; zero writes.

Measures five/ten completion cutoffs, not ten fills or economic expectancy.
Every job retains the next real closed-5m timestamp and its original 15s TTL.
"""
from concurrent.futures import as_completed
import json
from pathlib import Path
import time
from execution_layer_v4.successor_demo_consumer_v2 import Consumer, atomic
from research_lab.cpc_successor_v1.signal_plan_v2 import candidate_identity,digest

def main():
    root=Path('/srv/ai-server/trading')
    report=root/'research_lab/reports/successor_full_actual_read_burst_20261006.json'
    if report.exists():raise ValueError('unique_report_required')
    consumer=Consumer(root)
    if consumer.activation().get('orders_enabled') is not False or consumer.ledger.active():
        raise ValueError('paused_flat_ledger_required')
    if not consumer.full_universe:raise ValueError('full_scope_required')
    template=json.loads((root/'research_lab/reports/successor_full_demo_short_20261006.json').read_text())['plan']
    names=['BTCUSDT','ETHUSDT','BNBUSDT','SOLUSDT','XRPUSDT','ADAUSDT','AVAXUSDT','LINKUSDT','DOGEUSDT','DOTUSDT']
    if not set(names).issubset(consumer.symbols):raise ValueError('scope_members_required')
    boundary=(int(time.time()*1000)//300000+1)*300000
    print(json.dumps(dict(status='READ_ONLY_BURST_WAITING_BOUNDARY',boundary_ms=boundary,exchange_writes=0)),flush=True)
    while int(time.time()*1000)<boundary:time.sleep(.2)
    plans=[]
    for symbol in names:
        plan=dict(template,symbol=symbol,close_time=boundary-1,prepared_at_ms=int(time.time()*1000),
            expires_at_ms=boundary-1+15000,candidate_id=candidate_identity(symbol,'short',boundary-1))
        plan.pop('plan_hash',None);plan['plan_hash']=digest(plan);plans.append(plan)
    started=int(time.time()*1000); jobs=consumer.start_initial_reads(plans)
    outcomes=[]
    for future in as_completed(jobs.values(),timeout=30):
        identity=next(k for k,v in jobs.items() if v is future)
        symbol=next(p['symbol'] for p in plans if p['candidate_id']==identity)
        finished=int(time.time()*1000)
        try:
            facts,account=future.result()
            outcome=dict(status='ACTUAL_DEMO_GET_PREPARATION_COMPLETE',account_complete=account.get('complete') is True)
        except Exception as exc:
            outcome=dict(status='GET_PREPARATION_FAILED_OR_EXPIRED',error_type=type(exc).__name__)
        outcomes.append(dict(symbol=symbol,finished_at_ms=finished,close_to_completion_ms=finished-(boundary-1),
            within_original_deadline=finished<=boundary-1+15000,**outcome))
    consumer.initial_read_pool.shutdown(wait=True,cancel_futures=True)
    proof=dict(test_kind='ACTUAL_DEMO_GET_BURST_ONLY',exchange_writes=0,economic_validation=False,
        started_at_ms=started,close_time=boundary-1,original_expires_at_ms=boundary-1+15000,
        outer_read_workers=2,queued_jobs=len(jobs),outcomes=outcomes,
        successful_within_15s=sum(r['within_original_deadline'] and r['status']=='ACTUAL_DEMO_GET_PREPARATION_COMPLETE' for r in outcomes),
        five_job_completion_ms=outcomes[4]['close_to_completion_ms'] if len(outcomes)>=5 else None,
        ten_job_completion_ms=outcomes[9]['close_to_completion_ms'] if len(outcomes)>=10 else None,
        fill_capacity_proven=False,read_metrics=consumer.gateway.client.read_metrics())
    atomic(report,proof);print(json.dumps(proof),flush=True)

if __name__=='__main__':main()

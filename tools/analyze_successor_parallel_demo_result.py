"""Bounded read-only capacity/loaded-close observation, not economic validation."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.request import urlopen


def engineering_acceptance(proof, rows):
    """Do not confuse capacity, financial visibility, or overall stability."""
    protected=[a for a in proof.get('attempts',[]) if a['status']=='PROTECTED_OPEN']
    plans={p['candidate_id']:p['plan_hash'] for p in proof.get('plans',[])}
    expected={plans[a['candidate_id']] for a in protected}
    seen={r.get('plan_hash') for r in rows}
    within=sum(a['finished_at_ms']<=proof['boundary_ms']-1+15000 for a in protected)
    capacity=bool(proof.get('ten_entry_capacity_proven') is True and len(protected)==10
                  and len(expected)==10 and within==10 and proof.get('original_policy_restored_exact') is True)
    target=proof.get('capacity_target')
    loaded=bool(proof.get('loaded_capacity10') is True
        and proof.get('loaded_total_capacity_proven') is True
        and type(target) is int and 1<=target<=9
        and len(proof.get('before_boundary',[]))+target==10
        and len(proof.get('ten_protected_owner_snapshot',[]))==10
        and len(protected)==len(expected)==within==target
        and proof.get('original_policy_restored_exact') is True)
    accounted=bool(expected and len(rows)==len(expected) and seen==expected
        and all(r.get('evaluation_eligible') is False for r in rows)
        and all(isinstance(r.get('sync_delay_seconds'),(int,float))
                and r['sync_delay_seconds']>=0 for r in rows))
    return dict(capacity_acceptance='PASS' if capacity else 'FAIL',
        loaded_total_capacity_acceptance='PASS' if loaded else 'NOT_PROVEN',
        close_accounting_acceptance='PASS' if accounted else 'PENDING_OR_FAILED',
        acceptance=('CAPACITY_PASS_CLOSE_ACCOUNTING_VERIFIED_LATENCY_OBSERVED' if capacity and accounted
                    else 'CAPACITY_PASS_WAITING_CLOSE_ACCOUNTING' if capacity else 'CAPACITY_SHORTFALL'),
        full_stability_proven=False)


def main():
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    root=Path('/srv/ai-server/trading'); parser=argparse.ArgumentParser()
    parser.add_argument('--report',type=Path,required=True); args=parser.parse_args()
    if args.report.resolve().parent!=(root/'research_lab/reports').resolve():raise ValueError('exact_demo_report_required')
    proof=json.loads(args.report.read_text()); boundary=proof['boundary_ms']
    if proof.get('test_kind')!='SYNTHETIC_DEMO_ENGINEERING_ONLY':raise ValueError('controlled_engineering_report_required')
    keys={r['plan_hash'] for r in proof.get('plans',[])}
    with urlopen('http://192.168.100.197:8094/api/snapshot',timeout=8) as response:
        ui=json.loads(response.read(4194305))
    rows=[{k:r.get(k) for k in ('symbol','plan_hash','closed_at','v4_synced_at','db_materialized_at',
        'sync_delay_seconds','sync_timing_source','evaluation_eligible','evaluation_reason')}
        for r in ui['closed_trades_all'] if r.get('plan_hash') in keys]
    attempts=[dict(symbol=a['symbol'],status=a['status'],reason=a.get('reason'),
        finished_after_close_ms=a['finished_at_ms']-boundary,trace=a.get('preparation_trace'))
        for a in proof.get('attempts',[])]
    result=dict(at_utc=datetime.now(timezone.utc).isoformat(),source_report=str(args.report),
        capacity_target=proof['capacity_target'],ten_entry_capacity_proven=proof['ten_entry_capacity_proven'],
        protected_count=sum(a['status']=='PROTECTED_OPEN' for a in attempts),
        protected_within_original_15s=sum(a['status']=='PROTECTED_OPEN' and a['finished_after_close_ms']<=14999 for a in attempts),
        original_policy_restored_exact=proof.get('original_policy_restored_exact') is True,
        attempts=attempts,closed_rows=rows,closed_count=len(rows),
        all_loaded_closes_excluded_from_strategy=bool(rows) and all(r['evaluation_eligible'] is False for r in rows),
        max_observed_close_to_ui_seconds=max((r['sync_delay_seconds'] for r in rows if isinstance(r['sync_delay_seconds'],(int,float))),default=None),
        live_positions=ui['positions'],exchange_writes=0,execution_source_changed=False,economic_validation=False,
        **engineering_acceptance(proof,rows))
    path=root/'research_lab/reports'/('successor_parallel_capacity_analysis_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    atomic(path,result); print(json.dumps({k:v for k,v in result.items() if k not in ('attempts','closed_rows','live_positions')}|dict(report=str(path))))


if __name__=='__main__':main()

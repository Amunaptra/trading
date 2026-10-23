"""Cold exact experiment comparison; no requests, code or policy writes.

Different real-close windows are observational, not a causal speed proof.
Ten-entry capacity remains unproven even if both two-entry rounds pass.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path


def analyze(experiment, runner, response):
    events=experiment.get('events',[])
    plans=runner.get('plans',[]); attempts=runner.get('attempts',[])
    cleanup=runner.get('cleanup',[])
    ids={p['candidate_id'] for p in plans}
    if (experiment.get('response')!=response or experiment.get('process_only') is not True
            or experiment.get('dropped')!=0 or not experiment.get('original_hashes')
            or experiment.get('original_hashes')!=experiment.get('final_hashes')
            or experiment.get('canonical_sources_unchanged') is not True
            or runner.get('test_kind')!='SYNTHETIC_DEMO_ENGINEERING_ONLY'
            or runner.get('capacity_target')!=2
            or len(plans)!=2 or len(ids)!=2
            or runner.get('original_policy_restored_exact') is not True
            or len(events)!=2 or any(e.get('kind')!='ENTRY_POST' for e in events)
            or {e.get('symbol') for e in events}!={p['symbol'] for p in plans}
            or len(attempts)!=2 or {a.get('candidate_id') for a in attempts}!=ids
            or len(cleanup)!=2 or {c.get('candidate_id') for c in cleanup}!=ids
            or any(c['result'].get('status')!='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED' for c in cleanup)):
        raise ValueError('exact_completed_response_pair_required')
    boundary=runner['boundary_ms']; timings=[]
    for event in events:
        start,end=event['started_at_ms'],event['finished_at_ms']
        if type(start) is not int or type(end) is not int or end<start:
            raise ValueError('valid_post_timing_required')
        attempt=next(a for a in attempts if a['symbol']==event['symbol'])
        if attempt['status']!='PROTECTED_OPEN' or not boundary<=attempt['finished_at_ms']<=boundary+14999:
            raise ValueError('original_15s_protection_required')
        timings.append(dict(symbol=event['symbol'],post_ms=end-start,
            protected_after_close_ms=attempt['finished_at_ms']-boundary))
    return dict(response=response,timings=timings,total_serial_entry_post_ms=sum(r['post_ms'] for r in timings),
        max_protection_after_close_ms=max(r['protected_after_close_ms'] for r in timings),
        two_entry_protection_cleanup_restoration_passed=True)


def main():
    root=Path('/srv/ai-server/trading'); reports=root/'research_lab/reports'
    parser=argparse.ArgumentParser(); parser.add_argument('--ack',type=Path,required=True)
    parser.add_argument('--result',type=Path,required=True); args=parser.parse_args()
    pairs=[]
    for path,response in ((args.ack,'ACK'),(args.result,'RESULT')):
        if path.resolve().parent!=reports.resolve():raise ValueError('exact_cold_report_required')
        experiment=json.loads(path.read_text())
        references=experiment.get('runner_reports',[])
        if len(references)!=1:raise ValueError('one_exact_runner_receipt_required')
        runner=Path(references[0])
        if runner.resolve().parent!=reports.resolve():raise ValueError('runner_report_scope_required')
        pairs.append(analyze(experiment,json.loads(runner.read_text()),response))
    proof=dict(rounds=pairs,exchange_requests=0,financial_writes=0,
        same_market_window=False,causal_latency_advantage_proven=False,
        actual_ten_capacity_proven=False,overall_goal_complete=False)
    output=reports/('successor_entry_response_comparison_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    with output.open('x') as stream:json.dump(proof,stream,indent=2)
    print(json.dumps(dict(report=str(output),**proof)),flush=True)


if __name__=='__main__':main()

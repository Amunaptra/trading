"""Exact observed timestamp differences; no historical timestamp invention."""
import argparse
import hashlib
import json
from pathlib import Path


def analyze(proof):
    rows=[]
    for a in proof['natural_timed_attempts']:
        t=a['preparation_trace']['initial_read_timing']
        if t['clock_basis']!='OUTER_PREPARATION_JOB_NOT_HTTP_ENDPOINT_REQUEST_START':raise ValueError('clock_basis')
        for label,left,right in (('queue_wait_ms','queued_at_ms','worker_started_at_ms'),
            ('outer_read_duration_ms','worker_started_at_ms','read_ready_at_ms'),
            ('ready_to_dispatch_ms','read_ready_at_ms','dispatch_started_at_ms')):
            expected=t[right]-t[left]
            if expected<0 or t[label]!=expected:raise ValueError('timing_identity')
        source=a['original_expires_at_ms']-15000
        rows.append(dict(candidate=a['candidate_id'],symbol=a['symbol'],status=a['status'],
            read_failure_code=a.get('read_error_code'),original_close_ms=source,
            queue_wait_ms=t['queue_wait_ms'],outer_read_duration_ms=t['outer_read_duration_ms'],
            read_ready_after_close_ms=t['read_ready_at_ms']-source,
            ready_to_dispatch_ms=t['ready_to_dispatch_ms'],dispatch_after_close_ms=t['dispatch_started_at_ms']-source,
            initial_or_final_read_deadline_ms=a['original_expires_at_ms']-1000,
            read_budget_remaining_at_dispatch_ms=a['original_expires_at_ms']-1000-t['dispatch_started_at_ms'],
            entry_budget_remaining_at_dispatch_ms=a['original_expires_at_ms']-t['dispatch_started_at_ms'],
            observed_preparation_stages=a['preparation_trace']['stages'],
            actual_endpoint_start_not_recorded=True))
    return dict(rows=rows,natural_samples=len(rows),consumer_sha256=proof['consumer_sha256'],
        measured_ready_wait_not_inferred_from_empty_stage=True,
        history_before_observation_not_reconstructed=True,force_orders_for_measurement=False,
        earlier_dispatch_profitability_proved=False,source_loss_cure=False,
        financial_writes=0,exchange_requests=0)


def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    raw=a.source.read_bytes();r=analyze(json.loads(raw));r['source_sha256']=hashlib.sha256(raw).hexdigest()
    r['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8',newline='\n') as out:json.dump(r,out,sort_keys=True,indent=2)
    print(json.dumps(r))


if __name__=='__main__':main()

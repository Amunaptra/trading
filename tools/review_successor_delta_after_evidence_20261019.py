"""Cash-check only NEW closes from the bounded audit-amended capture."""
import argparse
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_post_clock_epoch_20261017 import analyze

def classify_finalization(previous,current):
    old={r['candidate']:r for r in previous['owners']}
    final=[r for r in current['owners'] if r['state']=='CLOSED']
    known=[r['candidate'] for r in final if old.get(r['candidate'],{}).get('canonical')
           and old[r['candidate']]['canonical'].get('status')=='closed']
    return dict(newly_finalized_owner_count=len(final),
                previously_observed_canonical_closed_now_owner_finalized=known,
                newly_observed_canonical_close_candidates=[r['candidate'] for r in final if r['candidate'] not in known],
                ownership_finalization_is_not_always_new_exchange_close=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--capture',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--previous',type=Path);a=p.parse_args()
    raw=a.capture.read_bytes()
    if len(raw)>16*1024**2:raise ValueError('capture_bound')
    c=json.loads(raw)
    rows=[r for r in c['owners'] if r['state']=='CLOSED']
    result=analyze(dict(c,owners=rows),expected_count=len(rows)) if rows else None
    report=dict(capture_sha256=hashlib.sha256(raw).hexdigest(),captured_at=c['captured_at'],
        new_closed_count=len(rows),new_stop_count=sum(r['canonical']['outcome']=='stop' for r in rows),
        new_cash=result,owner_states=c['complete_owner_state_counts'],
        previous_closed_count=len(c['previous_closed_owners_retained_by_reference']),
        consumer_pid=c['actual_consumer_pid'],consumer_state=c['consumer_state'],
        consumer_status_age_ms=c['observed_at_ms']-c['consumer_generated_at_ms'],
        recorder_status=c['recorder_status'],all_winners_open_unknown_retained=True,
        new_exchange_requests=0,production_changes=0,economic_advantage_established=False)
    if a.previous:
        previous_raw=a.previous.read_bytes()
        if hashlib.sha256(previous_raw).hexdigest()!=c['previous_capture_sha256']:
            raise ValueError('previous_boundary_pin')
        report['canonical_vs_owner_finalization']=classify_finalization(json.loads(previous_raw),c)
    with a.output.open('x') as f:json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in report.items() if k not in ('new_cash','recorder_status')}))

if __name__=='__main__':main()

"""Bounded read-only post-clean-start funnel diagnosis; no exchange requests."""
from pathlib import Path
import json
import sqlite3
from contextlib import closing
from collections import Counter
from datetime import datetime, timezone

ROOT=Path('/mnt/SlotEng/Project/trading')

def main():
    policy=json.loads((ROOT/'execution_layer_v4/config/successor_evaluation_v2.json').read_text())
    since=policy['entries_from_ms']
    activation=json.loads((ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json').read_text())
    status=json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_text())
    consumer=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
    outbox=json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/signal_plans.json').read_text())
    dbpath=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with closing(sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        submitted=[]
        for state,raw in db.execute('select state,payload from reservations'):
            item=json.loads(raw)
            if item.get('submitted_at_ms',0)>=since:
                submitted.append(dict(symbol=item['symbol'],state=state,submitted_at_ms=item['submitted_at_ms']))
    files=sorted((ROOT/'data_lake/cpc_successor/entry_v2_coverage/date=2026-10-05').glob('*.jsonl'))
    if len(files)>64: raise ValueError('audit_file_bound')
    count=Counter(); events=[]; markets=[]; consumed=0
    for path in files:
        with path.open('rb') as stream:
            for line in stream:
                consumed+=len(line)
                if consumed>256*1024*1024: raise ValueError('cold_audit_byte_bound')
                if not line.endswith(b'\n'): break
                row=json.loads(line)
                stamp=row.get('generated_at_ms',row.get('recorded_at_ms',0))
                if stamp<since: continue
                kind=row.get('kind',row.get('event'))
                count[kind]+=1
                if kind in ('SIGNAL_PLAN_PUBLICATION','SIGNAL_PLAN_PUBLICATION_FAILED','SIGNAL_PLAN_DRAFT_REJECTED'):
                    events.append({k:v for k,v in row.items() if k not in ('record_sha256','previous_record_sha256')})
                if kind=='MARKET_JOB_RESULT':
                    value=row.get('result',{})
                    markets.append({k:v for k,v in value.items() if k!='market'})
                    for side,join in value.get('joins',{}).items():
                        count[side+':'+str(join.get('status'))]+=1
    print(json.dumps(dict(observed_at_utc=datetime.now(timezone.utc).isoformat(),boundary_ms=since,
        activation={k:activation.get(k) for k in ('orders_enabled','mode','max_quote_age_ms','max_demo_spread_bp')},
        reservations_after_boundary=submitted,consumer=consumer,
        audit_files=len(files),audit_bytes=consumed,post_boundary_events=dict(count),
        signal_events=events[-20:],market_events=markets[-20:],outbox=outbox,
        missing_context_symbols=status.get('missing_context_symbols'),
        source_counters=status.get('counters')),indent=2))

if __name__=='__main__': main()

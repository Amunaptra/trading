"""Bounded read-only attempt/cohort timing; no gateway, order or settings writes."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3


def summarize(rows):
    stages=defaultdict(list);cohorts=defaultdict(list)
    for row in rows:
        trace=row.get('preparation_trace') or {}
        for item in trace.get('stages',[]):
            duration=item.get('duration_ms')
            if type(duration) is int and duration>=0:stages[item['stage']].append(duration)
        expiry=row.get('original_expires_at_ms')
        if type(expiry) is int:cohorts[expiry].append(row)
    def stats(values):
        values=sorted(values)
        return dict(count=len(values),p50_ms=values[(len(values)-1)//2],
                    p95_ms=values[min(len(values)-1,int(len(values)*.95))],max_ms=values[-1])
    return dict(attempts=len(rows),statuses=dict(Counter(r.get('status') for r in rows)),
        read_error_codes=dict(Counter(r.get('read_error_code') or r.get('error_type')
            for r in rows if r.get('status') in ('INITIAL_READ_UNAVAILABLE',
                'FINAL_ACCOUNT_READ_UNAVAILABLE','DEMO_QUOTE_READ_UNAVAILABLE'))),
        error_stages=dict(Counter((r.get('preparation_trace') or {}).get('current_stage')
            for r in rows if r.get('status')=='PREPARATION_OR_DISPATCH_ERROR')),
        reasons=dict(Counter(r.get('reason') for r in rows if r.get('reason'))),
        stages={key:stats(value) for key,value in stages.items()},
        cohorts=[dict(expires_at_ms=expiry,attempts=len(group),
            protected=sum(r.get('status')=='PROTECTED_OPEN' for r in group),
            finished_after_expiry=sum(r['finished_at_ms']>expiry for r in group),
            symbols=[r.get('symbol') for r in group])
            for expiry,group in sorted(cohorts.items(),reverse=True)][:64])


def main():
    root=Path('/srv/ai-server/trading');runtime=root/'execution_layer_v4/runtime'
    with sqlite3.connect((runtime/'successor_attempts_v2.sqlite3').as_uri()+'?mode=ro',uri=True,timeout=2) as db:
        rows=[json.loads(r[0]) for r in db.execute('SELECT payload FROM attempts ORDER BY finished DESC LIMIT 2048')]
    result=dict(at_utc=datetime.now(timezone.utc).isoformat(),exchange_calls=0,exchange_writes=0,
                scope='RETAINED_ATTEMPTS_MULTIPLE_CODE_GENERATIONS',**summarize(rows))
    status=json.loads((runtime/'successor_demo_consumer_v2.json').read_text())
    since=(status.get('counters') or {}).get('started_at_ms')
    if type(since) is int:
        result['current_process']=dict(started_at_ms=since,**summarize([r for r in rows if r['finished_at_ms']>=since]))
    report=root/'research_lab/reports'/('successor_entry_latency_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    report.write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(report=str(report),**result)))


if __name__=='__main__':main()

"""Bounded SQLite read-only inventory; no financial constructors or exchange calls."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

root=Path('/srv/ai-server/trading')
with closing(sqlite3.connect((root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
    db.execute('PRAGMA query_only=ON')
    rows=db.execute("SELECT state,payload FROM reservations WHERE state!='CLOSED' ORDER BY rowid DESC LIMIT 30").fetchall()
    result=[]
    for state,payload in rows:
        if len(payload)>1048576:raise ValueError('owner_payload_bound')
        owner=json.loads(payload)
        result.append({k:owner.get(k) for k in ('symbol','candidate_id','reserved_at_ms','submitted_at_ms','recovery_failure')}|{'state':state})
        if owner.get('symbol')=='SEIUSDT':
            result[-1]['allocation']=owner.get('allocation')
            result[-1]['entry_request']=owner.get('binding',{}).get('entry_request')
events=[]
path=root/'execution_layer_v4/runtime/exchange_write_events.jsonl'
with path.open('rb') as stream:
    stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-1048576))
    if size>1048576:stream.readline()
    for line in stream:
        try:event=json.loads(line)
        except (ValueError,UnicodeDecodeError):continue
        params=event.get('params') or {}
        if params.get('symbol')!='SEIUSDT':continue
        error=event.get('error') or {}
        events.append(dict(method=event.get('method'),path=event.get('path'),
            ok=event.get('ok'),http_status=event.get('http_status'),
            client_id=params.get('newClientOrderId'),
            error_code=error.get('code') if isinstance(error,dict) else None))
print(json.dumps({'inventory':result,'sei_write_evidence':events[-10:],
    'exchange_requests':0,'financial_writes':0}))

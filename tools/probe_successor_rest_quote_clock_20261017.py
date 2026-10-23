"""Two unsigned Demo GETs and fourteen indexed attempt reads, no trading writes."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import time
import urllib.request

ROOT=Path('/mnt/SlotEng/Project/trading')
SELECTION_SHA='bf1b1a7bd690fbf473caf3459ab820a26afe54d525cdfe67835a74cce47979c6'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--selection',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.parent!=Path('/tmp') or args.output.exists():raise ValueError('new_tmp_output_required')
    raw=args.selection.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SELECTION_SHA:raise ValueError('selection_pin')
    selected=json.loads(raw)['rows']
    if len(selected)!=14 or len({r['candidate'] for r in selected})!=14:raise ValueError('whole14_required')
    result=dict(captured_at=datetime.now(timezone.utc).isoformat(),unsigned_quote_requests=2,
        signed_requests=0,financial_writes=0,runtime_changes=0,attempts=[],quotes=[],
        legacy_stop_causality='NOT_ESTABLISHED_NO_ARCHIVED_REST_TRANSACTION_TIME')
    files=('execution_layer_v4/successor_demo_gateway_v2.py','execution_layer_v4/src/successor_demo_quotes_v2.py',
           'research_lab/cpc_successor_v1/entry_window_v2.py','execution_layer_v4/config/successor_demo_activation_v2.json',
           'execution_layer_v4/config/settings.json')
    result['live_sha256']={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in files}
    path=ROOT/'execution_layer_v4/runtime/successor_attempts_v2.sqlite3'
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        for row in selected:
            found=db.execute('SELECT payload FROM attempts WHERE candidate=?',(row['candidate'],)).fetchone()
            if found is None:
                result['attempts'].append(dict(candidate=row['candidate'],outcome=row['outcome'],status='MISSING'));continue
            if len(found[0].encode())>65536:raise ValueError('attempt_bound')
            attempt=json.loads(found[0])
            result['attempts'].append(dict(candidate=row['candidate'],symbol=row['symbol'],outcome=row['outcome'],
                status=attempt.get('status'),quote=attempt.get('preparation_trace',{}).get('quote')))
        db.rollback()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for symbol in ('BTCUSDT','ZILUSDT'):
        started=int(time.time()*1000)
        item=dict(symbol=symbol,http_started_at_ms=started)
        try:
            request=urllib.request.Request('https://demo-fapi.binance.com/fapi/v1/ticker/bookTicker?symbol='+symbol,
                                          headers={'User-Agent':'successor-read-only-quote-clock-audit/1'})
            with opener.open(request,timeout=10) as response:
                body=response.read(65537)
                if len(body)>65536:raise ValueError('quote_response_bound')
                item.update(http_status=response.status,date_header=response.headers.get('Date'),raw_payload=json.loads(body))
            received=int(time.time()*1000);stamp=item['raw_payload'].get('time')
            item.update(received_at_ms=received,transaction_at_ms=stamp,
                observed_age_by_legacy_http_clock_ms=received-started,
                exchange_transaction_age_ms=received-stamp if type(stamp)is int else None)
        except Exception as exc:
            item.update(received_at_ms=int(time.time()*1000),error_type=type(exc).__name__)
        result['quotes'].append(item)
    result['attempt_transports']=dict(Counter((a.get('quote') or {}).get('transport','UNKNOWN') for a in result['attempts']))
    with args.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,sort_keys=True,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k!='attempts'},sort_keys=True))


if __name__=='__main__':main()

"""Cold causal raw-hour arrival join; presence is NOT full canonical readiness.

Reads the complete frozen first-hour index and existing shared read cache only.
No exchange calls, repair, Collector write, context bypass or live configuration.
"""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')
HOUR=3600000


def classify(wait_context,recorded_at,earliest_receipt):
    if earliest_receipt is None:return 'RAW_LATEST_HOUR_NOT_IN_CURRENT_CACHE'
    if earliest_receipt>recorded_at:
        return 'WAIT_CONTEXT_RAW_HOUR_ARRIVED_LATER' if wait_context else 'NONWAIT_RAW_HOUR_ARRIVED_LATER_REQUIRES_INVESTIGATION'
    return 'WAIT_CONTEXT_RAW_HOUR_PRESENT_FULL_READINESS_UNKNOWN' if wait_context else 'NONWAIT_RAW_HOUR_PRESENT'


def file_sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024**2),b''):digest.update(block)
    return digest.hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists() or a.output.resolve().parent!=STAGE:raise ValueError('new_stage_output')
    manifest_raw=(STAGE/'successor_first_reload_hour_index_20261015_v1.json').read_bytes()
    manifest=json.loads(manifest_raw);database=Path(manifest['database'])
    if database.resolve().parent!=STAGE or file_sha(database)!=manifest['database_sha256']:
        raise ValueError('cold_index_hash')
    if manifest['expected_pairs']!=6264 or manifest['missing_patterns']:raise ValueError('whole_hour_index')
    with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        events=[json.loads(r[0]) for r in db.execute('SELECT payload FROM patterns ORDER BY close_time,symbol LIMIT 6265')]
    if len(events)!=6264:raise ValueError('whole_hour_patterns')
    cache=ROOT/'data_lake/cache/shared_public_market.sqlite'
    refs={};rows=[];classes=Counter();next_status=Counter()
    with sqlite3.connect(cache.as_uri()+'?mode=ro',uri=True,timeout=5) as db:
        db.execute('PRAGMA query_only=ON');db.execute('PRAGMA cache_size=-8192');db.execute('BEGIN')
        for event in events:
            symbol=event['symbol'];decision=(event['close_time']//HOUR)*HOUR-1;key=(symbol,decision)
            if key not in refs:
                values=list(db.execute("SELECT ref,payload FROM observations WHERE kind='klines' AND symbol=? AND event=? ORDER BY ref LIMIT 129",key))
                if len(values)>128:raise ValueError('raw_variant_bound')
                observed=[];invalid=0
                for ref,payload in values:
                    raw=json.loads(payload)
                    if (raw.get('symbol')!=symbol or raw.get('close_time')!=decision or raw.get('closed') is not True
                            or raw.get('timeframe')!='1h' or raw.get('market_environment')!='binance_usdm_public'
                            or type(raw.get('received_at_ms')) is not int
                            or type(raw.get('requested_at_ms')) is not int
                            or not decision<raw['requested_at_ms']<=raw['received_at_ms']):
                        invalid+=1;continue
                    observed.append(dict(ref=ref,received_at_ms=raw['received_at_ms'],
                        requested_at_ms=raw['requested_at_ms'],payload_sha256=hashlib.sha256(payload.encode()).hexdigest()))
                refs[key]=dict(symbol=symbol,decision_time=decision,observations=observed,
                    invalid_identity_rows=invalid,earliest_received_at_ms=min((r['received_at_ms'] for r in observed),default=None))
            raw=refs[key];results=event['results']
            waits=any(results.get(side,{}).get('status')=='WAIT_CONTEXT' for side in ('long','short'))
            label=classify(waits,event['recorded_at_ms'],raw['earliest_received_at_ms']);classes[label]+=1
            row=dict(symbol=symbol,close_time=event['close_time'],recorded_at_ms=event['recorded_at_ms'],
                decision_time=decision,wait_context=waits,raw_latest_hour_class=label,
                earliest_raw_received_at_ms=raw['earliest_received_at_ms'],
                original_statuses={side:results.get(side,{}).get('status') for side in ('long','short')})
            if waits:
                later=[e for e in events if e['symbol']==symbol and e['close_time']>event['close_time']
                    and (e['close_time']//HOUR)*HOUR-1==decision
                    and all(e['results'].get(side,{}).get('status')!='WAIT_CONTEXT' for side in ('long','short'))]
                next_event=min(later,key=lambda e:e['close_time']) if later else None
                row['next_same_hour_nonwait_close']=next_event['close_time'] if next_event else None
                row['next_same_hour_long_status']=next_event['results'].get('long',{}).get('status') if next_event else None
                next_status[row['next_same_hour_long_status'] or 'NOT_OBSERVED_IN_FROZEN_HOUR']+=1
            rows.append(row)
        db.rollback()
    out=dict(captured_at=datetime.now(timezone.utc).isoformat(),rows=rows,raw_hour_keys=list(refs.values()),
        classifications=dict(classes),next_same_hour_long_status_after_wait=dict(next_status),
        native_pattern_count=len(events),unique_raw_hour_keys=len(refs),
        input_index_manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
        index_database_sha256=manifest['database_sha256'],
        full_canonical_history_readiness_proved=False,missing_context_cause_inferred_from_presence=False,
        current_cache_is_historical_availability_archive=False,
        exchange_requests=0,financial_writes=0,runtime_writes=0,runtime_authority='NONE')
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k not in ('rows','raw_hour_keys')}))


if __name__=='__main__':main()

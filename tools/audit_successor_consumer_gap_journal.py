"""Read-only indexed lookup of the original96 published/unreserved candidates."""
import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import time

PUBLICATION_SHA='4e4981d264f25fc565cb90a65457d2a8319d55df8822a71a9c7104ad5807df71'
GEOMETRY_SHA='e01128f882e22526a91a42562bb727993584c06a4f038fb028e5b357ce75313b'


def capture(root, source):
    targets=[r for r in source['rows'] if r['public_pass'] and r['owner_quality']=='NO_DURABLE_RESERVATION_OBSERVED']
    ids=[r['candidate'] for r in targets]
    if len(ids)!=96 or len(set(ids))!=96:raise ValueError('original96_scope_required')
    marks=','.join('?' for _ in ids)
    attempt_path=root/'execution_layer_v4/runtime/successor_attempts_v2.sqlite3'
    owner_path=root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with closing(sqlite3.connect(attempt_path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        columns=[r[1] for r in db.execute('PRAGMA table_info(attempts)')]
        if columns!=['candidate','finished','payload']:raise ValueError('attempt_schema_changed')
        extent=db.execute('SELECT COUNT(*),MIN(finished),MAX(finished) FROM attempts').fetchone()
        attempts=[]
        for cid,finished,payload in db.execute('SELECT candidate,finished,payload FROM attempts WHERE candidate IN ('+marks+')',ids):
            if len(payload.encode())>65536:raise ValueError('attempt_payload_bound')
            attempts.append(dict(candidate=cid,finished=finished,payload=json.loads(payload)))
        db.rollback()
    with closing(sqlite3.connect(owner_path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        owners=[]
        for cid,plan_hash,symbol,state,expires,payload in db.execute(
                'SELECT candidate,plan_hash,symbol,state,expires,payload FROM reservations WHERE candidate IN ('+marks+')',ids):
            if len(payload.encode())>262144:raise ValueError('owner_payload_bound')
            owners.append(dict(candidate=cid,plan_hash=plan_hash,symbol=symbol,state=state,expires=expires,payload=json.loads(payload)))
        db.rollback()
    return dict(captured_at_ms=int(time.time()*1000),snapshot_role='CURRENT_INDEXED_LOOKUP_NOT_HISTORICAL_COVERAGE_GUARANTEE',
                attempts=attempts,owners=owners,
                journal_extent=dict(count=extent[0],first_finished=extent[1],last_finished=extent[2]),
                attempt_database=str(attempt_path),owner_database=str(owner_path),
                financial_writes=0,market_requests=0)


def analyze(source,snapshot):
    targets=[r for r in source['rows'] if r['public_pass'] and r['owner_quality']=='NO_DURABLE_RESERVATION_OBSERVED']
    attempts={r['candidate']:r for r in snapshot['attempts']};owners={r['candidate']:r for r in snapshot['owners']}
    if len(attempts)!=len(snapshot['attempts']) or len(owners)!=len(snapshot['owners']):raise ValueError('snapshot_duplicates')
    rows=[]
    for source_row in targets:
        cid=source_row['candidate'];attempt=attempts.get(cid);owner=owners.get(cid)
        publications=[e['event'] for e in source_row['evidence'] if e['event']['kind']=='SIGNAL_PLAN_PUBLICATION']
        if not publications:raise ValueError('original_publication_missing')
        first=min(e['published_at_ms'] for e in publications)
        row=dict(candidate=cid,symbol=source_row['symbol'],side=source_row['side'],
                 original_publication_at=first,current_owner_state=owner['state'] if owner else None,
                 attempt_evidence='NO_MATCHED_DURABLE_ATTEMPT_OBSERVED',historical_reason='UNKNOWN',
                 recorded_status=None, full_archived_plan_hash_independently_verified=False,
                 absence_not_proof_of_no_consumer_read=True)
        if attempt:
            payload=attempt['payload']
            if (payload['candidate_id'],payload['symbol'],payload['finished_at_ms'])!=(cid,source_row['symbol'],attempt['finished']):
                raise ValueError('attempt_identity_mismatch')
            if attempt['finished']<first:raise ValueError('attempt_precedes_original_publication')
            if owner and payload.get('plan_hash')!=owner['plan_hash']:raise ValueError('attempt_owner_plan_mismatch')
            row.update(attempt_evidence='EXACT_CANDIDATE_ATTEMPT_RECORDED',
                       historical_reason=payload.get('reason') or 'NO_REASON_FIELD',attempt=payload,
                       recorded_status=payload['status'],
                       finished_before_original_expiry=attempt['finished']<=payload['original_expires_at_ms'],
                       finished_after_publication_ms=attempt['finished']-first,
                       absence_not_proof_of_no_consumer_read=False)
        rows.append(row)
    groups=Counter((r['attempt_evidence'],r['recorded_status'] or 'NONE',r['historical_reason'],r['current_owner_state'] or 'NONE') for r in rows)
    return dict(rows=rows,groups=[dict(attempt_evidence=k[0],status=k[1],reason=k[2],current_owner_state=k[3],count=v)
        for k,v in sorted(groups.items())], original_scope=len(targets),
        matched_attempts=len(attempts),matched_current_owners=len(owners),
        missing_attempt_does_not_infer_rejection=True,financial_writes=0,market_requests=0,economic_cure_demonstrated=False)


def join_price_diagnostic(result,geometry):
    lookup={r['candidate']:r for r in geometry['rows']}
    if len(lookup)!=len(geometry['rows']):raise ValueError('geometry_duplicate_candidate')
    groups={}
    paths=[]
    for row in result['rows']:
        original=lookup[row['candidate']]
        if (original['symbol'],original['side'])!=(row['symbol'],row['side']):
            raise ValueError('original_geometry_owner_mismatch')
        key=(row['recorded_status'] or 'NO_MATCHED_ATTEMPT',row['historical_reason'],row['side'])
        groups.setdefault(key,Counter())[original['path']['state']]+=1
        paths.append(dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],
                          route=original['route'],path=original['path']))
    result['price_diagnostic']=dict(rows=paths,groups=[dict(status=k[0],reason=k[1],side=k[2],states=dict(v))
        for k,v in sorted(groups.items())],
        scope='ORIGINAL_PUBLIC_120MIN_BARRIER_TOUCH_NOT_DEMO_FILL_OR_CASH',
        future_price_not_used_to_infer_historical_rejection_reason=True,
        omitted_candidate_profitability_established=False)
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--snapshot',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--capture-root',type=Path);parser.add_argument('--geometry',type=Path);args=parser.parse_args()
    raw=args.source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PUBLICATION_SHA:raise ValueError('frozen_publication_pin')
    source=json.loads(raw)
    if args.capture_root:
        snapshot=capture(args.capture_root,source)
        with args.snapshot.open('x',encoding='utf-8',newline='\n') as out:json.dump(snapshot,out,sort_keys=True,indent=2)
    else:snapshot=json.loads(args.snapshot.read_bytes())
    result=analyze(source,snapshot);result.update(source_sha256=PUBLICATION_SHA,
        snapshot_sha256=hashlib.sha256(args.snapshot.read_bytes()).hexdigest(),journal_extent=snapshot['journal_extent'])
    if args.geometry:
        geometry_raw=args.geometry.read_bytes()
        if hashlib.sha256(geometry_raw).hexdigest()!=GEOMETRY_SHA:raise ValueError('original_geometry_pin')
        geometry=json.loads(geometry_raw)
        if geometry['inventory_sha256']!=source['parents']['inventory']:raise ValueError('geometry_inventory_parent')
        result=join_price_diagnostic(result,geometry);result['geometry_sha256']=GEOMETRY_SHA
    with args.output.open('x',encoding='utf-8',newline='\n') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','price_diagnostic')}))


if __name__=='__main__':main()

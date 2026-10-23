"""Cold, reusable public-source/receipt index over already pinned audit spans.

No live cache, no service, no exchange calls. Stores bounded rows on disk rather
than materializing the historical audit stream in process memory.
"""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record,canonical,MAX_ROW,endpoints


PARENTS={
    'joint43':('successor_joint_original_sources_20261014_v1.json',
        '6cdcecf9ab700f3f23d1069a6e354619c6f2e5325786c9dc0efc4121fe35ee4c'),
    'post_reload5':('successor_post_reload_sources_20261014_v1.json',
        'cbe3e03dca342b1723bfb2b1f772e413a2e04a37fa8be49e95787989aff25433')}


def verify_span_digest(span,digest):
    """Old spans must match pinned full hashes; new captures do not invent one."""
    if 'scanned_sha256' in span:
        if digest!=span['scanned_sha256']:raise ValueError('pinned_span_changed')
        return 'MATCHED_PREVIOUS_FULL_HASH'
    return 'FULL_HASH_CAPTURED_NOW_ENDPOINTS_MATCHED_PREVIOUS_LOCATOR'


def first_reload_hour_clocks(started_at):
    """Deployment anchored, not chosen from individual trade outcomes."""
    start=int(datetime.fromisoformat(started_at).timestamp()*1000)
    first=(start//300000+1)*300000-1
    if first<=start:first+=300000
    clocks=list(range(first,start+3600000+1,300000))
    if len(clocks)!=12:raise ValueError('one_hour_twelve_closes')
    return clocks


def add_pattern(db,event,pointer):
    payload={k:event[k] for k in ('symbol','close_time','recorded_at_ms','results','market_admission',
        'membership_sha256','entry_policy_sha256')}
    values=(event['symbol'],event['close_time'],event['recorded_at_ms'],json.dumps(payload,sort_keys=True),json.dumps(pointer,sort_keys=True))
    db.execute('INSERT INTO patterns VALUES(?,?,?,?,?)',values)


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--parent-cohort',choices=tuple(PARENTS),default='joint43')
    p.add_argument('--first-reload-hour',action='store_true');args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    database=args.output.with_suffix('.sqlite3')
    if database.exists():raise ValueError('new_database_required')
    parent_name,parent_pin=PARENTS[args.parent_cohort]
    parent_raw=(STAGE/parent_name).read_bytes();parent=json.loads(parent_raw)
    if hashlib.sha256(parent_raw).hexdigest()!=parent_pin:raise ValueError('frozen_parent')
    clocks=sorted({r['signal']['close_time'] for r in parent['rows']})
    spans=parent['scans'];scope='CLOCKS_OF_FROZEN_'+args.parent_cohort.upper()+'_CLOSURES_NOT_OUTCOME_INDEPENDENT'
    epoch_evidence={}
    if args.first_reload_hour:
        if args.parent_cohort!='post_reload5':raise ValueError('reload_scope_parent')
        proof_raw=(STAGE/'commission_receive_window_live_proof_20261014_v2.json').read_bytes()
        if hashlib.sha256(proof_raw).hexdigest()!='1c55e950aec2240fcb4e88cec1bed94c8c53758a8ecada0c84ef065d2f111028':
            raise ValueError('read_reload_proof_pin')
        started=json.loads(proof_raw)['deployment']['feed_after']['StartedAt']
        clocks=first_reload_hour_clocks(started)
        cached_raw=(STAGE/'successor_post_reload_opportunity_index_20261015_v1.json').read_bytes()
        if hashlib.sha256(cached_raw).hexdigest()!='1bd1d8888f7800b24425251c272479b604734464c7cc3b64b3f5136604492d7f':
            raise ValueError('prior_two_clock_index_pin')
        cached=json.loads(cached_raw)
        if cached['parent_sha256']!=parent_pin or len(cached['span_evidence'])!=len(spans):raise ValueError('cached_span_parent')
        pinned={s['path']:s for s in cached['span_evidence']}
        spans=[dict(s,scanned_sha256=pinned[s['path']]['sha256']) for s in spans]
        if any(s['committed_bytes']!=pinned[s['path']]['bytes'] for s in spans):raise ValueError('cached_span_size')
        epoch_evidence=dict(started_at=started,proof_sha256=hashlib.sha256(proof_raw).hexdigest(),
            prior_index_manifest_sha256=hashlib.sha256(cached_raw).hexdigest())
        scope='FIRST_HOUR_AFTER_READ_RELOAD_POSTHOC_TIMEBOX_NOT_HELDOUT'
    membership_raw=(ROOT/'research_lab/config/cpc_successor_coverage_membership_full_universe.json').read_bytes()
    membership=json.loads(membership_raw);symbols=sorted(membership['symbols'])
    if len(symbols)!=len(set(symbols)) or len(symbols)!=522:raise ValueError('original_universe')
    if {r['original_pattern_event']['membership_sha256'] for r in parent['rows']}!={membership['membership_sha256']}:
        raise ValueError('original_membership_drift')
    needle=re.compile(b'"close_time":(?:'+b'|'.join(str(t).encode() for t in clocks)+b')[,}]')
    budget=sum(s['committed_bytes'] for s in spans)
    if budget>2*1024**3:raise ValueError('cold_span_byte_bound')
    counts=Counter();scanned=0;span_evidence=[]
    with sqlite3.connect(database) as db:
        db.execute('PRAGMA cache_size=-8192');db.execute('PRAGMA journal_mode=DELETE')
        db.executescript('''CREATE TABLE patterns(symbol TEXT,close_time INTEGER,recorded_at INTEGER,payload TEXT,pointer TEXT,PRIMARY KEY(symbol,close_time));
            CREATE TABLE receipts(symbol TEXT,close_time INTEGER,recorded_at INTEGER,record_hash TEXT,payload TEXT,pointer TEXT,PRIMARY KEY(symbol,close_time,record_hash));
            CREATE INDEX receipt_clock ON receipts(symbol,close_time);
            CREATE TABLE spans(path TEXT PRIMARY KEY,bytes INTEGER,sha256 TEXT);''')
        for span in spans:
            path=Path(span['path']).resolve();limit=span['committed_bytes'];pos=0;digest=hashlib.sha256()
            if not path.is_relative_to(ROOT/'data_lake/cpc_successor/entry_v2_coverage') or not 0<limit<=67108864:
                raise ValueError('original_span_scope')
            if 'scanned_sha256' not in span:
                observed=endpoints(path,limit)
                if any(observed[k]!=span[k] for k in observed):raise ValueError('locator_endpoint_changed')
            with path.open('rb') as stream:
                while pos<limit:
                    offset=pos;line=stream.readline(min(MAX_ROW+1,limit-pos));pos+=len(line);digest.update(line)
                    if not line.endswith(b'\n') or len(line)>MAX_ROW:raise ValueError('complete_row_bound')
                    pattern=b'"kind":"PATTERN_EVALUATION"' in line and needle.search(line)
                    receipt=b'"kind":"LIVE_CLOSED_RECEIPT"' in line
                    if not pattern and not receipt:continue
                    event,claimed=record(line);pointer=dict(path=str(path),offset=offset,bytes=len(line),record_sha256=claimed)
                    if event['membership_sha256']!=membership['membership_sha256']:raise ValueError('span_membership_drift')
                    if pattern:
                        if event['close_time'] not in clocks:continue
                        if event['symbol'] not in symbols:raise ValueError('universe_symbol')
                        add_pattern(db,event,pointer);counts['patterns']+=1
                    else:
                        r=event['receipt']
                        if r['symbol'] not in symbols:raise ValueError('receipt_universe')
                        if r.get('market_environment')!='binance_usdm_public':raise ValueError('public_receipt')
                        if len(canonical(r))>16384:raise ValueError('receipt_payload_bound')
                        db.execute('INSERT INTO receipts VALUES(?,?,?,?,?,?)',(r['symbol'],r['close_time'],event['recorded_at_ms'],
                            claimed,json.dumps(r,sort_keys=True),json.dumps(pointer,sort_keys=True)))
                        counts['receipts']+=1
                    if counts['patterns']>len(symbols)*len(clocks) or counts['receipts']>150000:raise ValueError('cold_row_bound')
            quality=verify_span_digest(span,digest.hexdigest())
            span_evidence.append(dict(path=str(path),bytes=limit,sha256=digest.hexdigest(),prior_hash_quality=quality))
            db.execute('INSERT INTO spans VALUES(?,?,?)',(str(path),limit,digest.hexdigest()));db.commit();scanned+=limit
            print(json.dumps(dict(segment=str(path),scanned_bytes=scanned,counts=dict(counts))),flush=True)
        found={(s,t) for s,t in db.execute('SELECT symbol,close_time FROM patterns')}
        missing=[dict(symbol=s,close_time=t) for s in symbols for t in clocks if (s,t) not in found]
        integrity=db.execute('PRAGMA integrity_check').fetchone()[0]
    if integrity!='ok':raise ValueError('cold_index_integrity')
    out=dict(database=str(database),database_sha256=hashlib.sha256(database.read_bytes()).hexdigest(),
        database_bytes=database.stat().st_size,parent_sha256=hashlib.sha256(parent_raw).hexdigest(),
        captured_at=datetime.now(timezone.utc).isoformat(),membership=membership,membership_raw_sha256=hashlib.sha256(membership_raw).hexdigest(),
        clocks=clocks,expected_pairs=len(symbols)*len(clocks),counts=dict(counts),missing_patterns=missing,
        scanned_bytes=scanned,parent_cohort=args.parent_cohort,span_evidence=span_evidence,
        clock_selection=scope,epoch_evidence=epoch_evidence,
        all_symbols_at_selected_clocks=True,full_birth_cohort=False,full_chain_verified=False,
        absence_inferred=False,exchange_requests=0,financial_writes=0,runtime_authority='NONE')
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k not in ('membership','missing_patterns')}))


if __name__=='__main__':main()

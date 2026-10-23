"""Cold BTC/ETH OI locator/read model; shared raw logs remain authoritative."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import statistics
import time

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/liquidation_forward_readiness_20261016')
TARGETS=('BTCUSDT','ETHUSDT');HOUR=3600000


def causal_profile(rows,decisions):
    ordered=sorted(rows,key=lambda row:(row[1],row[0]));index=0;known={};latest=None;counts=Counter()
    for at in decisions:
        while index<len(ordered) and ordered[index][1]<=at:
            event,receipt,value=ordered[index]
            if event<=at:
                known[event]=(receipt,value);latest=event if latest is None else max(latest,event)
            index+=1
        counts['decisions']+=1
        if latest is None:counts['no_known_observation']+=1;continue
        counts['known_observation']+=1;age=at-latest
        for minutes in [5,10,30]:counts['age_le_'+str(minutes)+'m']+=age<=minutes*60000
        prior=known.get(latest-HOUR)
        if prior is not None:
            counts['exact_1h_pair_known']+=1
            counts['exact_1h_positive_pair_age_le30m']+=age<=1800000 and known[latest][1]>0 and prior[1]>0
    return dict(counts)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--coverage-readiness',type=Path,required=True)
    parser.add_argument('--database',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.database.resolve().parent!=STAGE or args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('cold_paths_only')
    os.nice(15)
    import fcntl
    lock=args.database.with_suffix('.lock').open('a+b');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    coverage=json.loads(args.coverage_readiness.read_bytes());cutoff=coverage['cutoff_utc'][:10]
    source=ROOT/'data_lake/market_state/binance_usdm/open_interest_5m'
    paths=[p for p in sorted(source.glob('date=*/observations.jsonl')) if p.parent.name[5:]<cutoff]
    if sum(p.stat().st_size for p in paths)>6*1024**3:raise ValueError('bounded_cold_scan_6GiB')
    db=sqlite3.connect(args.database)
    db.execute('PRAGMA cache_size=-8192')
    db.executescript('''CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
     CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY,bytes INTEGER,mtime_ns INTEGER,sha256 TEXT,target_rows INTEGER);
     CREATE TABLE IF NOT EXISTS locators(path TEXT,byte_offset INTEGER,byte_length INTEGER,symbol TEXT,
      period_end_ms INTEGER,received_at_ms INTEGER,requested_at_ms INTEGER,oi_value REAL,record_sha256 TEXT,
      valid INTEGER,reason TEXT,PRIMARY KEY(path,byte_offset));
     CREATE INDEX IF NOT EXISTS target_receipt ON locators(symbol,valid,received_at_ms,period_end_ms);''')
    identity=json.dumps(dict(implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
       cutoff=cutoff,targets=TARGETS),sort_keys=True)
    prior=db.execute("SELECT value FROM meta WHERE key='identity'").fetchone()
    if prior and prior[0]!=identity:raise ValueError('resume_identity')
    db.execute("INSERT OR IGNORE INTO meta VALUES('identity',?)",(identity,));db.commit()
    total_read=0;started=time.monotonic();next_pace=2*1024**2;indexed_files=0
    try:
        for p in paths:
            rel=str(p.relative_to(ROOT));stat=p.stat()
            prior=db.execute('SELECT bytes,mtime_ns FROM files WHERE path=?',(rel,)).fetchone()
            if prior:
                if prior!=(stat.st_size,stat.st_mtime_ns):raise ValueError('indexed_closed_file_changed:'+rel)
                continue
            digest=hashlib.sha256();target_rows=0
            db.execute('BEGIN')
            try:
                with p.open('rb',buffering=4*1024**2) as stream:
                    while True:
                        offset=stream.tell();raw=stream.readline(128*1024+1)
                        if not raw:break
                        if len(raw)>128*1024 or not raw.endswith(b'\n'):raise ValueError('bounded_complete_oi_record')
                        digest.update(raw);total_read+=len(raw)
                        if b'BTCUSDT' in raw or b'ETHUSDT' in raw:
                            row=json.loads(raw)
                            if row.get('symbol') in TARGETS:
                                body={k:v for k,v in row.items() if k!='record_sha256'}
                                actual=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
                                if actual!=row.get('record_sha256'):raise ValueError('target_record_hash')
                                event=row['period_end_ms'];receipt=row['received_at_ms'];request=row['requested_at_ms']
                                value=float(row['sum_open_interest_value']);reason='OK'
                                if row.get('schema_version')!='BinanceUsdmOpenInterest5mV1' or row.get('period')!='5m':reason='SCHEMA'
                                elif row.get('endpoint')!='https://fapi.binance.com/futures/data/openInterestHist':reason='ENDPOINT'
                                elif row.get('market_environment') not in (None,'binance_usdm_public'):reason='ENVIRONMENT'
                                elif any(type(n) is not int for n in [event,receipt,request]) or not 0<=event<=request<=receipt or event%300000:reason='TIMING'
                                elif not math.isfinite(value) or value<0:reason='VALUE'
                                if datetime.fromtimestamp(receipt/1000,timezone.utc).strftime('%Y-%m-%d')!=p.parent.name[5:]:raise ValueError('receipt_partition_identity')
                                db.execute('INSERT INTO locators VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                                  (rel,offset,len(raw),row['symbol'],event,receipt,request,value,actual,int(reason=='OK'),reason))
                                target_rows+=1
                        if total_read>=next_pace:
                            delay=total_read/(16*1024**2)-(time.monotonic()-started)
                            if delay>0:time.sleep(min(delay,.25))
                            next_pace=total_read+2*1024**2
                if (p.stat().st_size,p.stat().st_mtime_ns)!=(stat.st_size,stat.st_mtime_ns):raise ValueError('closed_partition_changed')
                db.execute('INSERT INTO files VALUES(?,?,?,?,?)',(rel,stat.st_size,stat.st_mtime_ns,digest.hexdigest(),target_rows));db.commit()
            except Exception:db.rollback();raise
            indexed_files+=1
            print(json.dumps(dict(committed_files=db.execute('SELECT count(*) FROM files').fetchone()[0],
               total_files=len(paths),bytes_read_this_run=total_read,target_rows=db.execute('SELECT count(*) FROM locators').fetchone()[0])),flush=True)
        days=coverage['days'];decisions=[]
        for day in days:
            start=int(datetime.fromisoformat(day['date_utc']+'T00:00:00+00:00').timestamp()*1000)
            decisions.extend(range(start+900000,start+86400001,900000))
        profiles={}
        for symbol in TARGETS:
            rows=db.execute('SELECT period_end_ms,received_at_ms,oi_value FROM locators WHERE symbol=? AND valid=1',(symbol,)).fetchall()
            lags=sorted(receipt-event for event,receipt,_ in rows)
            profiles[symbol]=dict(records=len(rows),unique_periods=len({r[0] for r in rows}),
                receipt_lag_median_ms=statistics.median(lags) if lags else None,
                receipt_lag_p95_ms=lags[min(len(lags)-1,int(.95*len(lags)))] if lags else None,
                receipt_lag_over_30m=sum(l>1800000 for l in lags),
                all_calendar=causal_profile(rows,decisions),first30_calendar_days=causal_profile(rows,decisions[:30*96]),
                subsequent_calendar_days=causal_profile(rows,decisions[30*96:]))
        inventory=[dict(path=p,bytes=n,mtime_ns=m,sha256=h,target_rows=t) for p,n,m,h,t in db.execute('SELECT * FROM files ORDER BY path')]
        bad=dict(db.execute('SELECT reason,count(*) FROM locators WHERE valid=0 GROUP BY reason'))
        # Verify the materialized pointers against their authoritative records,
        # not just the SQLite aggregates. This reads only target bytes.
        pointer_bytes=0
        for path in paths:
            rel=str(path.relative_to(ROOT))
            with path.open('rb') as stream:
                for offset,length,expected in db.execute('SELECT byte_offset,byte_length,record_sha256 FROM locators WHERE path=? ORDER BY byte_offset',(rel,)):
                    stream.seek(offset);raw=stream.read(length);row=json.loads(raw);pointer_bytes+=length
                    if row.get('record_sha256')!=expected:raise ValueError('locator_identity')
                    body={k:v for k,v in row.items() if k!='record_sha256'}
                    if hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()!=expected:raise ValueError('locator_payload_hash')
        db.commit();db.close()
        out=dict(captured_at=datetime.now(timezone.utc).isoformat(),profiles=profiles,invalid_target_records=bad,
            files=inventory,body_bytes_read_this_run=total_read,newly_indexed_files=indexed_files,
            locator_verification_bytes=pointer_bytes,database_bytes=args.database.stat().st_size,
            database_sha256=hashlib.sha256(args.database.read_bytes()).hexdigest(),
            coverage_readiness_sha256=hashlib.sha256(args.coverage_readiness.read_bytes()).hexdigest(),
            implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            source_proof='FULL_FILE_BYTE_HASH_AND_TARGET_RECORD_HASH_ONLY',global_oi_record_chain_audited=False,
            quality_counts_are_not_joint_liquidation_eligibility=True,price_or_outcome_read=False,
            threshold_or_development_spec_frozen=False,runtime_authority='NONE',runtime_changes=0,exchange_requests=0,financial_writes=0)
        with args.output.open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
        print(json.dumps({k:v for k,v in out.items() if k!='files'}))
    finally:
        try:db.close()
        finally:lock.close()


if __name__=='__main__':main()

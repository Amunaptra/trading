"""Explicit pinned-producer adaptation of a cold read model, never raw logs."""
import argparse
from datetime import datetime,timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sqlite3
if __package__:
    from .index_liquidation_forward_oi_targets import causal_profile
else:
    from index_liquidation_forward_oi_targets import causal_profile

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/liquidation_forward_readiness_20261016')
PIN='8d4bf368245c7f4d8014c1130e9c20854446f94cf128208f9acd55e6421fb618'


def response_time_valid(event,requested,received):
    return all(type(v) is int for v in [event,requested,received]) and 0<=requested<=received and 0<=event<=received and event%300000==0


def legacy_body_matches(row,normalize):
    if row.get('endpoint') is not None:return False
    expected=normalize(row['raw_payload'],requested_at_ms=row['requested_at_ms'],received_at_ms=row['received_at_ms'])
    return expected=={k:v for k,v in row.items() if k not in ['record_sha256','previous_record_sha256']}


def main():
    parser=argparse.ArgumentParser()
    for key in ['original-database','original-summary','coverage-readiness','legacy-producer','database','output']:parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args()
    if args.database.resolve().parent!=STAGE or args.output.resolve().parent!=STAGE or args.database.exists() or args.output.exists():raise ValueError('new_cold_adapted_outputs')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    original=json.loads(args.original_summary.read_bytes());coverage=json.loads(args.coverage_readiness.read_bytes())
    if original['database_sha256']!=sha(args.original_database) or original['coverage_readiness_sha256']!=sha(args.coverage_readiness):raise ValueError('original_identity')
    if sha(args.legacy_producer)!=PIN:raise ValueError('deployed_legacy_producer_pin')
    spec=importlib.util.spec_from_file_location('legacy_oi_producer',args.legacy_producer)
    producer=importlib.util.module_from_spec(spec);spec.loader.exec_module(producer)
    if producer.OI_HISTORY_URL!='https://fapi.binance.com/futures/data/openInterestHist':raise ValueError('legacy_endpoint_constant')
    shutil.copy2(args.original_database,args.database)
    db=sqlite3.connect(args.database);adapted={};read_bytes=0
    try:
        for name in [p[0] for p in db.execute('SELECT path FROM files ORDER BY path')]:
            with (ROOT/name).open('rb') as stream:
                candidates=db.execute("SELECT byte_offset,byte_length,record_sha256,reason FROM locators WHERE path=? AND valid=0 ORDER BY byte_offset",(name,)).fetchall()
                for offset,length,expected,reason in candidates:
                    stream.seek(offset);raw=stream.read(length);read_bytes+=length;row=json.loads(raw)
                    body={k:v for k,v in row.items() if k!='record_sha256'}
                    if row['record_sha256']!=expected or hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()!=expected:raise ValueError('target_source_hash')
                    new_reason=None
                    if reason=='ENDPOINT' and legacy_body_matches(row,producer.normalize_oi_row):new_reason='OK_LEGACY_PINNED_PRODUCER'
                    elif reason=='TIMING' and response_time_valid(row['period_end_ms'],row['requested_at_ms'],row['received_at_ms']):new_reason='OK_EVENT_DURING_REQUEST'
                    if new_reason and response_time_valid(row['period_end_ms'],row['requested_at_ms'],row['received_at_ms']):
                        db.execute('UPDATE locators SET valid=1,reason=? WHERE path=? AND byte_offset=?',(new_reason,name,offset))
                        adapted[new_reason]=adapted.get(new_reason,0)+1
        db.execute("INSERT INTO meta VALUES('explicit_read_model_adaptation',?)",(json.dumps(dict(producer_sha256=PIN,original_database_sha256=sha(args.original_database)),sort_keys=True),));db.commit()
        decisions=[]
        for day in coverage['days']:
            start=int(datetime.fromisoformat(day['date_utc']+'T00:00:00+00:00').timestamp()*1000)
            decisions.extend(range(start+900000,start+86400001,900000))
        profiles={}
        for symbol in ['BTCUSDT','ETHUSDT']:
            rows=db.execute('SELECT period_end_ms,received_at_ms,oi_value FROM locators WHERE symbol=? AND valid=1',(symbol,)).fetchall()
            profiles[symbol]=dict(records=len(rows),all_calendar=causal_profile(rows,decisions),
                first30_calendar_days=causal_profile(rows,decisions[:30*96]),subsequent_calendar_days=causal_profile(rows,decisions[30*96:]))
        invalid=dict(db.execute('SELECT reason,count(*) FROM locators WHERE valid=0 GROUP BY reason'))
        db.close()
        out=dict(captured_at=datetime.now(timezone.utc).isoformat(),profiles=profiles,adapted_records=adapted,
            invalid_target_records=invalid,body_bytes_read=read_bytes,full_oi_scan_repeated=False,
            database_sha256=sha(args.database),database_bytes=args.database.stat().st_size,
            coverage_readiness_sha256=sha(args.coverage_readiness),original_summary_sha256=sha(args.original_summary),
            original_database_sha256=sha(args.original_database),legacy_producer_sha256=PIN,
            implementation_sha256=sha(Path(__file__)),original_raw_or_read_model_modified=False,
            global_oi_chain_audited=False,joint_liquidation_eligibility_evaluated=False,price_or_outcome_read=False,
            runtime_authority='NONE',runtime_changes=0,exchange_requests=0,financial_writes=0)
        with args.output.open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
        print(json.dumps(out))
    finally:db.close()


if __name__=='__main__':main()

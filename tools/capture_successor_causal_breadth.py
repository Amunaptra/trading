"""Indexed Public receipt subset for unchanged breadth at all111source cutoffs."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_opportunity_cohort import file_sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    cohort_raw=(STAGE/'successor_opportunity_cohort_20261014_v1.json').read_bytes();cohort=json.loads(cohort_raw)
    manifest=json.loads((STAGE/'successor_opportunity_index_20261014_v1.json').read_bytes());database=Path(manifest['database'])
    if database.parent!=STAGE or file_sha(database)!=manifest['database_sha256']:raise ValueError('frozen_index')
    if len(cohort['rows'])!=111 or len(cohort['symbols'])!=522:raise ValueError('whole_frozen_cohort')
    clocks=sorted({r['close_time']+offset for r in cohort['rows'] for offset in (-300000,0,300000)})
    rows=[];duplicates=0;seen={}
    with closing(sqlite3.connect(database.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('PRAGMA cache_size=-8192');db.execute('BEGIN')
        for symbol in sorted(cohort['symbols']):
            sql='SELECT close_time,recorded_at,record_hash,payload FROM receipts WHERE symbol=? AND close_time IN ('+','.join('?' for _ in clocks)+') ORDER BY close_time,record_hash'
            for close,recorded,record_hash,payload in db.execute(sql,[symbol,*clocks]):
                r=json.loads(payload)
                if r['symbol']!=symbol or r['close_time']!=close or r['market_environment']!='binance_usdm_public':raise ValueError('public_receipt_identity')
                key=(symbol,close);signature=tuple(str(r[k]) for k in ('open','high','low','close'))
                if key in seen:
                    if seen[key]!=signature:raise ValueError('breadth_price_variant_conflict')
                    duplicates+=1
                else:seen[key]=signature
                # Keep duplicate same-price observations with their separate clocks;
                # a later receipt must never hide an earlier visible observation.
                row={k:r[k] for k in ('symbol','open_time','close_time','open','high','low','close','received_at_ms','source_ref')}
                row.update(recorded_at_ms=recorded,record_sha256=record_hash);rows.append(row)
                if len(rows)>522*len(clocks)*3:raise ValueError('receipt_variant_bound')
        db.rollback()
    out=dict(rows=rows,clocks=clocks,expected_symbols=cohort['symbols'],same_price_duplicate_observations=duplicates,
        cohort_sha256=hashlib.sha256(cohort_raw).hexdigest(),index_database_sha256=manifest['database_sha256'],
        raw_audit_rescanned=False,exchange_requests=0,financial_writes=0,runtime_authority='NONE')
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps(dict(clock_count=len(clocks),receipts=len(rows),duplicates=duplicates)))


if __name__=='__main__':main()

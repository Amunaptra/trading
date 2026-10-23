"""Read frozen cold index and current read-only journals, all native entries.

Prices remain Public, owner/attempt states are captured as of NOW, not backdated.
"""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_same_clock_controls import lookup
from research_lab.cpc_successor_v1.signal_plan_v2 import candidate_identity


def file_sha(path):
    value=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024**2),b''):value.update(block)
    return value.hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--index-manifest',type=Path,default=STAGE/'successor_opportunity_index_20261014_v1.json');args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    if args.index_manifest.resolve().parent!=STAGE:raise ValueError('stage_index_manifest')
    manifest_raw=args.index_manifest.read_bytes();manifest=json.loads(manifest_raw)
    database=Path(manifest['database'])
    if database.parent!=STAGE or file_sha(database)!=manifest['database_sha256']:raise ValueError('index_pin')
    if manifest['missing_patterns']:raise ValueError('complete_selected_clock_universe_required')
    counts=Counter();reasons=Counter();rows=[]
    with closing(sqlite3.connect(database.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('PRAGMA cache_size=-8192');db.execute('BEGIN')
        for symbol,close,payload,pointer in db.execute('SELECT symbol,close_time,payload,pointer FROM patterns ORDER BY close_time,symbol'):
            event=json.loads(payload)
            for side in ('long','short'):
                native=event['results'].get(side,{})
                status=native.get('status','SOURCE_UNAVAILABLE');counts[side+':'+status]+=1
                for reason in native.get('reason_codes',[]):reasons[side+':'+status+':'+reason]+=1
                if status!='ENTRY_WINDOW_OBSERVED':continue
                if native['signal_close_time']!=close:raise ValueError('entry_not_current_close')
                raw_prices=list(db.execute('SELECT payload,recorded_at,record_hash FROM receipts WHERE symbol=? AND close_time>=? AND close_time<=? ORDER BY close_time,record_hash',
                    (symbol,close,close+86400000)))
                if len(raw_prices)>1000:raise ValueError('bounded_public_prefix')
                bars={};conflicts=[]
                for raw,recorded,record_hash in raw_prices:
                    r=json.loads(raw);t=r['close_time']
                    signature=tuple(D(str(r[k])) for k in ('open','high','low','close'))
                    if t in bars and tuple(D(str(bars[t][k])) for k in ('open','high','low','close'))!=signature:
                        conflicts.append(t)
                    elif t not in bars:bars[t]=r
                prices=[bars[t] for t in sorted(bars)]
                source_bar=bars.get(close)
                if source_bar and D(str(source_bar['close']))!=D(str(native['signal_reference'])):raise ValueError('source_receipt_price_conflict')
                rows.append(dict(candidate=candidate_identity(symbol,side,close),symbol=symbol,side=side,close_time=close,
                    native=native,pattern_pointer=json.loads(pointer),pattern_recorded_at_ms=event['recorded_at_ms'],
                    source_market_admission=event['market_admission'],public_bars=prices,
                    public_price_conflicting_clocks=sorted(set(conflicts)),source_receipt_present=source_bar is not None,
                    full_24h_public_horizon_observed=(close+86400000 in bars)))
        db.rollback()
    ids=sorted(r['candidate'] for r in rows)
    if len(ids)!=len(set(ids)) or len(ids)>2048:raise ValueError('entry_candidate_bound')
    captured_at=datetime.now(timezone.utc).isoformat()
    owners=lookup(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3','reservations',
        ['candidate','plan_hash','symbol','state','expires','payload'],ids,262144)
    attempts=lookup(ROOT/'execution_layer_v4/runtime/successor_attempts_v2.sqlite3','attempts',
        ['candidate','finished','payload'],ids,65536)
    model_path=ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json';modelraw=model_path.read_bytes()
    if len(modelraw)>16*1024**2:raise ValueError('canonical_bound')
    model=json.loads(modelraw)
    if model['parity']['ok'] is not True:raise ValueError('canonical_parity')
    selected=set(ids);cash=[r for r in model['closed_trades'] if r.get('successor_candidate_id') in selected]
    out=dict(rows=rows,owners=owners,attempts=attempts,canonical_cash=cash,captured_at=captured_at,
        canonical_updated_at=model['updated_at'],canonical_sha256=hashlib.sha256(modelraw).hexdigest(),
        index_manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),index_database_sha256=manifest['database_sha256'],
        expected_pattern_pairs=manifest['expected_pairs'],clocks=manifest['clocks'],symbols=manifest['membership']['symbols'],
        source_status_counts=dict(counts),source_reason_counts=dict(reasons),
        clock_selection=manifest['clock_selection'],full_native_entry_population_at_selected_clocks=True,
        birth_clock_selection_outcome_independent=False,journal_read_snapshots_not_atomic_across_files=True,
        exchange_requests=0,financial_writes=0,runtime_authority='NONE',actual_management_replayed=False)
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps(dict(native_entries=len(rows),owners=len(owners),attempts=len(attempts),canonical_rows=len(cash),source_counts=dict(counts))))


if __name__=='__main__':main()

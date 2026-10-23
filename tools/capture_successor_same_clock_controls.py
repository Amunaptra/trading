"""Outcome-independent four-close source cohort; cold reads only."""
from contextlib import closing
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
from research_lab.cpc_successor_v1.signal_plan_v2 import candidate_identity


def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def sha(v):return hashlib.sha256(v).hexdigest()


def lookup(path,table,columns,ids,bound):
    out=[]
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        if [r[1] for r in db.execute('PRAGMA table_info('+table+')')]!=columns:raise ValueError('schema_drift')
        for start in range(0,len(ids),250):
            batch=ids[start:start+250]
            query='SELECT '+','.join(columns)+' FROM '+table+' WHERE candidate IN ('+','.join('?' for _ in batch)+')'
            for values in db.execute(query,batch):
                row=dict(zip(columns,values))
                if len(row['payload'].encode())>bound:raise ValueError('payload_bound')
                row['payload']=json.loads(row['payload']);out.append(row)
        db.rollback()
    if len({r['candidate'] for r in out})!=len(out):raise ValueError('duplicate_database_candidate')
    return sorted(out,key=lambda r:r['candidate'])


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--eleven',action='store_true')
    parser.add_argument('--output',type=Path,default=STAGE/'successor_same_clock_controls_20261013_v1.json');args=parser.parse_args()
    target=args.output.resolve()
    if target.parent!=STAGE or target.exists():raise ValueError('new_stage_output_required')
    parent=STAGE/('successor_eleven_sources_20261013_v1.json' if args.eleven else 'successor_short_cluster_sources_20261013_v1.json')
    raw=parent.read_bytes()
    expected_pin='6be0aba413e3b8a3ba02476c97d690e74e09246705ffd2aee0c10b9e87b343fb' if args.eleven else '826de9c9dc51e2ec71f9fd44b72ce816c621c7983c9c12d6dc227777caaf3996'
    if sha(raw)!=expected_pin:raise ValueError('parent_pin')
    source=json.loads(raw)
    # All symbols observed in the frozen receipt window, not selected stops.
    membership_proof=None
    if args.eleven:
        activation=json.loads((ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json').read_bytes())
        manifest_path=(ROOT/activation['membership_path']).resolve()
        if not manifest_path.is_relative_to(ROOT/'research_lab/config'):raise ValueError('membership_scope')
        manifest_raw=manifest_path.read_bytes()
        if len(manifest_raw)>2*1024**2:raise ValueError('manifest_bound')
        manifest=json.loads(manifest_raw)
        original_versions={r['original_pattern_event']['membership_sha256'] for r in source['rows']}
        if original_versions!={manifest['membership_sha256']} or activation['membership_sha256']!=manifest['membership_sha256']:
            raise ValueError('original_membership_not_current_manifest')
        symbols=sorted(set(manifest['symbols']))
        if len(symbols)!=len(manifest['symbols']) or not 1<=len(symbols)<=1024:raise ValueError('membership_symbol_bound')
        clocks=source['source_clocks']
        if len(clocks)!=6 or clocks!=sorted(set(clocks)):raise ValueError('six_clock_scope')
        membership_proof=dict(path=str(manifest_path),raw_sha256=sha(manifest_raw),membership_sha256=manifest['membership_sha256'],
            symbol_origin='ORIGINAL_MATCHED_MEMBERSHIP_NOT_SELECTED_CLOSURE_SYMBOLS')
    else:
        symbols=sorted({r['receipt']['symbol'] for r in source['receipts']})
        clocks=list(range(1791889499999,1791890399999+1,300000))
    ids=sorted(candidate_identity(s,side,t) for s in symbols for t in clocks for side in ('long','short'))
    expected={(s,t) for s in symbols for t in clocks}
    owners=lookup(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3','reservations',
        ['candidate','plan_hash','symbol','state','expires','payload'],ids,262144)
    attempts=lookup(ROOT/'execution_layer_v4/runtime/successor_attempts_v2.sqlite3','attempts',
        ['candidate','finished','payload'],ids,65536)
    model_path=ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json'
    modelraw=model_path.read_bytes()
    if len(modelraw)>16*1024**2:raise ValueError('canonical_bound')
    model=json.loads(modelraw)
    if model['parity']['ok'] is not True:raise ValueError('canonical_parity')
    selected_cash=[r for r in model['closed_trades'] if r.get('successor_candidate_id') in set(ids)]
    lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage';patterns={};scanned=0;spans=[]
    for span in source['scanned_segments']:
        path=Path(span['path']).resolve();limit=span['committed_bytes']
        if not path.is_relative_to(lake.resolve()) or not 0<limit<=67108864 or scanned+limit>384*1024**2:raise ValueError('cold_span_bound')
        pos=0;digest=hashlib.sha256()
        with path.open('rb') as f:
            while pos<limit:
                offset=pos;line=f.readline(min(1000001,limit-pos));pos+=len(line);digest.update(line)
                if len(line)>1000000 or not line.endswith(b'\n'):raise ValueError('committed_row_bound')
                if b'"kind":"PATTERN_EVALUATION"' not in line:continue
                event=json.loads(line)
                key=(event['symbol'],event['close_time'])
                if key not in expected:continue
                rhash=event.pop('record_sha256')
                if sha(canonical(event))!=rhash:raise ValueError('selected_pattern_hash')
                if key in patterns:raise ValueError('duplicate_original_pattern')
                results=event['results']
                retain=any(results.get(side,{}).get('status')=='ENTRY_WINDOW_OBSERVED' for side in ('long','short'))
                patterns[key]=dict(symbol=key[0],close_time=key[1],results=results,
                    membership_sha256=event['membership_sha256'],entry_policy_sha256=event['entry_policy_sha256'],
                    recorded_at_ms=event['recorded_at_ms'],evaluated_at_ms=event['evaluated_at_ms'],
                    pointer=dict(path=str(path),offset=offset,bytes=len(line),record_sha256=rhash),
                    original_input_archive=event.get('aggressor_flow_evidence') if retain else None)
        if 'sha256' in span and digest.hexdigest()!=span['sha256']:raise ValueError('captured_span_changed')
        # New eleven-parent retained endpoints/pointers, not whole-span digests.
        # Record THIS scan digest without asserting an earlier full-span match.
        scanned+=limit;spans.append(dict(span,current_scan_sha256=digest.hexdigest(),parent_span_hash_matched='sha256' in span))
        print(json.dumps(dict(segment=path.name,patterns=len(patterns),owners=len(owners),attempts=len(attempts))),flush=True)
    missing=[dict(symbol=s,close_time=t) for s,t in sorted(expected-set(patterns))]
    out=dict(schema_version='SuccessorOutcomeIndependentSameClockControlsV1',captured_at=datetime.now(timezone.utc).isoformat(),
        parent_sha256=sha(raw),clocks=clocks,observed_receipt_symbols=symbols,expected_pairs=len(expected),
        patterns=[patterns[k] for k in sorted(patterns)],missing_patterns=missing,
        owners=owners,attempts=attempts,canonical_cash=selected_cash,canonical_sha256=sha(modelraw),canonical_parity=model['parity'],
        lookup_identity_count=len(ids),scanned_bytes=scanned,spans=spans,
        prospective_selection=False,selection_used_outcome=False,global_asof_universe_reconstructed=False,
        clock_selection_used_closure_outcome=args.eleven,within_clock_arm_selection_used_outcome=False,
        original_membership_proof=membership_proof,
        journal_historical_completeness_guaranteed=False,absence_inferred=False,full_chain_verified=False,
        financial_writes=0,request_count=0,runtime_authority='NONE')
    with target.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps(dict(patterns=len(patterns),missing=len(missing),owners=len(owners),attempts=len(attempts),closed_rows=len(selected_cash))))


if __name__=='__main__':main()

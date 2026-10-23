"""Price paths for reconstructed WAIT_CONTEXT arms; NOT proved lost orders.

Original evaluation cutoffs and unchanged source rules are preserved. Current
cache reconstruction is not proof the old live cache contained those rows.
"""
import argparse
from collections import Counter,defaultdict
from decimal import Decimal as D
import hashlib,json
from pathlib import Path
import sqlite3
from tools.analyze_successor_signal_price_paths import path
from tools.analyze_successor_bracket_bounds import bounds


def future_path(db,row,native,side):
    clock=row['close_time'];observations=list(db.execute(
        'SELECT payload FROM receipts WHERE symbol=? AND close_time>=? AND close_time<=? ORDER BY close_time,record_hash LIMIT 1001',
        (row['symbol'],clock,clock+86400000)))
    if len(observations)>1000:raise ValueError('bounded_public_path')
    bars={};conflicts=[]
    for (payload,) in observations:
        bar=json.loads(payload);t=bar['close_time'];signature=tuple(D(str(bar[k])) for k in ('open','high','low','close'))
        if t in bars and signature!=tuple(D(str(bars[t][k])) for k in ('open','high','low','close')):conflicts.append(t)
        elif t not in bars:bars[t]=bar
    if clock not in bars:return dict(status='SOURCE_RECEIPT_NOT_IN_PINNED_PREFIX')
    if conflicts:return dict(status='PUBLIC_PRICE_VARIANT_CONFLICT')
    if D(str(bars[clock]['close']))!=D(str(native['signal_reference'])):raise ValueError('original_source_price')
    proposal=dict(entry_reference=str(native['signal_reference']),risk_distance=str(native['risk_distance']),
        stop_price=str(native['stop_price']),target_price=str(native['target_price']),original_close_time=clock)
    try:return path(proposal,list(bars.values()),side)
    except ValueError as exc:
        if str(exc)!='future_price_path_gap':raise
        return dict(status='PUBLIC_PREFIX_GAP_UNKNOWN_FIRST_CONTACT')


def analyze(replay,db,actual):
    if len(replay['rows'])!=416 or replay['selection']!='ALL_FROZEN_416_WAIT_CONTEXT_EVENTS':raise ValueError('all_wait_context_required')
    actual_keys={(r['symbol'],r['side'],r['close_time']) for r in actual['rows']}
    seen=set();rows=[];statuses=Counter();groups=defaultdict(list)
    for r in replay['rows']:
        key=(r['symbol'],r['close_time'])
        if key in seen:raise ValueError('duplicate_original_work')
        seen.add(key)
        if not r['context_rebuilt']:continue
        for side,native in r.get('counterfactual_patterns',{}).items():
            statuses[side+':'+native['status']]+=1
            if native['status']!='ENTRY_WINDOW_OBSERVED':continue
            if (r['symbol'],side,r['close_time']) in actual_keys:raise ValueError('not_additional_to_actual_source')
            if native['signal_close_time']!=r['close_time']:raise ValueError('not_current_original_close')
            diagnostic=future_path(db,r,native,side)
            row=dict(symbol=r['symbol'],side=side,close_time=r['close_time'],
                original_evaluated_at_ms=r['evaluated_at_ms'],original_status='WAIT_CONTEXT',
                counterfactual_native=native,source_price_diagnostic=diagnostic,
                fixed_bracket_trigger_arithmetic=bounds(native,side,diagnostic['status']))
            rows.append(row)
            for k in ('ALL',side):groups[k].append(row)
    summaries={k:dict(count=len(v),source_clocks=len({r['close_time'] for r in v}),
        public_paths=dict(Counter(r['source_price_diagnostic']['status'] for r in v)),
        ideal_fixed_bracket_component_sums={f:str(sum((D(r['fixed_bracket_trigger_arithmetic'][f]) for r in v),D(0)))
            for f in ('lower_trigger_r','upper_trigger_r','lower_100_notional_quote_arithmetic','upper_100_notional_quote_arithmetic')})
        for k,v in sorted(groups.items())}
    return dict(rows=rows,groups=summaries,reconstructed_statuses=dict(statuses),
        original_wait_events=len(replay['rows']),context_rebuilt=sum(r['context_rebuilt'] for r in replay['rows']),
        economic_cure=False,original_cache_readiness_proved=False,lost_executions_proved=False,
        hypothetical_entry_count_not_fills=len(rows),market_cost_or_capacity_joined=False,
        exchange_requests=0,financial_writes=0,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    for k in ('replay','index-manifest','actual-cohort','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('replay','index_manifest','actual_cohort')}
    index=json.loads(raw['index_manifest']);database=Path(index['database'])
    if hashlib.sha256(database.read_bytes()).hexdigest()!=index['database_sha256']:raise ValueError('cold_index_hash')
    with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        out=analyze(json.loads(raw['replay']),db,json.loads(raw['actual_cohort']));db.rollback()
    out['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()

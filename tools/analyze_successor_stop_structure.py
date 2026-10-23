"""Causal stop anchoring and same-Public-source breakout failure; no wider-stop simulation."""
import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

FIVE=300000

def bars_checked(raw):
    rows=[]
    for r in raw:
        b=dict(r)
        for key in ('open','high','low','close'):
            if isinstance(r[key],bool):raise ValueError('boolean_price')
            b[key]=D(str(r[key]))
        if not all(b[k].is_finite() and b[k]>0 for k in ('open','high','low','close')):
            raise ValueError('price_invalid')
        if not b['low']<=min(b['open'],b['close'])<=max(b['open'],b['close'])<=b['high']:
            raise ValueError('ohlc_invalid')
        if type(b['close_time']) is not int or b['close_time']%FIVE!=FIVE-1:
            raise ValueError('close_clock_invalid')
        rows.append(b)
    rows.sort(key=lambda r:r['close_time'])
    if any(b['close_time']-a['close_time']!=FIVE for a,b in zip(rows,rows[1:])):
        raise ValueError('price_grid_gap_or_duplicate')
    return rows

def equal_price(a,b):
    return abs(a-b)<=max(abs(a),abs(b))*D('1e-12')

def measure(row):
    p=row['pattern'];decision,signal=p['decision_time'],p['signal_close_time']
    if row['side'] not in ('long','short'):raise ValueError('side_invalid')
    sign=D(1 if row['side']=='long' else -1)
    if any(t<=signal for t in row['conflicting_close_times']):raise ValueError('causal_price_conflict')
    pre=bars_checked([b for b in row['causal_pre_bars'] if b['close_time']<=signal])
    if not pre or pre[-1]['close_time']!=signal:raise ValueError('signal_history_missing')
    seed=[b for b in pre if b['close_time']<=decision][-12:]
    if len(seed)!=12 or seed[-1]['close_time']!=decision:raise ValueError('seed_missing')
    upper=max(b['high'] for b in seed);lower=min(b['low'] for b in seed)
    level=D(str(p['frozen_breakout_level']))
    if not equal_price(level,upper if sign>0 else lower):raise ValueError('seed_level_mismatch')
    stop=D(str(p['stop_price']));entry=D(str(p['signal_reference']))
    risk=sign*(entry-stop)
    if risk<=0:raise ValueError('risk_invalid')
    latest=pre[-3:]
    reproduced=min(b['low'] for b in latest) if sign>0 else max(b['high'] for b in latest)
    if not equal_price(stop,reproduced):raise ValueError('three_bar_stop_not_reproduced')
    opposite=lower if sign>0 else upper
    # Existing two-left/two-right confirmation; select latest opposite pivot in original seed.
    field='low' if sign>0 else 'high';pivots=[]
    base=[b for b in pre if b['close_time']<=decision]
    for i in range(2,len(base)-2):
        price=base[i][field];window=[b[field] for b in base[i-2:i+3]]
        if base[i]['close_time']>=seed[0]['close_time'] and price==(min(window) if sign>0 else max(window)):
            pivots.append(dict(price=str(price),pivot_close=base[i]['close_time'],confirmed_at=base[i+2]['close_time']))
    pivot=pivots[-1] if pivots else None
    result=dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
        net=row['net'],route=p['route'],signal_close=signal,stop=str(stop),signal_reference=str(entry),
        reproduced_stop=str(reproduced),stop_anchor='LATEST_3_BARS_INCLUDING_SIGNAL',
        seed_opposite=str(opposite),stop_inside_original_seed=lower<stop<upper,
        stop_before_opposite_seed=sign*(stop-opposite)>0,
        latest_confirmed_opposite_pivot=pivot,
        stop_before_opposite_pivot=sign*(stop-D(pivot['price']))>0 if pivot else None,
        seed_opposite_distance_r=str(sign*(entry-opposite)/risk),
        structural_role='RANGE_AND_PIVOT_PROVENANCE_NOT_ECONOMIC_INVALIDATION_LEVEL')
    if 'public_post_bars' not in row or 'closed_at' not in row:
        return dict(result,public_failure_state='POST_EXIT_WINDOW_NOT_AVAILABLE')
    exit_ms=int(datetime.fromisoformat(row['closed_at']).timestamp()*1000)
    if any(signal<t<=exit_ms for t in row['conflicting_close_times']):
        return dict(result,public_failure_state='POST_SOURCE_CONFLICT')
    post=bars_checked([b for b in row['public_post_bars'] if signal<b['close_time']<=exit_ms])
    expected=(exit_ms//FIVE)*FIVE-1
    if expected<=signal:
        return dict(result,public_failure_state='EXIT_BEFORE_NEXT_COMPLETE_5M')
    if not post or post[0]['close_time']!=signal+FIVE or post[-1]['close_time']!=expected:
        return dict(result,public_failure_state='POST_SOURCE_GAP')
    failures=[b['close_time'] for b in post if sign*(b['close']-level)<=0]
    # Compare only Public levels with Public bars, never Demo MARK with Public structure.
    return dict(result,public_failure_state='PUBLIC_CLOSED_BACK_INSIDE_BEFORE_EXIT' if failures else 'PUBLIC_CLOSES_REMAIN_BEYOND_BEFORE_EXIT',
        first_public_close_back_inside=failures[0] if failures else None,public_closed_bars_before_exit=len(post))

def analyze(source):
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(measure(row))
        except (ValueError,KeyError,ArithmeticError,TypeError) as exc:unknown.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    groups={}
    for outcome in ('stop','profit_lock','tp1'):
        selected=[r for r in rows if r['outcome']==outcome]
        groups[outcome]=dict(count=len(selected),stop_inside_original_seed=sum(r['stop_inside_original_seed'] for r in selected),
            stop_before_opposite_seed=sum(r['stop_before_opposite_seed'] for r in selected),
            stop_before_opposite_pivot=sum(r['stop_before_opposite_pivot'] is True for r in selected),
            no_confirmed_opposite_pivot=sum(r['latest_confirmed_opposite_pivot'] is None for r in selected),
            public_failure_states=dict(Counter(r['public_failure_state'] for r in selected)))
    return dict(rows=rows,unavailable=unknown,groups=groups,financial_writes=0,exchange_requests=0,
        economic_validation=False,threshold_search=False,role='STOP_ANCHOR_AND_SAME_SOURCE_FAILURE_NOT_COUNTERFACTUAL_RETURNS')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_output_required')
    raw=args.source.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('cold_bound')
    report=analyze(json.loads(raw));report['source_sha256']=hashlib.sha256(raw).hexdigest()
    args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='rows'}))

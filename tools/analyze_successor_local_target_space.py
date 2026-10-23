"""Cold causal 5m obstacles vs planned target. Descriptive, no live gate or fit.

Uses the existing hourly inventory's two-left/two-right pivot definition at 5m,
with separate source/timeframe identity. A price pivot is not a probability or
guarantee of resistance. Missing local obstacle does not mean infinite room.
"""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
from statistics import median
from research_lab.cpc_successor_v1.setup_lifecycle_v3 import Bar,FIVE


def local_inventory(bars,*,side,cutoff):
    if side not in ('long','short'):raise ValueError('side_invalid')
    visible=sorted((Bar.parse(b) for b in bars if b['close_time']<=cutoff),key=lambda b:b.close_time)
    if not 5<=len(visible)<=100 or visible[-1].close_time!=cutoff:raise ValueError('local_history_bound')
    if any(b.close_time-a.close_time!=FIVE for a,b in zip(visible,visible[1:])):
        raise ValueError('local_history_gap_or_duplicate')
    field='high' if side=='long' else 'low';sign=1 if side=='long' else -1
    inventory=[]
    for i in range(2,len(visible)-2):
        price=getattr(visible[i],field)
        window=[getattr(b,field) for b in visible[i-2:i+3]]
        if price!=(max(window) if sign>0 else min(window)):continue
        after=visible[i+3:]
        breaches=[b.close_time for b in after if sign*(b.close-price)>0]
        inventory.append(dict(timeframe='5m',price=price,pivot_close=visible[i].close_time,
            confirmed_at=visible[i+2].close_time,closed_breach_count=len(breaches),
            role='UNBROKEN_SINCE_CONFIRMATION' if not breaches else 'CROSSED_AND_RETURNED' if
                sign*(visible[-1].close-price)<=0 else 'CROSSED_STILL_BEYOND'))
    return inventory


def measure(row):
    pattern=row['pattern'];cutoff=pattern['signal_close_time']
    if any(t<=cutoff for t in row['conflicting_close_times']):raise ValueError('causal_price_conflict')
    sign=1 if row['side']=='long' else -1
    entry,stop,target=map(float,(pattern['signal_reference'],pattern['stop_price'],pattern['target_price']))
    risk=sign*(entry-stop)
    if not all(math.isfinite(v) for v in (entry,stop,target)) or risk<=0 or sign*(target-entry)<=0:
        raise ValueError('original_geometry_invalid')
    inventory=local_inventory(row['causal_pre_bars'],side=row['side'],cutoff=cutoff)
    ahead=[p for p in inventory if sign*(p['price']-entry)>0]
    nearest=min(ahead,key=lambda p:abs(p['price']-entry)) if ahead else None
    local_room=sign*(nearest['price']-entry)/risk if nearest else None
    target_distance=sign*(target-entry)/risk
    before_target=[p for p in ahead if sign*(target-p['price'])>=0]
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
        net=row['net'],route=pattern['route'],feature_cutoff_ms=cutoff,
        signal_reference=entry,stop_price=stop,target_price=target,target_distance_r=target_distance,
        planned_hourly_room_r=pattern.get('remaining_target_space_r'),
        nearest_local_obstacle=nearest,local_room_r=local_room,
        local_pivot_count=len(inventory),local_obstacles_before_target=len(before_target),
        target_has_local_obstacle=bool(before_target),
        local_room_state='OBSERVED_LOCAL_OBSTACLE' if nearest else 'NO_LOCAL_OBSTACLE_IN_BOUNDED_WINDOW',
        role='DESCRIPTIVE_STRUCTURE_NOT_VALIDATED_TARGET_OR_EXECUTION_GATE')


def analyze(source):
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(measure(row))
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    groups=[]
    for route in ('all','CLOSED_5M_BREAKOUT','CLOSED_5M_RETEST_RECLAIM'):
        for obstructed in (False,True):
            group=[r for r in rows if r['target_has_local_obstacle']==obstructed and (route=='all' or r['route']==route)]
            if group:groups.append(dict(route=route,target_has_local_obstacle=obstructed,count=len(group),
                outcomes=dict(Counter(r['outcome'] for r in group)),
                historical_net=str(sum((Decimal(r['net']) for r in group),Decimal(0))),
                median_observed_local_room_r=median([r['local_room_r'] for r in group if r['local_room_r'] is not None])
                    if any(r['local_room_r'] is not None for r in group) else None))
    return dict(rows=rows,unavailable=unknown,groups=groups,
        feature_definition='EXISTING_2LEFT_2RIGHT_PIVOT_AT_5M_NOT_THRESHOLD_FIT',
        market_data_role='HISTORICAL_CLOSED_OHLC_NOT_CONTEMPORANEOUS_RECEIPT_PROOF',
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False,threshold_search=False,exchange_requests=0,financial_writes=0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_artifact_required')
    raw=args.source.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('cold_input_bound')
    result=analyze(json.loads(raw));result['source_sha256']=hashlib.sha256(raw).hexdigest()
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()

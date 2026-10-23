"""Fixed-cohort seed-boundary provenance; no fitting, gate or trading decision.

The existing 2-left/2-right pivot definition identifies a confirmed extremum,
NOT economically validated supply/demand. Use only bars closed before seed end.
"""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from statistics import median
from tools.analyze_successor_local_target_space import local_inventory
from research_lab.cpc_successor_v1.setup_lifecycle_v3 import Bar,FIVE


def measure(row):
    pattern=row['pattern'];decision=pattern['decision_time']
    if any(at<=decision for at in row['conflicting_close_times']):raise ValueError('seed_price_conflict')
    pre=[bar for bar in row['causal_pre_bars'] if bar['close_time']<=decision]
    pre=sorted((Bar.parse(bar) for bar in pre),key=lambda bar:bar.close_time)
    seed=pre[-12:]
    if len(seed)!=12 or seed[-1].close_time!=decision:raise ValueError('original_seed_missing')
    if any(right.close_time-left.close_time!=FIVE for left,right in zip(pre,pre[1:])):
        raise ValueError('history_gap_or_duplicate')
    upper=max(bar.high for bar in seed);lower=min(bar.low for bar in seed)
    chosen=upper if row['side']=='long' else lower
    if chosen!=float(pattern['frozen_breakout_level']):raise ValueError('original_level_mismatch')
    source=[dict(open_time=bar.close_time-FIVE+1,close_time=bar.close_time,
        open=bar.open,high=bar.high,low=bar.low,close=bar.close) for bar in pre]
    evidence={}
    for side,price,name in (('long',upper,'upper'),('short',lower,'lower')):
        pivots=local_inventory(source,side=side,cutoff=decision)
        matches=[pivot for pivot in pivots if pivot['price']==price
            and pivot['pivot_close']>=seed[0].close_time]
        extreme_times=[bar.close_time for bar in seed if getattr(bar,'high' if side=='long' else 'low')==price]
        evidence[name]=dict(price=price,confirmed=bool(matches),confirmed_pivots=matches,
            latest_extreme_age_bars=(decision-max(extreme_times))//FIVE)
    selected=evidence['upper' if row['side']=='long' else 'lower']
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
        net=row['net'],route=pattern['route'],seed_end=decision,seed_start=seed[0].close_time,
        upper=evidence['upper'],lower=evidence['lower'],chosen_boundary_confirmed=selected['confirmed'],
        both_boundaries_confirmed=all(evidence[key]['confirmed'] for key in ('upper','lower')),
        chosen_extreme_age_bars=selected['latest_extreme_age_bars'],
        role='BOUNDARY_PROVENANCE_NOT_QUALIFIED_BASE_OR_VALIDATED_ENTRY')


def analyze(source):
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(measure(row))
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    groups=[]
    for route in ('all','CLOSED_5M_BREAKOUT','CLOSED_5M_RETEST_RECLAIM'):
        for confirmed in (False,True):
            group=[row for row in rows if row['chosen_boundary_confirmed']==confirmed
                and (route=='all' or row['route']==route)]
            if group:groups.append(dict(route=route,chosen_boundary_confirmed=confirmed,count=len(group),
                outcomes=dict(Counter(row['outcome'] for row in group)),
                historical_net=str(sum((Decimal(row['net']) for row in group),Decimal(0))),
                median_extreme_age_bars=median(row['chosen_extreme_age_bars'] for row in group)))
    return dict(rows=rows,unavailable=unknown,groups=groups,comparables=len(rows),
        feature_definition='EXISTING_2LEFT_2RIGHT_PIVOT_CONFIRMATION_OF_ORIGINAL_12BAR_BOUNDARY',
        future_bars_used=False,threshold_search=False,runtime_authority='NONE',execution_authority='NONE',
        eligible_for_execution=False,economic_validation=False,exchange_requests=0,financial_writes=0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('immutable_new_output_required')
    raw=args.source.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('cold_input_bound')
    result=analyze(json.loads(raw));result['source_sha256']=hashlib.sha256(raw).hexdigest()
    result['analyzer_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({key:value for key,value in result.items() if key!='rows'}))


if __name__=='__main__':main()

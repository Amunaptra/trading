"""Earlier hourly price crossings, including untraded history; no admission rule."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
import math
from pathlib import Path

FIVE=300_000
HOUR=12*FIVE


def measure(row):
    p=row['pattern'];decision=p['decision_time'];signal=p['signal_close_time'];cutoff=p['as_of_ms']
    side=row['side'];sign=1 if side=='long' else -1
    if side not in ('long','short') or decision>signal or signal>cutoff:
        raise ValueError('identity_clock_invalid')
    bars=sorted((b for b in row['causal_pre_bars'] if b['close_time']<=signal),key=lambda b:b['close_time'])
    if len({b['close_time'] for b in bars})!=len(bars):raise ValueError('duplicate_bar')
    conflicts=set(row['conflicting_close_times'])
    current=[b for b in bars if decision-11*FIVE<=b['close_time']<=signal]
    if [b['close_time'] for b in current]!=list(range(decision-11*FIVE,signal+1,FIVE)):
        raise ValueError('current_window_gap')
    if conflicts.intersection(b['close_time'] for b in current):raise ValueError('current_price_conflict')
    current_level=max(float(b['high']) for b in current[:12]) if sign>0 else min(float(b['low']) for b in current[:12])
    first=next((b['close_time'] for b in current[12:] if sign*(float(b['close'])-current_level)>0),None)
    if not math.isclose(current_level,float(p['frozen_breakout_level']),rel_tol=1e-12) or first!=p['first_breakout_close_time']:
        raise ValueError('current_pattern_price_mismatch')
    history=[]
    for hours in (1,2,3,4):
        old=decision-hours*HOUR;start=old-11*FIVE
        used=[b for b in bars if start<=b['close_time']<=signal]
        expected=list(range(start,signal+1,FIVE))
        if [b['close_time'] for b in used]!=expected:
            history.append(dict(hours_back=hours,state='UNKNOWN_HISTORY_GAP'));continue
        if conflicts.intersection(expected):
            history.append(dict(hours_back=hours,state='UNKNOWN_PRICE_CONFLICT'));continue
        for b in used:
            if type(b.get('received_at_ms')) is not int or b['received_at_ms']>cutoff:raise ValueError('post_cutoff_price')
            op,hi,lo,cl=(D(str(b[k])) for k in ('open','high','low','close'))
            if not all(v.is_finite() and v>0 for v in (op,hi,lo,cl)) or lo>min(op,cl) or hi<max(op,cl):
                raise ValueError('ohlc_invalid')
        base=used[:12];post=used[12:]
        level=max(D(str(b['high'])) for b in base) if sign>0 else min(D(str(b['low'])) for b in base)
        first=next((i for i,b in enumerate(post) if sign*(D(str(b['close']))-level)>0),None)
        state='NO_EARLIER_CROSS'
        item=dict(hours_back=hours,old_decision_time=old,old_level=str(level))
        if first is not None:
            cross=post[first]['close_time']
            invalid=next((b['close_time'] for b in post[first+1:] if sign*(D(str(b['close']))-level)<=0),None)
            state=('OLD_LEVEL_FAILED' if invalid is not None else
                   'SURVIVING_CROSS_BEFORE_CURRENT_HOUR' if cross<=decision else 'CROSS_ONLY_IN_CURRENT_HOUR')
            item.update(first_cross_time=cross,closed_failure_time=invalid,
                age_at_signal_minutes=(signal-cross)/60_000)
        history.append(dict(item,state=state))
    surviving=[h for h in history if h['state']=='SURVIVING_CROSS_BEFORE_CURRENT_HOUR']
    complete=all(not h['state'].startswith('UNKNOWN') for h in history)
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=side,outcome=row['outcome'],net=row['net'],
        current_route=p['route'],current_decision=decision,current_signal=signal,
        current_first_cross=p['first_breakout_close_time'],current_level=str(p['frozen_breakout_level']),
        earlier_hourly_crossings=history,observed_surviving_earlier_hour_cross=bool(surviving),
        classification='SURVIVING_EARLIER_PRICE_CROSS' if surviving else
                       'NONE_IN_FOUR_OBSERVED_HOURS' if complete else 'UNKNOWN_INCOMPLETE_HISTORY',
        max_observed_earlier_cross_age_minutes=max((h['age_at_signal_minutes'] for h in surviving),default=None),
        older_price_cross_is_not_proven_tradeable_signal=True,
        distinct_new_economic_base_or_same_impulse='NOT_ESTABLISHED_BY_HOURLY_OHLC')


def analyze(source):
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(measure(row))
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    groups=[]
    for label in sorted({r['classification'] for r in rows}):
        for route in ('all','CLOSED_5M_BREAKOUT','CLOSED_5M_RETEST_RECLAIM'):
            subset=[r for r in rows if r['classification']==label and (route=='all' or r['current_route']==route)]
            if subset:groups.append(dict(classification=label,route=route,n=len(subset),
                outcomes=dict(Counter(r['outcome'] for r in subset)),
                actual_net=str(sum((D(r['net']) for r in subset),D(0)))))
    return dict(rows=rows,unavailable=unknown,groups=groups,financial_writes=0,exchange_requests=0,
        threshold_search=False,economic_validation=False,entry_rejection_rule=False,
        role='CAUSAL_PRICE_ANCESTRY_NOT_FULL_ECONOMIC_SIGNAL_REPLAY')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('source','output'):parser.add_argument(key,type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_output_required')
    raw=args.source.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('source_bound')
    report=analyze(json.loads(raw));report['source_sha256']=hashlib.sha256(raw).hexdigest()
    args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='rows'}))


if __name__=='__main__':main()

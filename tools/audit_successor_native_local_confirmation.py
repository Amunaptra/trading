"""Original native frozen-range ownership join; no hindsight loss-veto."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
import math
from pathlib import Path
from tools.analyze_successor_local_resume import find_local_resume
from tools.analyze_successor_resume_pairs import load_stage,FIVE


def history_index(sources):
    variants=defaultdict(lambda:defaultdict(list))
    for source in sources:
        for row in source['rows']:
            for b in row['causal_pre_bars']+row.get('public_post_bars',[]):
                group=variants[b['symbol']][b['close_time']]
                if not any(x['source_ref']==b['source_ref'] for x in group):group.append(b)
    return variants


def measure(row,index,lifecycle):
    p=row['pattern'];signal=p['signal_close_time'];first=p['first_breakout_close_time']
    decision=p['decision_time'];side=row['side'];sign=1 if side=='long' else -1
    if side not in ('long','short') or not decision<first<=signal<=p['as_of_ms']:
        raise ValueError('native_clock_invalid')
    used=[b for b in row['causal_pre_bars'] if decision-11*FIVE<=b['close_time']<=signal]
    if [b['close_time'] for b in used]!=list(range(decision-11*FIVE,signal+1,FIVE)):
        raise ValueError('native_prefix_gap')
    if set(row['conflicting_close_times']).intersection(b['close_time'] for b in used):
        raise ValueError('native_prefix_price_conflict')
    if any(b['received_at_ms']>p['as_of_ms'] for b in used):raise ValueError('future_native_prefix')
    base=used[:12];upper=max(float(b['high']) for b in base);lower=min(float(b['low']) for b in base)
    level=upper if sign>0 else lower
    reconstructed=next((b for b in used[12:] if sign*(float(b['close'])-level)>0),None)
    if reconstructed is None or reconstructed['close_time']!=first or not math.isclose(level,float(p['frozen_breakout_level']),rel_tol=1e-12):
        raise ValueError('native_level_clock_not_reproduced')
    if not first<reconstructed['received_at_ms']<first+FIVE:
        raise ValueError('first_cross_not_contemporaneously_visible')
    own={b['close_time']:b for b in used};future=[];conflict_at=None
    for at in range(first+FIVE,first+24*FIVE+1,FIVE):
        if at in row['conflicting_close_times']:
            conflict_at=at;break
        if at<=signal:
            if at not in own:break
            raw=own[at]
        else:
            group=index.get(row['symbol'],{}).get(at,[])
            if not group:break
            visible=[b for b in group if at<b['received_at_ms']<at+FIVE]
            if not visible:break
            if len({tuple(float(b[k]) for k in ('open','high','low','close')) for b in visible})>1:
                conflict_at=at;break
            raw=min(visible,key=lambda b:b['received_at_ms'])
        future.append(raw)
    event=dict(event_id=row['candidate'],entry=dict(symbol=row['symbol'],signal_receipt=reconstructed,
        entry_owner=dict(state=dict(active=dict(side=side,upper=dict(price=upper),lower=dict(price=lower),
            formed_at=decision,first_cross=first,setup_id=row['candidate'])))))
    result=find_local_resume(event,future,lifecycle)
    if result['state']=='SOURCE_RIGHT_CENSORED' and conflict_at is not None:
        result=dict(state='UNKNOWN_FORWARD_PRICE_CONFLICT',at=conflict_at)
    clock=result.get('at') if result['state'].startswith('LOCAL_') else None
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=side,outcome=row['outcome'],
        actual_net=row['net'],native_route=p['route'],native_signal=signal,native_first_cross=first,
        native_level=level,confirmation={k:v for k,v in result.items() if k!='receipt'},
        relation_to_native_signal='BEFORE' if clock is not None and clock<signal else
            'SAME' if clock==signal else 'AFTER' if clock is not None else 'NO_CONFIRMED_ALTERNATIVE',
        future_native_geometry_not_borrowed=True)


def analyze(sources,lifecycle):
    index=history_index(sources);reports=[]
    for source in sources:
        rows=[];unknown=[]
        for row in source['rows']:
            try:rows.append(measure(row,index,lifecycle))
            except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=row['candidate'],outcome=row['outcome'],reason=str(exc)))
        groups=[]
        for state in sorted({r['confirmation']['state'] for r in rows}):
            subset=[r for r in rows if r['confirmation']['state']==state]
            groups.append(dict(state=state,n=len(subset),actual_outcomes=dict(Counter(r['outcome'] for r in subset)),
                timing=dict(Counter(r['relation_to_native_signal'] for r in subset))))
        reports.append(dict(rows=rows,unavailable=unknown,groups=groups,original_denominator=len(source['rows'])))
    return dict(cohorts=reports,exchange_requests=0,financial_writes=0,native_strategy_backtest=False,
        economic_validation=False,threshold_search=False,role='NATIVE_OWNER_JOIN_NOT_RETROSPECTIVE_PROFIT_GATE')


def main():
    parser=argparse.ArgumentParser()
    for key in ('original','holdout','contract','output'):parser.add_argument(key,type=Path)
    parser.add_argument('--stage-root',type=Path,default=Path(__file__).resolve().parents[1]/'tmp/successor_setup_geometry')
    a=parser.parse_args()
    if a.output.exists():raise ValueError('new_output_required')
    data=[]
    for path in (a.original,a.holdout,a.contract):
        if path.stat().st_size>32*1024**2:raise ValueError('source_bound')
        data.append(path.read_bytes())
    lifecycle,_=load_stage(a.stage_root);result=analyze([json.loads(b) for b in data[:2]],lifecycle)
    result['source_sha256']=[hashlib.sha256(b).hexdigest() for b in data]
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    a.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps([dict(groups=c['groups'],unavailable=c['unavailable'],n=c['original_denominator']) for c in result['cohorts']]))


if __name__=='__main__':main()

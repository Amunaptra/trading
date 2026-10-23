"""Original causal retest phase/stop owners, not a replacement entry gate."""
import argparse,hashlib,json
from collections import Counter
from decimal import Decimal as D
from pathlib import Path
from tools.analyze_successor_market_component import SOURCES

FIVE=300000
def describe(row):
    p=row['pattern'];first=p['first_breakout_close_time'];signal=p['signal_close_time'];at=p['as_of_ms'];sign=1 if row['side']=='long' else -1
    if p['route']!='CLOSED_5M_RETEST_RECLAIM' or first>=signal or (signal-first)%FIVE:raise ValueError('retest_clock_identity')
    required=set(range(first,signal+1,FIVE))|{signal-i*FIVE for i in range(3)}
    if required.intersection(row.get('conflicting_close_times',[])):raise ValueError('original_causal_price_conflict')
    bars={}
    for b in row['causal_pre_bars']:
        end=b['close_time']
        if end not in required:continue
        if b['received_at_ms']>at:raise ValueError('future_causal_bar')
        if end in bars:raise ValueError('original_duplicate_bar')
        bars[end]=b
    if required-set(bars):raise ValueError('original_causal_bar_missing')
    stop_times=[signal-i*FIVE for i in reversed(range(3))]
    field='low' if sign>0 else 'high'
    stop=min(D(str(bars[t][field])) for t in stop_times) if sign>0 else max(D(str(bars[t][field])) for t in stop_times)
    native=D(str(p['stop_price']))
    if abs(stop-native)>native*D('1e-12'):raise ValueError('original_stop_owner_mismatch')
    owners=[t for t in stop_times if D(str(bars[t][field]))==stop]
    steps=[]
    for t in range(first+FIVE,signal,FIVE):
        if sign*(D(str(bars[t]['close']))-D(str(bars[t-FIVE]['close'])))<0:steps.append(t)
    return dict(quality='COMPLETE_ORIGINAL_CAUSAL_PHASE',first_cross=first,signal=signal,
                since_cross_minutes=(signal-first)//60000,distinct_closed_adverse_steps_before_signal=steps,
                separate_closed_pullback_observed=bool(steps),stop_anchor_close_times=owners,
                stop_anchor_before_first_cross=any(t<first for t in owners),stop_anchor_on_signal=signal in owners,
                original_risk_fraction=str(D(str(p['risk_distance']))/D(str(p['signal_reference']))),
                source_regime=p.get('regime_context'),intrabar_order='NOT_OBSERVED_FROM_OHLC')

def main():
    parser=argparse.ArgumentParser()
    for k in ('reports','contract','output'):parser.add_argument('--'+k,type=Path,required=True)
    a=parser.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    rows=[]
    for n,(count,h) in SOURCES.items():
        raw=(a.reports/n).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=h:raise ValueError('pinned_source')
        items=json.loads(raw)['rows']
        if len(items)!=count:raise ValueError('pinned_count')
        for row in items:
            if row['pattern']['route']!='CLOSED_5M_RETEST_RECLAIM':continue
            try:phase=describe(row)
            except (ValueError,KeyError) as exc:phase=dict(quality='UNKNOWN',reason=str(exc))
            rows.append(dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],net=row['net'],phase=phase))
    if len(rows)!=22 or len({r['candidate'] for r in rows})!=22:raise ValueError('all22original_retests_required')
    groups=[]
    for side in ('all','long','short'):
        sub=[r for r in rows if side=='all' or r['side']==side];known=[r for r in sub if r['phase']['quality']=='COMPLETE_ORIGINAL_CAUSAL_PHASE']
        groups.append(dict(side=side,denominator=len(sub),complete=len(known),
            separate_closed_pullback=sum(r['phase']['separate_closed_pullback_observed'] for r in known),
            stop_anchor_before_first_cross=sum(r['phase']['stop_anchor_before_first_cross'] for r in known),
            stop_anchor_on_signal=sum(r['phase']['stop_anchor_on_signal'] for r in known),
            outcomes=dict(Counter(r['outcome'] for r in sub)),net_usdt=str(sum((D(str(r['net'])) for r in sub),D(0)))))
    result=dict(schema='SuccessorOriginalRetestForensicsV1',runtime_authority='NONE',economic_cure='OPEN',
                source_hashes={n:h for n,(_,h) in SOURCES.items()},contract_sha256=hashlib.sha256(a.contract.read_bytes()).hexdigest(),rows=rows,groups=groups)
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps(dict(quality=dict(Counter(r['phase']['quality'] for r in rows)),groups=groups)))

if __name__=='__main__':main()

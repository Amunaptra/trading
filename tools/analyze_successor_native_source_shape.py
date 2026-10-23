"""Actual native price-shape facts, not an optimized entry filter."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib,json
from pathlib import Path
from statistics import median
from tools.analyze_successor_impulse_origin import measure as validate_prefix

FIELDS=('signal_directional_body_fraction','signal_directional_close_location',
        'base_directional_displacement_fraction','base_path_efficiency',
        'last_three_directional_displacement_r','base_start_to_signal_fraction',
        'base_start_to_signal_r')


def measure(row,base_count):
    validate_prefix(row)
    p=row['pattern'];side=row['side'];sign=D(1 if side=='long' else -1)
    bars=sorted(row['causal_pre_bars'],key=lambda b:b['close_time'])
    base=[b for b in bars if b['close_time']<=p['decision_time']][-base_count:]
    if len(base)!=base_count or base[-1]['close_time']!=p['decision_time']:
        raise ValueError('native_base_missing')
    number=lambda b,k:D(str(b[k]))
    high=max(number(b,'high') for b in base);low=min(number(b,'low') for b in base)
    level=high if side=='long' else low
    if level!=D(str(p['frozen_breakout_level'])):raise ValueError('native_level_conflict')
    signal=bars[-1];entry=number(signal,'close');op=number(signal,'open')
    if entry!=D(str(p['signal_reference'])):raise ValueError('native_signal_price_conflict')
    risk=sign*(entry-D(str(p['stop_price'])))
    if risk<=0:raise ValueError('native_risk_invalid')
    span=high-low;signal_span=number(signal,'high')-number(signal,'low')
    path=[number(b,k) for b in base for k in ('open','close')]
    length=sum((abs(b-a) for a,b in zip(path,path[1:])),D(0))
    displacement=number(base[-1],'close')-number(base[0],'open')
    body=sign*(entry-op)
    features=dict(signal_directional_body_fraction=str(body/signal_span) if signal_span else None,
        signal_directional_close_location=str((entry-number(signal,'low'))/signal_span if side=='long' else
                                              (number(signal,'high')-entry)/signal_span) if signal_span else None,
        base_directional_displacement_fraction=str(sign*displacement/span) if span else None,
        base_path_efficiency=str(abs(displacement)/length) if length else None,
        last_three_directional_displacement_r=str(sign*(entry-number(bars[-3],'open'))/risk),
        base_start_to_signal_fraction=str(sign*(entry-number(base[0],'open'))/span) if span else None,
        base_start_to_signal_r=str(sign*(entry-number(base[0],'open'))/risk))
    volume_status='CAPTURED_NOT_ANALYZED' if all('volume' in b for b in base+[signal]) else 'NOT_CAPTURED'
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=side,cohort=row.get('cohort'),
        outcome=row['outcome'],route=p['route'],signal_close=p['signal_close_time'],decision_time=p['decision_time'],
        directional_body_label='FAVORABLE' if body>0 else 'OPPOSED' if body<0 else 'DOJI',
        volume_status=volume_status,features=features,undefined_fields=[k for k,v in features.items() if v is None])


def analyze(sources,base_count):
    rows=[];unknown=[];seen=set()
    for index,source in enumerate(sources,1):
        for row in source['rows']:
            if row['candidate'] in seen:raise ValueError('duplicate_candidate')
            seen.add(row['candidate'])
            try:result=measure(row,base_count)
            except (ValueError,KeyError,TypeError) as exc:
                unknown.append(dict(candidate=row['candidate'],source_dataset=index,reason=str(exc)));continue
            result['source_dataset']=index;rows.append(result)
    groups=[]
    keys={(r['source_dataset'],r['cohort'] or 'source_cohort',r['side'],r['route'],r['outcome']) for r in rows}
    for key in sorted(keys):
        chosen=[r for r in rows if (r['source_dataset'],r['cohort'] or 'source_cohort',r['side'],r['route'],r['outcome'])==key]
        stats={}
        for f in FIELDS:
            values=[D(r['features'][f]) for r in chosen if r['features'][f] is not None]
            stats[f]=dict(measured=len(values),median=str(median(values)) if values else None)
        groups.append(dict(source_dataset=key[0],cohort=key[1],side=key[2],route=key[3],outcome=key[4],n=len(chosen),
            body_labels=dict(Counter(r['directional_body_label'] for r in chosen)),features=stats))
    comparisons=[]
    strata={(r['source_dataset'],r['cohort'] or 'source_cohort',r['side'],r['route']) for r in rows}
    for key in sorted(strata):
        chosen=[r for r in rows if (r['source_dataset'],r['cohort'] or 'source_cohort',r['side'],r['route'])==key]
        for outcome in ('profit_lock','tp1'):
            for feature in FIELDS:
                winners=[D(r['features'][feature]) for r in chosen if r['outcome']==outcome and r['features'][feature] is not None]
                stops=[D(r['features'][feature]) for r in chosen if r['outcome']=='stop' and r['features'][feature] is not None]
                total=len(winners)*len(stops)
                greater=sum(w>s for w in winners for s in stops);equal=sum(w==s for w in winners for s in stops)
                comparisons.append(dict(source_dataset=key[0],cohort=key[1],side=key[2],route=key[3],
                    outcome=outcome,feature=feature,winners=len(winners),stops=len(stops),comparison_pairs=total,
                    winner_greater_plus_half_ties=str((D(greater)+D(equal)/2)/total) if total else None))
    return dict(denominator=len(seen),measured=len(rows),unknown=unknown,rows=rows,groups=groups,comparisons=comparisons,
        volume_quality=dict(Counter(r['volume_status'] for r in rows)),threshold_search=False,
        economic_validation=False,runtime_authority='NONE',execution_authority='NONE',financial_writes=0,exchange_requests=0)


def main():
    p=argparse.ArgumentParser()
    for name in ('policy','contract','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--sources',type=Path,nargs='+',required=True);a=p.parse_args()
    sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    if sha(a.policy)!='5567657975b32079730088fe1fa197fbf97dc74dbddfcf65c546d59c75a8362c':raise ValueError('frozen_policy_required')
    expected=['18a0a76aeafd3695041ee2f1a6f8031dfb78b042801fe0005eb286913aa61bfc',
              '353c76d7bda21f5e80126c2dfd43875a3dc169027ec170381b6a090d7de8d86c',
              'e382e1b7a632e70ccc220f52baad01f3f7dfbde56911a9a9d70e5a7e6b9850bb']
    if [sha(p) for p in a.sources]!=expected or any(p.stat().st_size>32*1024**2 for p in a.sources):raise ValueError('frozen_source_required')
    result=analyze([json.loads(p.read_bytes()) for p in a.sources],json.loads(a.policy.read_bytes())['base_bars'])
    result['source_hashes']=dict(sources=expected,policy=sha(a.policy),contract=sha(a.contract),runner=sha(Path(__file__)),
        prefix_validator=sha(Path(validate_prefix.__code__.co_filename)))
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','groups')}))


if __name__=='__main__':main()

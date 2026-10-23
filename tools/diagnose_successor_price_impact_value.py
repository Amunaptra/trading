"""One fixed past-trained economic probe, never a live decision or gate."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
from tools.diagnose_successor_conditional_flow_value import DAY,label,solve,key,month_start
from tools.analyze_successor_flow_tail_join import join,FLOW_SHA,TAIL_SHA

IMPACT_SHA='91ecef255de2de8feef09cbba732d2ad96ea87e68df8e7fad04f70db158434f8'
FIELDS=('signed_flow_component_bp','signed_signal_residual_bp')


def vector(row):
    f=row['impact_features']
    if f['quality']=='UNKNOWN':return None
    if f['quality']!='OBSERVED_PAST_ONLY_RESPONSE':raise ValueError('feature_quality')
    values=[]
    for k in FIELDS:
        v=f[k]
        if isinstance(v,bool):raise ValueError('boolean_feature')
        value=float(v)
        if not math.isfinite(value):raise ValueError('nonfinite_feature')
        values.append(value)
    return tuple(values)


def scaled(raw,means,deviations):
    return (1.,*((v-m)/s for v,m,s in zip(raw,means,deviations)))


def fit(rows):
    if not rows:return None
    raw=[vector(r) for r in rows];ys=[label(r) for r in rows]
    if any(v is None for v in raw+ys):raise ValueError('unavailable_training_row')
    means=[fmean(v[i] for v in raw) for i in range(2)]
    std=[math.sqrt(fmean((v[i]-means[i])**2 for v in raw)) for i in range(2)]
    if any(s==0 for s in std):return None
    x=[scaled(v,means,std) for v in raw]
    matrix=[[math.fsum(v[i]*v[j] for v in x)+(1. if i==j and i else 0.)
             for j in range(3)] for i in range(3)]
    rhs=[math.fsum(v[i]*y for v,y in zip(x,ys)) for i in range(3)]
    return dict(means=means,deviations=std,coefficients=solve(matrix,rhs))


def attach(rows,impact,expected_count=6401):
    mapped={key(r):r for r in impact}
    if len(mapped)!=len(impact) or len(rows)!=expected_count or len(mapped)!=expected_count:
        raise ValueError('full_population_required')
    result=[];seen=set()
    for row in rows:
        identity=key(row)
        if identity in seen or identity not in mapped:raise ValueError('join_identity')
        seen.add(identity);i=mapped[identity];f=i['features']
        if row['route']!=i['route']:raise ValueError('join_route')
        if f['quality']!='UNKNOWN' and (f['signal_close']!=row['signal_close_time']
                or f['fit_last_return_close']>=row['signal_close_time']):raise ValueError('feature_causality')
        result.append(dict(row,impact_features=f))
    if seen!=set(mapped):raise ValueError('join_missing')
    return result


def summarize(rows):
    known=[r for r in rows if r['observed_stress_bp'] is not None]
    values=[r['observed_stress_bp'] for r in known]
    comparable=[r for r in known if r['predicted_stress_bp'] is not None and r['benchmark_stress_bp'] is not None]
    return dict(n=len(rows),known=len(known),unknown=len(rows)-len(known),
        stress_price_event_bp_mean=fmean(values) if values else None,
        stress_price_event_bp_sum=math.fsum(values),
        states=dict(Counter(r['original_capped_state'] for r in rows)),comparable_count=len(comparable),
        model_mse=fmean((r['observed_stress_bp']-r['predicted_stress_bp'])**2 for r in comparable) if comparable else None,
        benchmark_mse=fmean((r['observed_stress_bp']-r['benchmark_stress_bp'])**2 for r in comparable) if comparable else None)


def analyze(rows):
    rows=sorted(rows,key=key)
    if len({key(r) for r in rows})!=len(rows):raise ValueError('duplicate_opportunity')
    for row in rows:
        if row['side'] not in ('long','short'):raise ValueError('side')
        end=row['capped'].get('exit_close_time');clock=row['signal_close_time']
        if label(row) is not None and (type(end) is not int or not clock<=end<=clock+DAY):
            raise ValueError('label_clock')
    months=sorted({month_start(r['signal_close_time']) for r in rows})
    predictions=[];models=[]
    for index,start in enumerate(months):
        month=datetime.fromtimestamp(start/1000,timezone.utc).strftime('%Y-%m')
        for side in ('long','short'):
            train=[r for r in rows if r['side']==side and r['signal_close_time']<=start-DAY
                and r['capped'].get('exit_close_time') is not None and r['capped']['exit_close_time']<start
                and vector(r) is not None and label(r) is not None]
            model=fit(train) if index>=2 else None
            benchmark=fmean(label(r) for r in train) if index>=2 and train else None
            state='TRAINING_ONLY' if index<2 else 'TRAINED' if model else 'UNAVAILABLE_TRAIN_MODEL'
            models.append(dict(month=month,side=side,start_ms=start,state=state,model=model,
                benchmark_stress_bp=benchmark,training_keys=[key(r) for r in train],training_count=len(train),
                latest_training_signal=max((r['signal_close_time'] for r in train),default=None),
                latest_training_label=max((r['capped']['exit_close_time'] for r in train),default=None)))
            for row in rows:
                if row['side']!=side or month_start(row['signal_close_time'])!=start:continue
                x=vector(row)
                value=math.fsum(a*b for a,b in zip(model['coefficients'],scaled(x,model['means'],model['deviations']))) if model and x else None
                decision='TRAINING_ONLY' if index<2 else 'UNAVAILABLE' if value is None else 'HYPOTHETICAL_ADMIT' if value>0 else 'HYPOTHETICAL_REJECT'
                predictions.append(dict(identity=key(row),month=month,side=side,decision=decision,
                    predicted_stress_bp=value,benchmark_stress_bp=benchmark,
                    observed_stress_bp=label(row),original_capped_state=row['capped']['state']))
    groups=[]
    for scope in ('ALL',*(datetime.fromtimestamp(m/1000,timezone.utc).strftime('%Y-%m') for m in months)):
        for side in ('long','short'):
            for decision in ('ALL_EVALUATION','TRAINING_ONLY','UNAVAILABLE','HYPOTHETICAL_ADMIT','HYPOTHETICAL_REJECT'):
                chosen=[r for r in predictions if r['side']==side and (scope=='ALL' or r['month']==scope)
                    and (r['decision']!='TRAINING_ONLY' if decision=='ALL_EVALUATION' else r['decision']==decision)]
                groups.append(dict(month=scope,side=side,decision=decision,**summarize(chosen)))
    return dict(models=models,predictions=predictions,groups=groups,opportunities=len(rows),ridge=1.,stress_cost_bp=10.,
        runtime_authority='NONE',economic_validation=False,untouched_holdout=False,model_promoted=False,
        observed_exchange_costs=False,portfolio_simulated=False,threshold_search=False,
        exchange_requests=0,financial_writes=0)


def main():
    p=argparse.ArgumentParser()
    for k in ('flow','tail','impact','contract','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();loaded={}
    for k,pin in (('flow',FLOW_SHA),('tail',TAIL_SHA),('impact',IMPACT_SHA)):
        raw=getattr(a,k).read_bytes()
        if len(raw)>64*1024**2 or hashlib.sha256(raw).hexdigest()!=pin:raise ValueError('source_pin:'+k)
        loaded[k]=json.loads(raw)
    if loaded['flow']['native_manifest_sha256']!=loaded['tail']['baseline_manifest_sha256']:
        raise ValueError('native_manifest')
    rows=attach(join(loaded['flow']['rows'],loaded['tail']['rows']),loaded['impact']['rows'])
    result=analyze(rows)
    result.update(input_pins=dict(flow=FLOW_SHA,tail=TAIL_SHA,impact=IMPACT_SHA),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        contract_sha256=hashlib.sha256(a.contract.read_bytes()).hexdigest())
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2,allow_nan=False)
    print(json.dumps(dict(opportunities=len(rows),groups=[g for g in result['groups'] if g['month']=='ALL'])))


if __name__=='__main__':main()

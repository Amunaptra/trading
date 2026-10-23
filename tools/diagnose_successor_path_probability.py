"""Fixed past-only competing-outcome forecast; no live source or admission."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
import hashlib
import json
import math
from pathlib import Path
import numpy as np

from tools.analyze_successor_flow_tail_join import join,FLOW_SHA,TAIL_SHA
from tools.diagnose_successor_price_impact_value import attach,IMPACT_SHA
from tools.diagnose_successor_conditional_flow_value import key,month_start,DAY,label

CLASSES=('TARGET_FIRST','STOP_FIRST','HORIZON_MARK')
FIELDS=('prior_pressure','signal_pressure','pressure_product','flow_component_bp','residual_bp','risk_bp')


def vector(row):
    f=row['flow_features'];i=row['impact_features']
    if i['quality']=='UNKNOWN' or any(f[k] is None for k in ('previous12_quote_balance','signal_quote_balance')):
        return None
    if i['quality']!='OBSERVED_PAST_ONLY_RESPONSE':raise ValueError('impact_quality')
    if i['signal_close']!=row['signal_close_time'] or i['fit_last_return_close']>=row['signal_close_time']:
        raise ValueError('future_feature')
    a,b=(float(f[k]) for k in ('previous12_quote_balance','signal_quote_balance'))
    entry,stop=D(str(row['reference'])),D(str(row['stop']))
    if entry<=0 or entry==stop or abs(a)>1 or abs(b)>1:raise ValueError('feature_geometry')
    values=(a,b,a*b,float(i['signed_flow_component_bp']),float(i['signed_signal_residual_bp']),
            float(abs(entry-stop)/entry*10000))
    if not all(math.isfinite(v) for v in values):raise ValueError('nonfinite_feature')
    return values


def probabilities(x,w):
    logits=x@w.T;logits-=np.max(logits,axis=1,keepdims=True)
    values=np.exp(logits);return values/values.sum(axis=1,keepdims=True)


def fit(raw,labels):
    raw=np.asarray(raw,dtype=float);labels=np.asarray(labels,dtype=int)
    if raw.ndim!=2 or raw.shape[1]!=6 or len(raw)!=len(labels) or len(raw)==0:
        raise ValueError('training_shape')
    if not np.isfinite(raw).all() or not ((labels>=0)&(labels<3)).all():raise ValueError('training_value')
    means=raw.mean(axis=0);scale=raw.std(axis=0);scale=np.where(scale==0,1.,scale)
    x=np.column_stack((np.ones(len(raw)),(raw-means)/scale));d=x.shape[1]
    # Last class is reference; pseudo-observations ensure finite intercepts even
    # when a class has no mature training outcome. They do not invent payoffs.
    x=np.vstack((x,np.tile(np.r_[1.,np.zeros(d-1)],(3,1))))
    y=np.r_[labels,np.arange(3)];one=np.eye(3)[y]
    w=np.zeros((3,d));penalty=np.r_[0.,np.ones(d-1)]
    def objective(weights):
        logits=x@weights.T;mx=logits.max(axis=1)
        logsum=mx+np.log(np.exp(logits-mx[:,None]).sum(axis=1))
        return float((logsum-logits[np.arange(len(y)),y]).sum()+.5*np.sum(weights[:2]**2*penalty))
    for iteration in range(100):
        p=probabilities(x,w)
        gradient=(p-one).T@x;gradient[:2]+=w[:2]*penalty
        flat=gradient[:2].ravel()
        if np.max(np.abs(flat))<1e-8:
            return dict(means=means.tolist(),scales=scale.tolist(),weights=w.tolist(),
                        iterations=iteration,gradient_max=float(np.max(np.abs(flat))),converged=True)
        h=np.empty((2*d,2*d))
        for a in range(2):
            for b in range(2):
                weight=p[:,a]*((1 if a==b else 0)-p[:,b])
                h[a*d:(a+1)*d,b*d:(b+1)*d]=x.T@(x*weight[:,None])
            h[a*d:(a+1)*d,a*d:(a+1)*d]+=np.diag(penalty)
        direction=np.linalg.solve(h,flat).reshape(2,d);old=objective(w)
        for n in range(40):
            trial=w.copy();trial[:2]-=direction*(.5**n)
            if objective(trial)<=old-1e-4*(.5**n)*float(flat@direction.ravel()):
                w=trial;break
        else:return dict(converged=False,reason='line_search_failed')
    return dict(converged=False,reason='iteration_limit')


def predict(model,raw):
    raw=np.asarray(raw,dtype=float)
    if raw.ndim!=1 or raw.shape!=(6,) or not np.isfinite(raw).all():raise ValueError('prediction_features')
    if not model['converged']:raise ValueError('unconverged_model')
    x=np.r_[1.,(raw-np.asarray(model['means']))/np.asarray(model['scales'])]
    return probabilities(x[None,:],np.asarray(model['weights']))[0].tolist()


def summary(rows):
    comparable=[r for r in rows if r['probabilities'] is not None and r['class_index'] is not None]
    actual=[r['observed_stress_bp'] for r in rows if r['observed_stress_bp'] is not None]
    def score(name):
        if not comparable:return None
        loss=[];brier=[]
        for r in comparable:
            p=r[name];y=r['class_index']
            loss.append(-math.log(max(p[y],1e-300)))
            brier.append(sum((v-(1 if j==y else 0))**2 for j,v in enumerate(p)))
        return dict(log_loss=math.fsum(loss)/len(loss),brier=math.fsum(brier)/len(brier))
    return dict(n=len(rows),known_cash_proxy=len(actual),unknown_cash_proxy=len(rows)-len(actual),
        comparable_predictions=len(comparable),states=dict(Counter(r['path_state'] for r in rows)),
        model_scores=score('probabilities'),baseline_scores=score('baseline_probabilities'),
        observed_stress_bp_mean=math.fsum(actual)/len(actual) if actual else None)


def analyze(rows):
    rows=sorted(rows,key=key)
    if len({key(r) for r in rows})!=len(rows):raise ValueError('duplicate_opportunity')
    for r in rows:
        vector(r)
        if r['side'] not in ('long','short'):raise ValueError('side')
        if label(r) is not None and not r['signal_close_time']<=r['capped']['exit_close_time']<=r['signal_close_time']+DAY:
            raise ValueError('label_clock')
        if r['capped']['state'] not in CLASSES and label(r) is not None:raise ValueError('unknown_payoff')
    months=sorted({month_start(r['signal_close_time']) for r in rows});models=[];predictions=[]
    for index,start in enumerate(months):
        month=datetime.fromtimestamp(start/1000,timezone.utc).strftime('%Y-%m')
        for side in ('long','short'):
            train=[r for r in rows if r['side']==side and r['signal_close_time']<=start-DAY
                and r['capped'].get('exit_close_time') is not None and r['capped']['exit_close_time']<start
                and r['capped']['state'] in CLASSES and label(r) is not None and vector(r) is not None]
            model=fit([vector(r) for r in train],[CLASSES.index(r['capped']['state']) for r in train]) if index>=2 and train else None
            counts=Counter(r['capped']['state'] for r in train)
            baseline=[(counts[c]+1)/(len(train)+3) for c in CLASSES] if train else None
            horizons=[float(r['capped']['r']) for r in train if r['capped']['state']=='HORIZON_MARK']
            horizon_mean=math.fsum(horizons)/len(horizons) if horizons else None
            models.append(dict(month=month,side=side,training_count=len(train),training_keys=[key(r) for r in train],
                latest_training_signal=max((r['signal_close_time'] for r in train),default=None),
                latest_training_label=max((r['capped']['exit_close_time'] for r in train),default=None),
                model=model,baseline_probabilities=baseline,horizon_mean_r=horizon_mean))
            for r in rows:
                if r['side']!=side or month_start(r['signal_close_time'])!=start:continue
                x=vector(r);p=predict(model,x) if model and model['converged'] and x is not None else None
                forecast=None
                if p is not None and horizon_mean is not None:
                    entry,stop,target=(D(str(r[k])) for k in ('reference','stop','target'))
                    sign=D(1 if side=='long' else -1);risk=sign*(entry-stop)
                    if risk<=0 or sign*(target-entry)<=0:raise ValueError('payoff_geometry')
                    target_r=float(sign*(target-entry)/risk)
                    forecast=(p[0]*target_r-p[1]+p[2]*horizon_mean)*float(risk/entry)*10000-10.
                state=r['capped']['state'];decision=('TRAINING_ONLY' if index<2 else 'UNAVAILABLE_FORECAST' if forecast is None
                    else 'HYPOTHETICAL_ADMIT' if forecast>0 else 'HYPOTHETICAL_REJECT')
                predictions.append(dict(identity=key(r),month=month,side=side,decision=decision,path_state=state,
                    class_index=CLASSES.index(state) if state in CLASSES and label(r) is not None else None,
                    probabilities=p,baseline_probabilities=baseline,predicted_stress_bp=forecast,observed_stress_bp=label(r)))
    groups=[]
    for month in ('ALL',*(datetime.fromtimestamp(m/1000,timezone.utc).strftime('%Y-%m') for m in months)):
        for side in ('long','short'):
            for decision in ('ALL_EVALUATION','HYPOTHETICAL_ADMIT','HYPOTHETICAL_REJECT','UNAVAILABLE_FORECAST','TRAINING_ONLY'):
                selected=[r for r in predictions if r['side']==side and (month=='ALL' or r['month']==month)
                    and (r['decision']!='TRAINING_ONLY' if decision=='ALL_EVALUATION' else r['decision']==decision)]
                groups.append(dict(month=month,side=side,decision=decision,**summary(selected)))
    return dict(models=models,predictions=predictions,groups=groups,opportunities=len(rows),features=FIELDS,
        target='ORIGINAL_24H_FIRST_PASSAGE_CLASSES_NOT_FINAL_RETURN',untouched_holdout=False,
        economic_validation=False,runtime_authority='NONE',financial_writes=0,exchange_requests=0,
        model_promoted=False,threshold_search=False,portfolio_simulated=False,observed_exchange_costs=False)


def main():
    p=argparse.ArgumentParser()
    for k in ('flow','tail','impact','contract','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();loaded={}
    for k,pin in (('flow',FLOW_SHA),('tail',TAIL_SHA),('impact',IMPACT_SHA)):
        raw=getattr(a,k).read_bytes()
        if len(raw)>64*1024**2 or hashlib.sha256(raw).hexdigest()!=pin:raise ValueError('source_pin:'+k)
        loaded[k]=json.loads(raw)
    if loaded['flow']['native_manifest_sha256']!=loaded['tail']['baseline_manifest_sha256']:raise ValueError('native_manifest')
    result=analyze(attach(join(loaded['flow']['rows'],loaded['tail']['rows']),loaded['impact']['rows']))
    result.update(input_pins=dict(flow=FLOW_SHA,tail=TAIL_SHA,impact=IMPACT_SHA),
        contract_sha256=hashlib.sha256(a.contract.read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2,allow_nan=False)
    print(json.dumps(dict(opportunities=result['opportunities'],groups=[g for g in result['groups'] if g['month']=='ALL'])))


if __name__=='__main__':main()

"""Frozen monthly past-only ridge1 source; output authority NONE."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from statistics import fmean
import numpy as np


def fit(training,cutoff):
    eligible=[r for r in training if r.get('features') is not None and r['operational_liquidity_eligible']
        and r['realized_gross_r'] is not None and r['signal_close']<cutoff-86400000
        and r['path']['exit_close'] is not None and r['path']['exit_close']<cutoff]
    if not eligible:raise ValueError('empty_training')
    if any(not r['signal_close']<r['path']['exit_close']<=r['signal_close']+86400000 for r in eligible):
        raise ValueError('invalid_training_label_clock')
    x=np.asarray([r['features'] for r in eligible],dtype=float);y=np.asarray([r['realized_gross_r'] for r in eligible])
    if x.shape!=(len(eligible),12) or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError('invalid_training_features_or_labels')
    if (y < -1-1e-10).any() or (y > 2+1e-10).any():raise ValueError('training_label_outside_geometry')
    mu=x.mean(axis=0);scale=x.std(axis=0);scale[scale==0]=1
    z=np.column_stack((np.ones(len(x)),(x-mu)/scale));penalty=np.eye(z.shape[1]);penalty[0,0]=0
    coefficients=np.linalg.solve(z.T@z+penalty,z.T@y)
    if not np.isfinite(coefficients).all():raise ValueError('nonfinite_model')
    return dict(coefficients=coefficients.tolist(),mean=mu.tolist(),scale=scale.tolist(),n=len(eligible),
        max_train_signal=max(r['signal_close'] for r in eligible),max_train_label=max(r['path']['exit_close'] for r in eligible),
        benchmark_mean_r=float(y.mean()),cutoff=cutoff,
        train_identity_sha256=hashlib.sha256(json.dumps(sorted((r['symbol'],r['side'],r['signal_close']) for r in eligible)).encode()).hexdigest())


def predict(model,features,risk_bp):
    if risk_bp<=0:raise ValueError('invalid_risk')
    x=np.asarray(features,dtype=float);mu=np.asarray(model['mean']);scale=np.asarray(model['scale'])
    estimate=float(np.dot(np.r_[1.,(x-mu)/scale],model['coefficients']))
    return dict(expected_gross_r=estimate,expected_stress_r=estimate-10/risk_bp,
        proposed_entry=estimate-10/risk_bp>0,forecast_outside_payoff_support=not -1<=estimate<=2,
        runtime_authority='NONE')


def evaluate(rows):
    models=[];output=[];groups=defaultdict(list)
    for month in ('2025-06','2025-07','2025-08','2025-09','2025-10','2025-11','2025-12','2026-01'):
        year,m=map(int,month.split('-'));cutoff=int(datetime(year,m,1,tzinfo=timezone.utc).timestamp()*1000)
        end=int(datetime(year+int(m==12),1 if m==12 else m+1,1,tzinfo=timezone.utc).timestamp()*1000)
        model=fit(rows,cutoff);models.append(dict(month=month,**model))
        for r in rows:
            if not cutoff<=r['signal_close']<end:continue
            q=dict(symbol=r['symbol'],side=r['side'],signal_close=r['signal_close'],month=month,
                proposal_status=r['proposal_status'],operational_liquidity_eligible=r['operational_liquidity_eligible'])
            if r.get('features') is None:q['decision']='UNAVAILABLE'
            elif not r['operational_liquidity_eligible']:q['decision']='LIQUIDITY_INELIGIBLE'
            else:
                q.update(predict(model,r['features'],r['risk_bp']),realized_gross_r=r['realized_gross_r'],
                    realized_stress_r=r['realized_stress_r'],path_state=r['path']['state'],
                    realized_stress_bp=r['path']['stress_bp'],realized_gross_bp=r['path']['gross_bp'],
                    benchmark_mean_r=model['benchmark_mean_r'])
                q['decision']='PROPOSED' if q['proposed_entry'] else 'NOT_PROPOSED'
            output.append(q)
            for scope in (month,'ALL'):groups[(scope,r['side'],q['decision'])].append(q)
    summary=[]
    for (month,side,decision),rs in sorted(groups.items()):
        known=[r for r in rs if r.get('realized_gross_r') is not None]
        summary.append(dict(month=month,side=side,decision=decision,n=len(rs),known=len(known),unknown=len(rs)-len(known),
            path_states=dict(Counter(r.get('path_state','UNMEASURED_DECISION') for r in rs)),
            mean_gross_r=fmean(r['realized_gross_r'] for r in known) if known else None,
            mean_stress_r=fmean(r['realized_stress_r'] for r in known) if known else None,
            mean_gross_bp=fmean(r['realized_gross_bp'] for r in known) if known else None,
            mean_stress_bp=fmean(r['realized_stress_bp'] for r in known) if known else None,
            forecast_mse=fmean((r['expected_gross_r']-r['realized_gross_r'])**2 for r in known) if known else None,
            benchmark_mse=fmean((r['benchmark_mean_r']-r['realized_gross_r'])**2 for r in known) if known else None))
    clock_groups=defaultdict(list)
    for r in output:
        if r['decision']=='PROPOSED':clock_groups[(r['symbol'],r['signal_close'])].append(r)
    return dict(models=models,predictions=output,summary=summary,
        dual_direction_positive_forecast_clocks=sum(len(rs)==2 for rs in clock_groups.values()),
        forecast_outside_payoff_support_count=sum(r.get('forecast_outside_payoff_support',False) for r in output),
        runtime_authority='NONE',economic_validation=False,portfolio_simulated=False,untouched_holdout=False,
        exchange_requests=0,financial_writes=0)


def main():
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    raw=(a.directory/'manifest.json').read_bytes();manifest=json.loads(raw)
    if not manifest['complete'] or len(manifest['files'])!=10:raise ValueError('incomplete_scope')
    rows=[];seen=set()
    for item in manifest['files']:
        body=(a.directory/(item['symbol']+'.json')).read_bytes()
        if hashlib.sha256(body).hexdigest()!=item['sha256']:raise ValueError('dataset_pin')
        data=json.loads(body)
        if data['symbol']!=item['symbol'] or len(data['rows'])!=14322:raise ValueError('dataset_scope')
        for row in data['rows']:
            key=(row['symbol'],row['side'],row['signal_close'])
            if key in seen:raise ValueError('duplicate_identity')
            seen.add(key);rows.append(row)
    result=evaluate(rows);result.update(arms=len(rows),dataset_manifest_sha256=hashlib.sha256(raw).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,separators=(',',':'))
    print(json.dumps(dict(arms=len(rows),summary=[s for s in result['summary'] if s['month']=='ALL'],
        dual_direction_positive_forecast_clocks=result['dual_direction_positive_forecast_clocks'])))


if __name__=='__main__':main()

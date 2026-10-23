"""Independent sealed-corpus clocks, model membership and prediction arithmetic."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import numpy as np


def verify(directory,result_path):
    manifest=json.loads((directory/'manifest.json').read_bytes());source={}
    if not manifest['complete'] or len(manifest['files'])!=10:raise ValueError('scope')
    for item in manifest['files']:
        body=(directory/(item['symbol']+'.json')).read_bytes()
        if hashlib.sha256(body).hexdigest()!=item['sha256']:raise ValueError('dataset_pin')
        rows=json.loads(body)['rows']
        if len(rows)!=14322:raise ValueError('arm_count')
        for row in rows:
            key=(row['symbol'],row['side'],row['signal_close'])
            if key in source:raise ValueError('duplicate_arm')
            source[key]=row
    result=json.loads(result_path.read_bytes());models={m['month']:m for m in result['models']}
    if len(models)!=8 or result['arms']!=143220 or len(result['predictions'])!=117600:raise ValueError('evaluation_scope')
    model_checks=[]
    for month,m in models.items():
        cutoff=m['cutoff'];train=[r for r in source.values() if r.get('features') is not None
            and r['operational_liquidity_eligible'] and r['realized_gross_r'] is not None
            and r['signal_close']<cutoff-86400000 and r['path']['exit_close']<cutoff]
        identities=sorted((r['symbol'],r['side'],r['signal_close']) for r in train)
        if len(train)!=m['n'] or hashlib.sha256(json.dumps(identities).encode()).hexdigest()!=m['train_identity_sha256']:
            raise ValueError('training_membership')
        if max(r['signal_close'] for r in train)!=m['max_train_signal'] or max(r['path']['exit_close'] for r in train)!=m['max_train_label']:
            raise ValueError('training_clock_metadata')
        x=np.asarray([r['features'] for r in train]);y=np.asarray([r['realized_gross_r'] for r in train])
        mean=x.mean(axis=0);scale=x.std(axis=0);scale[scale==0]=1
        if not np.allclose(mean,m['mean'],atol=1e-12,rtol=1e-12) or not np.allclose(scale,m['scale'],atol=1e-12,rtol=1e-12):
            raise ValueError('training_scaling')
        z=np.column_stack((np.ones(len(x)),(x-mean)/scale));penalty=np.eye(13);penalty[0,0]=0
        left=(z.T@z+penalty)@np.asarray(m['coefficients']);right=z.T@y
        if not np.allclose(left,right,atol=1e-8,rtol=1e-9):raise ValueError('ridge_normal_equation')
        model_checks.append(dict(month=month,n=len(train),cutoff=cutoff,max_signal=m['max_train_signal'],max_label=m['max_train_label']))
    decisions={};seen=set();out_of_support=0
    for row in result['predictions']:
        key=(row['symbol'],row['side'],row['signal_close'])
        if key in seen:raise ValueError('duplicate_prediction')
        seen.add(key);r=source[key];m=models[row['month']]
        if r.get('features') is None:expected='UNAVAILABLE'
        elif not r['operational_liquidity_eligible']:expected='LIQUIDITY_INELIGIBLE'
        else:
            estimate=m['coefficients'][0]+sum((x-mu)/scale*w for x,mu,scale,w in
                zip(r['features'],m['mean'],m['scale'],m['coefficients'][1:]))
            stress=estimate-10/r['risk_bp'];expected='PROPOSED' if stress>0 else 'NOT_PROPOSED'
            if not math.isclose(estimate,row['expected_gross_r'],rel_tol=1e-10,abs_tol=1e-10) or not math.isclose(stress,row['expected_stress_r'],rel_tol=1e-10,abs_tol=1e-10):
                raise ValueError('prediction_arithmetic')
            if row['realized_gross_r']!=r['realized_gross_r'] or row['realized_stress_r']!=r['realized_stress_r'] or row['path_state']!=r['path']['state']:
                raise ValueError('outcome_identity')
            flag=not -1<=estimate<=2
            if flag!=row['forecast_outside_payoff_support']:raise ValueError('support_flag')
            out_of_support+=flag
        if row['decision']!=expected:raise ValueError('decision_identity')
        k=row['side']+':'+expected;decisions[k]=decisions.get(k,0)+1
    if out_of_support!=result['forecast_outside_payoff_support_count']:raise ValueError('support_count')
    return dict(arms=len(source),predictions=len(seen),models=model_checks,decisions=decisions,
        forecast_outside_payoff_support_count=out_of_support,
        source_manifest_sha256=hashlib.sha256((directory/'manifest.json').read_bytes()).hexdigest(),
        result_sha256=hashlib.sha256(result_path.read_bytes()).hexdigest(),
        verification='PASS',raw_feature_or_path_independent_replay=False,economic_validation=False,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('result',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    result=verify(a.directory,a.result);result['verifier_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(result))


if __name__=='__main__':main()

"""Full saved-source probability/payoff replay, no optimizer or venue IO."""
import argparse
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib
import json
import math
from pathlib import Path
from tools.analyze_successor_flow_tail_join import join,FLOW_SHA,TAIL_SHA
from tools.diagnose_successor_price_impact_value import attach,IMPACT_SHA
from tools.diagnose_successor_path_probability import CLASSES,vector
from tools.diagnose_successor_conditional_flow_value import key,month_start,DAY,label


def main():
    parser=argparse.ArgumentParser()
    for name in ('flow','tail','impact','local','nas','output'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();raw={k:getattr(args,k).read_bytes() for k in ('flow','tail','impact','local','nas')}
    hashes={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()};data={k:json.loads(v) for k,v in raw.items()}
    for k,pin in (('flow',FLOW_SHA),('tail',TAIL_SHA),('impact',IMPACT_SHA)):
        if hashes[k]!=pin:raise ValueError('source_pin')
    deltas=[]
    def compare(a,b,path=''):
        if type(a)!=type(b):raise ValueError('platform_type:'+path)
        if isinstance(a,dict):
            if a.keys()!=b.keys():raise ValueError('platform_keys')
            for k in a:compare(a[k],b[k],path+'/'+k)
        elif isinstance(a,list):
            if len(a)!=len(b):raise ValueError('platform_count')
            for i,(x,y) in enumerate(zip(a,b)):compare(x,y,path+'/'+str(i))
        elif isinstance(a,float):
            # Raw observed payoff and group means must be bit-for-bit same;
            # only statistical optimizer/probability outputs have a tolerance.
            if 'observed_stress_bp' in path and a!=b:raise ValueError('observed_payoff_platform')
            if not math.isfinite(a) or not math.isfinite(b) or abs(a-b)>1e-8:raise ValueError('statistics_platform')
            if a!=b:deltas.append(dict(path=path,absolute_difference=abs(a-b)))
        elif a!=b:raise ValueError('platform_identity_decision:'+path)
    compare(data['local'],data['nas']);result=data['nas']
    rows=attach(join(data['flow']['rows'],data['tail']['rows']),data['impact']['rows']);mapped={key(r):r for r in rows}
    seen=set();replayed=[]
    for m in result['models']:
        start=int(datetime.fromisoformat(m['month']+'-01').replace(tzinfo=timezone.utc).timestamp()*1000)
        train=[r for r in rows if r['side']==m['side'] and r['signal_close_time']<=start-DAY
            and r['capped'].get('exit_close_time') is not None and r['capped']['exit_close_time']<start
            and r['capped']['state'] in CLASSES and label(r) is not None and vector(r) is not None]
        # Sorted original population order is authoritative; saved train keys
        # must be precisely the causal set, not just individually past-dated.
        expected=sorted([list(key(r)) for r in train])
        if sorted(m['training_keys'])!=expected or len(train)!=m['training_count']:raise ValueError('training_set')
        c=Counter(r['capped']['state'] for r in train)
        baseline=[(c[s]+1)/(len(train)+3) for s in CLASSES] if train else None
        if baseline!=m['baseline_probabilities']:raise ValueError('baseline_frequency')
        horizon=[float(r['capped']['r']) for r in train if r['capped']['state']=='HORIZON_MARK']
        mean=math.fsum(horizon)/len(horizon) if horizon else None
        if mean!=m['horizon_mean_r']:raise ValueError('horizon_payoff')
        model=m['model']
        if model and (not model['converged'] or model['gradient_max']>=1e-8):raise ValueError('optimizer_convergence')
        for p in [p for p in result['predictions'] if p['month']==m['month'] and p['side']==m['side']]:
            identity=tuple(p['identity'])
            if identity in seen or identity not in mapped:raise ValueError('prediction_population')
            seen.add(identity);r=mapped[identity]
            if month_start(r['signal_close_time'])!=start or p['observed_stress_bp']!=label(r) or p['path_state']!=r['capped']['state']:
                raise ValueError('label_identity')
            x=vector(r);probs=None
            if model and x is not None:
                scaled=[1.,*((v-a)/b for v,a,b in zip(x,model['means'],model['scales']))]
                logits=[math.fsum(a*b for a,b in zip(w,scaled)) for w in model['weights']]
                values=[math.exp(v-max(logits)) for v in logits];total=math.fsum(values)
                probs=[v/total for v in values]
            if probs is None:
                if p['probabilities'] is not None:raise ValueError('invented_probability')
            elif any(abs(a-b)>1e-12 for a,b in zip(probs,p['probabilities'])) or abs(sum(probs)-1)>1e-12:
                raise ValueError('probability_arithmetic')
            forecast=None
            if probs is not None and mean is not None:
                entry,stop,target=(D(str(r[k])) for k in ('reference','stop','target'))
                sign=D(1 if r['side']=='long' else -1);risk=sign*(entry-stop)
                forecast=(probs[0]*float(sign*(target-entry)/risk)-probs[1]+probs[2]*mean)*float(risk/entry)*10000-10.
            if (forecast is None)!=(p['predicted_stress_bp'] is None):raise ValueError('forecast_missingness')
            if forecast is not None and abs(forecast-p['predicted_stress_bp'])>1e-8:raise ValueError('forecast_arithmetic')
            expected_decision=('TRAINING_ONLY' if model is None and m['month'] in sorted({v['month'] for v in result['models']})[:2]
                else 'UNAVAILABLE_FORECAST' if forecast is None else 'HYPOTHETICAL_ADMIT' if forecast>0 else 'HYPOTHETICAL_REJECT')
            if p['decision']!=expected_decision:raise ValueError('decision_arithmetic')
            replayed.append(identity)
    if seen!=set(mapped) or len(replayed)!=6401:raise ValueError('full_population')
    proof=dict(input_hashes=hashes,all6401_source_label_and_probability_forecast_replayed=True,
        all_training_memberships_causal_exact=True,all_platform_identities_decisions_observed_payoffs_exact=True,
        statistical_platform_tolerance=1e-8,max_statistical_difference=max((d['absolute_difference'] for d in deltas),default=0),
        platform_float_differences=len(deltas),probability_replay_tolerance=1e-12,
        untouched_holdout=False,actual_fee_validation=False,economic_validation=False,financial_writes=0,exchange_requests=0)
    with args.output.open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()

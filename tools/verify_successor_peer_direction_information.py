"""Independent all-row oracle: majority peer signs and visible-label counts."""
import argparse
from collections import defaultdict,Counter
from decimal import Decimal as D
import hashlib
import json
import math
from pathlib import Path


def verify(archive,result):
    histories=archive['histories'];symbols=sorted(histories)
    if len(symbols)!=522 or result['symbols']!=522 or len(result['records'])!=45414:
        raise ValueError('whole_scope')
    n=len(histories[symbols[0]])
    clocks=[r['close_time'] for r in histories[symbols[0]]]
    issues=[max(histories[s][i]['received_at_ms'] for s in symbols) for i in range(n)]
    directions={s:[None]+[(D(str(h[i]['close']))>D(str(h[i-1]['close'])))-
                          (D(str(h[i]['close']))<D(str(h[i-1]['close']))) for i in range(1,n)]
                for s,h in histories.items()}
    market={s:[None]*n for s in symbols}
    for i in range(1,n):
        counts=Counter(directions[s][i] for s in symbols)
        # Fixed522 universe ->521 peers -> exact odd-median sign is majority,
        # independent of the production sorted-ratio removal implementation.
        for s in symbols:
            up=counts[1]-int(directions[s][i]==1);down=counts[-1]-int(directions[s][i]==-1)
            market[s][i]=1 if up>=261 else -1 if down>=261 else 0
    indexed={(r[0],r[1]):r for r in result['records']}
    if len(indexed)!=45414:raise ValueError('duplicate_forecast_identity')
    score_blocks=defaultdict(lambda:{'own':[],'augmented':[]});statuses=Counter();classes=Counter()
    for s in symbols:
        baseline=defaultdict(lambda:[0,0,0]);augmented=defaultdict(lambda:[0,0,0])
        for i in range(n):
            if i>=3 and clocks[i]>issues[i-1]:
                j=i-1;key=(directions[s][j-1],directions[s][j]);y=directions[s][i]+1
                if histories[s][i]['received_at_ms']>issues[i]:raise ValueError('unseen_training_label')
                baseline[key][y]+=1;augmented[(*key,market[s][j])][y]+=1
            if i<2:
                expected=[s,clocks[i],issues[i],None,directions[s][i],market[s][i],None,None,None,None,'WARMUP_PRICE_HISTORY']
            else:
                key=(directions[s][i-1],directions[s][i]);b=list(baseline[key]);a=list(augmented[(*key,market[s][i])])
                if i+1==n:y=None;received=None;status='RIGHT_CENSORED_NEXT_DIRECTION'
                elif clocks[i+1]<=issues[i]:y=None;received=None;status='PRE_VISIBLE_TARGET_CLOCK_UNKNOWN'
                else:y=directions[s][i+1];received=histories[s][i+1]['received_at_ms'];status='KNOWN_NEXT_DIRECTION'
                expected=[s,clocks[i],issues[i],*key,market[s][i],b,a,y,received,status]
                if y is not None:
                    classes[str(y)]+=1
                    for name,count in (('own',b),('augmented',a)):
                        p=[(v+.5)/(sum(count)+1.5) for v in count]
                        score_blocks[clocks[i]][name].append((-math.log(p[y+1]),sum((v-int(k==y+1))**2 for k,v in enumerate(p))))
            if indexed[(s,clocks[i])]!=expected:raise ValueError('original_feature_count_or_label_mismatch:'+s+':'+str(i))
            statuses[expected[-1]]+=1
    summary=result['summary']
    if dict(statuses)!=summary['status_counts'] or dict(classes)!=summary['class_counts']:
        raise ValueError('denominator_or_class_count')
    def score(values):return dict(log_loss=math.fsum(v[0] for v in values)/len(values),
                                  brier=math.fsum(v[1] for v in values)/len(values))
    recomputed=[];all_values={'own':[],'augmented':[]};maximum=0.
    for close,block in sorted(score_blocks.items()):
        recomputed.append(dict(close_time=close,n=len(block['own']),scores={k:score(v) for k,v in block.items()}))
        for key,vals in block.items():all_values[key].extend(vals)
    if len(recomputed)!=len(summary['per_close']):raise ValueError('clock_denominator')
    for original,new in zip(summary['per_close'],recomputed):
        if (original['close_time'],original['n'])!=(new['close_time'],new['n']):raise ValueError('score_block_identity')
        for name in ('own','augmented'):
            for field in ('log_loss','brier'):
                maximum=max(maximum,abs(original['scores'][name][field]-new['scores'][name][field]))
    for name,values in all_values.items():
        new=score(values)
        for field in ('log_loss','brier'):maximum=max(maximum,abs(summary['scores'][name][field]-new[field]))
    if maximum>1e-12:raise ValueError('statistical_score_disagreement')
    return dict(all45414_features_counts_statuses_exact=True,all43848_known_labels_exact=True,
        exact_counts_use_only_prior_observed_labels=True,independent_majority_peer_signs_exact=True,
        all84_score_blocks_recomputed=True,max_statistical_score_difference=maximum,
        score_tolerance=1e-12,financial_values_not_compared_with_tolerance=True,economic_validation=False)


def main():
    parser=argparse.ArgumentParser()
    for key in ('archive','nas','local','output'):parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args();a=args.nas.read_bytes();b=args.local.read_bytes();result=json.loads(a)
    if a!=b:raise ValueError('full_platform_bytes')
    archive=args.archive.read_bytes()
    if hashlib.sha256(archive).hexdigest()!=result['archive_sha256']:raise ValueError('archive_pin')
    proof=verify(json.loads(archive),result)
    proof.update(full_platform_bytes_equal=True,result_sha256=hashlib.sha256(a).hexdigest(),
        archive_sha256=result['archive_sha256'],contract_sha256=result['contract_sha256'],
        implementation_sha256=result['implementation_sha256'])
    with args.output.open('x',encoding='utf-8',newline='\n') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()

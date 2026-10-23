"""Retained-cohort geometry join, not admission/economic success evidence."""
from collections import Counter,defaultdict
import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from research_lab.cpc_successor_v1 import formation_motif_v3 as m


def measure(row):
    p=row['pattern'];cutoff=p['as_of_ms'];signal=p['signal_close_time']
    bars=sorted((b for b in row['causal_pre_bars'] if b['close_time']<=signal),key=lambda b:b['close_time'])
    if not bars or bars[-1]['close_time']!=signal:raise ValueError('signal_prefix_missing')
    if set(row['conflicting_close_times']).intersection(b['close_time'] for b in bars):raise ValueError('causal_price_conflict')
    s=m.create(row['symbol']);births=[]
    for b in bars:
        if b['received_at_ms']>cutoff:raise ValueError('post_cutoff_receipt')
        s=m.advance(s,b,as_of_ms=cutoff)
        if s.event=='FOUR_TURN_FORMATION_OBSERVED_NOT_ECONOMICALLY_QUALIFIED':births.append(m.evidence(s))
    observed=m.evidence(s);f=observed['formation']
    relation=('NO_OBSERVED_FOUR_TURN_FORMATION' if f is None else
              'FAILED_ATTEMPT' if f['failed_at'] is not None else
              'INSIDE_FORMATION_NO_CROSS' if f['first_cross'] is None else
              'FORMATION_CROSS_OPPOSES_NATIVE_SIDE' if f['side']!=row['side'] else
              'FIRST_FORMATION_CROSS_AT_NATIVE_SIGNAL' if f['first_cross']==signal else
              'OLDER_FORMATION_CROSS_BEFORE_NATIVE_SIGNAL')
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],net=row['net'],
        native_signal=signal,native_route=p['route'],relation=relation,observed=observed,births=births,
        source_role='RETAINED_CAUSAL_PRICE_PREFIX_NOT_CONTINUOUS_AUTHENTICATED_WORKER_OR_ECONOMIC_REPLAY')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--original',type=Path,required=True);parser.add_argument('--later',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);a=parser.parse_args()
    rows=[];unknown=[];hashes={}
    for label,path in (('original100',a.original),('later15',a.later)):
        raw=path.read_bytes()
        if len(raw)>16*1024**2:raise ValueError('retained_source_bound')
        hashes[label]=hashlib.sha256(raw).hexdigest()
        source=json.loads(raw)
        if len(source['rows'])!=(100 if label=='original100' else 15):raise ValueError('full_declared_cohort_required')
        for r in source['rows']:
            try:rows.append(dict(cohort=label,**measure(r)))
            except (ValueError,TypeError,KeyError) as exc:unknown.append(dict(cohort=label,candidate=r.get('candidate'),reason=str(exc)))
    groups=defaultdict(list)
    for r in rows:groups[(r['cohort'],r['relation'])].append(r)
    report=dict(rows=rows,unknown=unknown,source_hashes=hashes,groups=[dict(cohort=k[0],relation=k[1],n=len(v),
        outcomes=dict(Counter(r['outcome'] for r in v)),actual_existing_net=str(sum((Decimal(r['net']) for r in v),Decimal(0)))) for k,v in sorted(groups.items())],
        implementation_sha256=hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest(),exchange_requests=0,financial_writes=0,
        economic_validation=False,entry_filter=False,policy_changed=False)
    with a.output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    print(json.dumps(dict(rows=len(rows),unknown=unknown,groups=report['groups'])))


if __name__=='__main__':main()

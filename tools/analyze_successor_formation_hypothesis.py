"""Equal-horizon descriptive hypothesis; never an optimized or live gate."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import mean,median
from tools.continue_successor_formation_cohort import module as cohort_module
from tools.analyze_successor_unselected_formation import load_source
module=cohort_module


def label(features):
    if features is None:return 'UNKNOWN_ENTRY_FEATURES'
    c=features['formation_tr_over_prior'];v=features['signal_volume_over_formation']
    if c is None or v is None:return 'UNKNOWN_TR_OR_VOLUME'
    if c==1 or v==1:return 'EQUALITY_NOT_GROUPED_AS_EXPANSION_OR_COMPRESSION'
    return ('COMPRESSED' if c<1 else 'NOT_COMPRESSED')+'_'+('VOLUME_EXPANDED' if v>1 else 'VOLUME_NOT_EXPANDED')


def analyze(cohort,sources):
    cohort_module.validate(cohort);prices={};conflicts=set()
    for source in sources:
        for symbol,receipts in source['histories'].items():
            for raw in receipts:
                bar=module.Bar.parse(raw);key=(symbol,bar.close_time)
                if key in prices and prices[key]!=bar:conflicts.add(key)
                prices[key]=bar
    rows=[];unknown=[]
    for key,event in cohort['events'].items():
        entry=event['entry'];raw=entry['signal_receipt'];at=raw['close_time'];symbol=entry['symbol']
        clocks=[at+i*module.FIVE for i in (1,2,3)]
        if any((symbol,t) in conflicts for t in clocks):
            unknown.append(dict(event_id=key,reason='forward_price_conflict'));continue
        if any((symbol,t) not in prices for t in clocks):
            unknown.append(dict(event_id=key,reason='less_than_three_observed_bars'));continue
        owner=module.discovery.restore(entry['entry_owner'],as_of_ms=at);range_=owner.active
        signal=module.Bar.parse(raw);post=[prices[(symbol,t)] for t in clocks]
        path=module.economics.followup(range_,signal,[vars(b) for b in post])
        sign=1 if range_.side=='long' else -1;width=range_.upper.price-range_.lower.price
        rows.append(dict(event_id=key,symbol=symbol,side=range_.side,entry_sha256=event['entry_sha256'],
            hypothesis=label(entry['features']),horizon_bars=3,horizon_end=clocks[-1],
            signed_close_move_range_width=sign*(post[-1].close-signal.close)/width,
            mfe_range_width=path['mfe_range_width'],mae_range_width=path['mae_range_width'],
            closed_return_inside=path['first_closed_return_inside'] is not None))
    groups=[]
    for side in ('all','long','short'):
        for name in sorted({r['hypothesis'] for r in rows}):
            selected=[r for r in rows if r['hypothesis']==name and (side=='all' or r['side']==side)]
            if not selected:continue
            groups.append(dict(side=side,hypothesis=name,count=len(selected),
                favorable_directional_close=sum(r['signed_close_move_range_width']>0 for r in selected),
                closed_return_inside=sum(r['closed_return_inside'] for r in selected),
                mean_signed_move_width=mean(r['signed_close_move_range_width'] for r in selected),
                median_mfe_width=median(r['mfe_range_width'] for r in selected),
                median_mae_width=median(r['mae_range_width'] for r in selected)))
    return dict(rows=rows,unavailable=unknown,groups=groups,comparables=len(rows),
        entry_events=len(cohort['events']),horizon='EXACT_THREE_CLOSED_PUBLIC_5M_BARS',
        scope='DESCRIPTIVE_EQUAL_HORIZON_PRICE_FACTS_NOT_FILLS_R_PNL_OR_EDGE_PROOF',
        thresholds_searched=False,positions_or_orders=0,economic_validation=False,
        runtime_authority='NONE',execution_authority='NONE')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cohort',type=Path);p.add_argument('first',type=Path)
    p.add_argument('next',type=Path);p.add_argument('contracts',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--hypothesis-contract',type=Path,required=True);args=p.parse_args()
    if args.output.exists():raise ValueError('new_immutable_output_required')
    raw=args.cohort.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('cohort_bound')
    cohort=json.loads(raw);sources=[];hashes=[]
    for path in (args.first,args.next):
        value,sha,contracts=load_source(path,args.contracts)
        if contracts!=cohort['contracts']:raise ValueError('source_contract_mismatch')
        sources.append(value);hashes.append(sha)
    if hashes!=[s['source_sha256'] for s in cohort['source_chain']]:raise ValueError('source_chain_mismatch')
    result=analyze(cohort,sources);result['source_hashes']=hashes
    result['cohort_sha256']=hashlib.sha256(raw).hexdigest()
    result['hypothesis_contract_sha256']=hashlib.sha256(args.hypothesis_contract.read_bytes()).hexdigest()
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','unavailable')}))

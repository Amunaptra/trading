"""Causal selected/wait formation contrasts; no fitted rule or payoff inputs."""
import argparse,gzip,hashlib,json
from collections import Counter,defaultdict
from decimal import Decimal as D
from pathlib import Path
from statistics import mean
from tools.analyze_successor_selection_paths import INVENTORY_SHA,CACHE_SHA,fetch,FIVE

FEATURES=('signed_base_return','signed_base_efficiency','signed_first_cross_return','signed_post_cross_return')

def measure(control,obs):
    p=control['result'];side=control['side'];base=p['base_close_time'];first=p['first_breakout_close_time'];signal=p['signal_close_time'];cutoff=p['as_of_ms']
    if side not in ('long','short') or any(type(t)is not int or t%FIVE!=FIVE-1 for t in (base,first,signal)):
        raise ValueError('original_clock_or_side')
    if not base<first<=signal<cutoff or signal!=control['close_time']:raise ValueError('original_phase_order')
    sign=D(1 if side=='long' else -1);s=control['symbol']
    values=[fetch(obs,s,t,cutoff) for t in range(base-11*FIVE,base+1,FIVE)]
    cross=fetch(obs,s,first,cutoff);prior=fetch(obs,s,first-FIVE,cutoff);current=fetch(obs,s,signal,cutoff)
    reference=D(str(p['signal_reference']))
    if abs(current-reference)>reference*D('1e-12'):raise ValueError('original_reference_mismatch')
    distance=sum((abs(b-a) for a,b in zip(values,values[1:])),D(0))
    return dict(quality='COMPLETE_CAUSAL_CLOSE_PHASE',first_base_close=base-11*FIVE,last_base_close=base,
        receipt_cutoff=cutoff,features=dict(signed_base_return=str(sign*(values[-1]/values[0]-1)),
        signed_base_efficiency=str(sign*(values[-1]-values[0])/distance) if distance else None,
        signed_first_cross_return=str(sign*(cross/prior-1)),signed_post_cross_return=str(sign*(current/cross-1))))

def contrasts(rows):
    cells=defaultdict(lambda:defaultdict(list))
    for r in rows:
        k=(r['close_time'],r['side'],r['route'],json.dumps(r['versions'],sort_keys=True))
        cells[k][r['status']].append(r)
    output=[]
    for feature in FEATURES:
        paired=[];excluded=Counter()
        for k,groups in sorted(cells.items()):
            if 'ENTRY_WINDOW_OBSERVED' not in groups or 'WAIT_GEOMETRY' not in groups:
                excluded['one_group_not_observed']+=1;continue
            a,b=groups['ENTRY_WINDOW_OBSERVED'],groups['WAIT_GEOMETRY']
            if any(r['phase'].get('features',{}).get(feature) is None for r in a+b):
                excluded['original_cell_feature_incomplete']+=1;continue
            av=mean(D(r['phase']['features'][feature]) for r in a);bv=mean(D(r['phase']['features'][feature]) for r in b)
            paired.append(dict(close_time=k[0],side=k[1],route=k[2],versions=json.loads(k[3]),
                selected_count=len(a),waiting_count=len(b),selected_mean=str(av),waiting_mean=str(bv),difference=str(av-bv)))
        splits=[]
        for side in ('long','short'):
            for route in ('CLOSED_5M_BREAKOUT','CLOSED_5M_RETEST_RECLAIM'):
                sub=[c for c in paired if c['side']==side and c['route']==route]
                splits.append(dict(side=side,route=route,cells=len(sub),selected_mean=str(mean(D(c['selected_mean']) for c in sub)) if sub else None,
                    waiting_mean=str(mean(D(c['waiting_mean']) for c in sub)) if sub else None,
                    mean_difference=str(mean(D(c['difference']) for c in sub)) if sub else None))
        output.append(dict(feature=feature,cells=paired,excluded=dict(excluded),splits=splits))
    return output

def analyze(inventory,obs):
    rows=[]
    for c in inventory['patterns']:
        p=c['result']
        if p.get('pattern_observed') is not True:continue
        if p['status'] not in ('ENTRY_WINDOW_OBSERVED','WAIT_GEOMETRY'):raise ValueError('original_status')
        if p['route'] not in ('CLOSED_5M_BREAKOUT','CLOSED_5M_RETEST_RECLAIM'):raise ValueError('original_route')
        try:phase=measure(c,obs)
        except (ValueError,KeyError) as exc:phase=dict(quality='UNKNOWN',reason=str(exc))
        rows.append(dict(candidate=c['candidate_id'],symbol=c['symbol'],side=c['side'],close_time=c['close_time'],
                         route=p['route'],status=p['status'],versions=c['versions'],phase=phase))
    if len(rows)!=2286:raise ValueError('full_original_denominator')
    return dict(rows=rows,quality=dict(Counter(r['phase']['quality'] for r in rows)),contrasts=contrasts(rows))

def main():
    p=argparse.ArgumentParser()
    for name in ('inventory','cache','contract','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    if a.inventory.stat().st_size>512*1024**2 or a.cache.stat().st_size>10*1024**2:raise ValueError('input_bound')
    for name,h in (('inventory',INVENTORY_SHA),('cache',CACHE_SHA)):
        if hashlib.sha256(getattr(a,name).read_bytes()).hexdigest()!=h:raise ValueError('pinned_'+name)
    inv=json.loads(a.inventory.read_bytes())
    with gzip.open(a.cache,'rb') as f:raw=f.read(128*1024**2+1)
    if len(raw)>128*1024**2:raise ValueError('decoded_cache_bound')
    cache=json.loads(raw);del raw
    if cache['proof']['captured_head']!=inv['proof']['captured_head']:raise ValueError('different_captured_head')
    obs={s:{int(t):v for t,v in clocks.items()} for s,clocks in cache['observations'].items()}
    result=dict(schema='SuccessorSelectedFormationV1',runtime_authority='NONE',economic_cure='OPEN',
        input_hashes=dict(inventory=INVENTORY_SHA,cache=CACHE_SHA,contract=hashlib.sha256(a.contract.read_bytes()).hexdigest()),**analyze(inv,obs))
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps(dict(quality=result['quality'],contrasts=[{k:v for k,v in c.items() if k!='cells'} for c in result['contrasts']])))

if __name__=='__main__':main()

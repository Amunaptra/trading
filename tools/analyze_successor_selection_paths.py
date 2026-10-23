"""Frozen native selected/wait controls; fixed public paths, no trade authority."""
import argparse,gzip,hashlib,json
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
from statistics import mean,median
from tools.analyze_successor_entry_breadth import price

INVENTORY_SHA='de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c'
CACHE_SHA='897715a82d0d97b436a373f578fae1dcf9cbc44403e0c3e6adb9777afbe02822'
FIVE=300000

def number(x):
    if isinstance(x,bool):raise ValueError('boolean_price')
    value=D(str(x))
    if not value.is_finite() or value<=0:raise ValueError('invalid_price')
    return value

def fetch(obs,symbol,clock,cutoff):
    value,reason=price(obs.get(symbol,{}).get(clock,[]),cutoff)
    if reason:raise ValueError(reason+':'+str(clock))
    return number(value)

def measure(control,obs):
    p=control['result'];at=p['signal_close_time'];cutoff=p['as_of_ms'];s=control['symbol']
    if control['side'] not in ('long','short') or type(at) is not int or at%FIVE!=FIVE-1 or at!=control['close_time'] or cutoff<=at:
        raise ValueError('original_signal_clock_identity')
    reference=number(p['signal_reference']);actual=fetch(obs,s,at,cutoff)
    if abs(reference-actual)>reference*D('1e-12'):raise ValueError('original_reference_mismatch')
    sign=D(1 if control['side']=='long' else -1)
    values=[fetch(obs,s,at+i*FIVE,2**63-1) for i in range(1,25)]
    return dict(quality='COMPLETE_CLOSED_PUBLIC_PATH',bars=24,end=at+24*FIVE,
                signed_fraction=str(sign*(values[-1]/reference-1)))

def stats(rows):
    values=[D(r['path']['signed_fraction']) for r in rows if r['path']['quality']=='COMPLETE_CLOSED_PUBLIC_PATH']
    return dict(denominator=len(rows),complete=len(values),unknown=len(rows)-len(values),
                mean=str(mean(values)) if values else None,median=str(median(values)) if values else None,
                negative=sum(v<0 for v in values),positive=sum(v>0 for v in values),
                unknown_reasons=dict(Counter(r['path'].get('reason','UNKNOWN') for r in rows if r['path']['quality']!='COMPLETE_CLOSED_PUBLIC_PATH')))

def paired(rows,field,selected,waiting):
    cells=defaultdict(lambda:defaultdict(list))
    for r in rows:
        if r[field] not in (selected,waiting):continue
        key=(r['close_time'],r['side'],json.dumps(r['versions'],sort_keys=True))
        cells[key][r[field]].append(r)
    complete=[];omitted=Counter()
    for key,groups in sorted(cells.items()):
        if selected not in groups or waiting not in groups:omitted['one_group_not_observed']+=1;continue
        a,b=stats(groups[selected]),stats(groups[waiting])
        if a['unknown'] or b['unknown']:omitted['cell_has_incomplete_original_paths']+=1;continue
        complete.append(dict(close_time=key[0],side=key[1],versions=json.loads(key[2]),selected=a,waiting=b,
                             mean_difference=str(D(a['mean'])-D(b['mean']))))
    splits=[]
    for side in ('all','long','short'):
        subset=[c for c in complete if side=='all' or c['side']==side]
        splits.append(dict(side=side,cells=len(subset),
                          selected_mean=str(mean(D(c['selected']['mean']) for c in subset)) if subset else None,
                          waiting_mean=str(mean(D(c['waiting']['mean']) for c in subset)) if subset else None,
                          mean_difference=str(mean(D(c['mean_difference']) for c in subset)) if subset else None,
                          selected_better=sum(D(c['mean_difference'])>0 for c in subset)))
    daily=[]
    dates={datetime.fromtimestamp(c['close_time']/1000,timezone.utc).date().isoformat() for c in complete}
    for date in sorted(dates):
        subset=[c for c in complete if datetime.fromtimestamp(c['close_time']/1000,timezone.utc).date().isoformat()==date]
        daily.append(dict(date=date,cells=len(subset),mean_difference=str(mean(D(c['mean_difference']) for c in subset))))
    return dict(field=field,selected=selected,waiting=waiting,total_cells=len(cells),omitted_cells=dict(omitted),cells=complete,splits=splits,daily=daily)

def analyze(inventory,obs):
    rows=[]
    for c in inventory['patterns']:
        p=c['result']
        if p.get('pattern_observed') is not True:continue
        if p['status'] not in ('ENTRY_WINDOW_OBSERVED','WAIT_GEOMETRY'):raise ValueError('unexpected_pattern_state')
        joins=[m['join'] for m in c['market_results'] if m.get('join') is not None]
        if len(joins)>1:raise ValueError('ambiguous_market_link')
        market=joins[0]['status'] if joins else 'NO_JOIN_OBSERVED'
        try:path=measure(c,obs)
        except (ValueError,KeyError) as exc:path=dict(quality='UNKNOWN',reason=str(exc))
        rows.append(dict(candidate_id=c['candidate_id'],symbol=c['symbol'],side=c['side'],close_time=c['close_time'],
                         versions=c['versions'],structural=p['status'],market=market,
                         original_geometry={k:p.get(k) for k in ('signal_close_time','as_of_ms','signal_reference','stop_price','target_price','risk_distance','remaining_target_space_r','reason_codes')},path=path))
    if len(rows)!=2286:raise ValueError('full_original_pattern_denominator')
    groups=[]
    for field,states in (('structural',('ENTRY_WINDOW_OBSERVED','WAIT_GEOMETRY')),('market',('ENTRY_MARKET_WINDOW_OBSERVED','WAIT_MARKET_GEOMETRY','UNAVAILABLE','NO_JOIN_OBSERVED'))):
        for side in ('all','long','short'):
            for state in states:
                subset=[r for r in rows if r[field]==state and (side=='all' or r['side']==side)]
                groups.append(dict(field=field,state=state,side=side,**stats(subset)))
    return dict(rows=rows,groups=groups,paired=[paired(rows,'structural','ENTRY_WINDOW_OBSERVED','WAIT_GEOMETRY'),
        paired(rows,'market','ENTRY_MARKET_WINDOW_OBSERVED','WAIT_MARKET_GEOMETRY')])

def main():
    p=argparse.ArgumentParser()
    for key in ('inventory','cache','contract','output'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    if a.inventory.stat().st_size>512*1024**2 or a.cache.stat().st_size>10*1024**2:raise ValueError('input_bound')
    raw=a.inventory.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=INVENTORY_SHA:raise ValueError('inventory_hash')
    inventory=json.loads(raw);del raw
    if hashlib.sha256(a.cache.read_bytes()).hexdigest()!=CACHE_SHA:raise ValueError('cache_hash')
    with gzip.open(a.cache,'rb') as f:raw=f.read(128*1024**2+1)
    if len(raw)>128*1024**2:raise ValueError('decoded_cache_bound')
    cache=json.loads(raw);del raw
    if cache['proof']['captured_head']!=inventory['proof']['captured_head']:raise ValueError('different_captured_head')
    obs={s:{int(t):v for t,v in clocks.items()} for s,clocks in cache['observations'].items()}
    result=dict(schema='SuccessorNativeSelectionPathsV1',horizon_minutes=120,
                scope='CONDITIONAL_NATIVE154CLOCKS_NOT_FULL_MARKET_EXPECTANCY',runtime_authority='NONE',economic_cure='OPEN',
                source_hashes=dict(inventory=INVENTORY_SHA,cache=CACHE_SHA,contract=hashlib.sha256(a.contract.read_bytes()).hexdigest()),**analyze(inventory,obs))
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps(dict(rows=len(result['rows']),groups=result['groups'],paired=[{k:v for k,v in x.items() if k!='cells'} for x in result['paired']])))

if __name__=='__main__':main()

"""Unmix original causal entry roles; cold descriptive evidence, no source fix."""
import argparse,hashlib,json
from collections import Counter,defaultdict
from decimal import Decimal as D
from pathlib import Path
from tools.analyze_successor_selection_paths import stats,paired
from tools.analyze_successor_market_component import SOURCES

ROUTES=('CLOSED_5M_BREAKOUT','CLOSED_5M_RETEST_RECLAIM')
def key(row):return (row['candidate_id'],json.dumps(row['versions'],sort_keys=True))

def join_roles(inventory,paths):
    originals={key(c):c for c in inventory['patterns'] if c['result'].get('pattern_observed') is True}
    if len(originals)!=2286 or len(paths['rows'])!=2286:raise ValueError('original_pattern_denominator')
    rows=[];seen=set()
    for row in paths['rows']:
        k=key(row)
        if k in seen:raise ValueError('duplicate_path_role')
        seen.add(k);source=originals[k];p=source['result']
        if p['route'] not in ROUTES:raise ValueError('unknown_native_route')
        if any(row[f]!=source[f] for f in ('symbol','side','close_time')) or row['structural']!=p['status']:raise ValueError('native_source_identity_changed')
        if row['original_geometry']!={f:p.get(f) for f in row['original_geometry']}:raise ValueError('original_geometry_changed')
        rows.append(dict(row,route=p['route']))
    if seen!=set(originals):raise ValueError('missing_original_role')
    return rows

def analyze_roles(rows):
    groups=[];pairs=[]
    for route in ROUTES:
        cohort=[r for r in rows if r['route']==route]
        for field,states in (('structural',('ENTRY_WINDOW_OBSERVED','WAIT_GEOMETRY')),('market',('ENTRY_MARKET_WINDOW_OBSERVED','WAIT_MARKET_GEOMETRY','UNAVAILABLE','NO_JOIN_OBSERVED'))):
            for side in ('all','long','short'):
                for state in states:
                    sub=[r for r in cohort if r[field]==state and (side=='all' or r['side']==side)]
                    groups.append(dict(route=route,field=field,side=side,state=state,**stats(sub)))
        pairs.append(dict(route=route,**paired(cohort,'structural','ENTRY_WINDOW_OBSERVED','WAIT_GEOMETRY')))
        pairs.append(dict(route=route,**paired(cohort,'market','ENTRY_MARKET_WINDOW_OBSERVED','WAIT_MARKET_GEOMETRY')))
    return groups,pairs

def actual_roles(inventory,actual):
    index=defaultdict(list)
    for c in inventory['patterns']:index[c['candidate_id']].append(c)
    rows=[]
    for source in actual:
        exact=[c for c in index[source['candidate']] if c['result']==source['pattern']]
        if len(exact)!=1:raise ValueError('actual_native_pattern_not_exact')
        c=exact[0];net=D(str(source['net']))
        if not net.is_finite() or c['result']['route'] not in ROUTES:raise ValueError('actual_outcome_invalid')
        if source['side']!=c['side'] or source['symbol']!=c['symbol']:raise ValueError('actual_native_owner_changed')
        rows.append(dict(candidate=source['candidate'],symbol=source['symbol'],side=source['side'],route=c['result']['route'],outcome=source['outcome'],net=str(net)))
    if len(rows)!=170 or len({r['candidate'] for r in rows})!=170:raise ValueError('actual170_identity')
    groups=[]
    for route in ROUTES:
        for side in ('all','long','short'):
            subset=[r for r in rows if r['route']==route and (side=='all' or r['side']==side)]
            groups.append(dict(route=route,side=side,count=len(subset),outcomes=dict(Counter(r['outcome'] for r in subset)),
                               net_usdt=str(sum((D(r['net']) for r in subset),D(0)))))
    return rows,groups

def main():
    p=argparse.ArgumentParser()
    for k in ('inventory','paths','reports','contract','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    expected={'inventory':'de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c','paths':'86a8d873a849c6da7ee1562bb345b1c3a488b34217f84518cfe9885266150379'}
    for k,h in expected.items():
        if hashlib.sha256(getattr(a,k).read_bytes()).hexdigest()!=h:raise ValueError('pinned_'+k)
    inv=json.loads(a.inventory.read_bytes());paths=json.loads(a.paths.read_bytes());actual=[]
    for n,(count,h) in SOURCES.items():
        raw=(a.reports/n).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=h:raise ValueError('pinned_actual_source')
        source=json.loads(raw)['rows']
        if len(source)!=count:raise ValueError('actual_source_count')
        actual.extend(source)
    rows=join_roles(inv,paths);groups,pairs=analyze_roles(rows);actual_rows,actual_groups=actual_roles(inv,actual)
    result=dict(schema='SuccessorNativeSourceRolesV1',runtime_authority='NONE',economic_cure='OPEN',
                parents=expected,source_hashes={n:h for n,(_,h) in SOURCES.items()},
                contract_sha256=hashlib.sha256(a.contract.read_bytes()).hexdigest(),
                rows=rows,groups=groups,paired=pairs,actual_rows=actual_rows,actual_groups=actual_groups)
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps(dict(rows=len(rows),actual_groups=actual_groups,paired=[{k:v for k,v in x.items() if k!='cells'} for x in pairs])))

if __name__=='__main__':main()

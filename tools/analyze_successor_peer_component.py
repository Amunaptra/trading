"""Observed leave-one-out peer benchmark; cold attribution, not an entry gate."""
import argparse,gzip,hashlib,io,json
from collections import defaultdict,Counter
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
from statistics import mean,median
from tools.analyze_successor_market_component import SOURCES,clocks,fetch,FIVE
from tools.analyze_successor_entry_breadth import price
from tools.read_successor_committed_window import scan

MAX_OBSERVATIONS=1200000

def interval(obs,excluded,end,cutoff):
    values=[];symbols=[];unknown=Counter();observed=0
    for s,prices in obs.items():
        if s==excluded:continue
        pairs=[prices.get(end-FIVE,[]),prices.get(end,[])]
        if not any(v['received_at_ms']<=cutoff for vs in pairs for v in vs):continue
        observed+=1;a,ar=price(pairs[0],cutoff);b,br=price(pairs[1],cutoff)
        if ar or br:unknown[ar or br]+=1;continue
        values.append(b/a-1);symbols.append(s)
    if not values:raise ValueError('NO_MATCHED_OBSERVED_PEERS:'+str(end))
    return dict(return_fraction=str(median(values)),observed=observed,matched=len(values),
        excluded=dict(unknown),membership_sha256=hashlib.sha256('\n'.join(sorted(symbols)).encode()).hexdigest())

def measure(row,obs):
    at,pre,ends=clocks(row);cutoff=int(row['pattern']['as_of_ms']);s=row['symbol']
    if row['side'] not in ('long','short') or cutoff<=at or at%FIVE!=FIVE-1:raise ValueError('entry_identity_clock')
    sign=D(1 if row['side']=='long' else -1)
    own=[fetch(obs,s,t,cutoff) for t in pre]
    fit=[interval(obs,s,t,cutoff) for t in pre[1:]]
    x=[D(p['return_fraction']) for p in fit];y=[b/a-1 for a,b in zip(own,own[1:])]
    mx,my=mean(x),mean(y);vx=sum((v-mx)**2 for v in x);vy=sum((v-my)**2 for v in y)
    if not vx:raise ValueError('PEER_ZERO_VARIANCE')
    cov=sum((a-mx)*(b-my) for a,b in zip(x,y));beta=cov/vx
    reference=D(str(row['pattern']['signal_reference']));actual=fetch(obs,s,at,cutoff)
    if abs(reference-actual)>reference*D('1e-12'):raise ValueError('original_signal_mismatch')
    paths={}
    for label,end in ends.items():
        if end<=at:paths[label]=dict(quality='EXIT_BEFORE_NEXT_COMPLETE_5M');continue
        try:
            grid=list(range(at+FIVE,end+1,FIVE))
            if len(grid)>300:raise ValueError('post_path_bound')
            own_post=[fetch(obs,s,t,2**63-1) for t in grid]
            panel=[interval(obs,s,t,2**63-1) for t in grid]
            accumulated=D(1)
            for cell in panel:accumulated*=1+D(cell['return_fraction'])
            common=accumulated-1;own_move=sign*(own_post[-1]/reference-1);component=sign*beta*common
            paths[label]=dict(quality='COMPLETE_CLOSED_PUBLIC_PATH',end=end,bars=len(grid),
                signed_own_fraction=str(own_move),signed_peer_component_fraction=str(component),
                descriptive_remainder_fraction=str(own_move-component),peer_fraction=str(common),peer_intervals=panel)
        except ValueError as exc:paths[label]=dict(quality='UNKNOWN',reason=str(exc))
    return dict(candidate=row['candidate'],symbol=s,side=row['side'],outcome=row['outcome'],net=row['net'],
        quality='CAUSAL_FIT_COMPLETE',fit_first=pre[0],fit_last=pre[-1],fit_returns=len(x),
        beta=str(beta),intercept=str(my-beta*mx),r_squared=str(cov**2/(vx*vy)) if vy else None,
        fit_peer_intervals=fit,paths=paths)

def summarize(rows):
    groups=[]
    for side in ('all','long','short'):
        for outcome in ('all','stop','profit_lock','tp1'):
            selected=[r for r in rows if (side=='all' or r['side']==side) and (outcome=='all' or r['outcome']==outcome)]
            for label in ('fixed120m','last_complete_before_actual_exit'):
                ps=[r['paths'][label] for r in selected if r.get('paths',{}).get(label,{}).get('quality')=='COMPLETE_CLOSED_PUBLIC_PATH']
                fields=('signed_own_fraction','signed_peer_component_fraction','descriptive_remainder_fraction')
                groups.append(dict(side=side,outcome=outcome,horizon=label,denominator=len(selected),complete=len(ps),
                    means={k:str(mean(D(p[k]) for p in ps)) if ps else None for k in fields},
                    negative_own=sum(D(p[fields[0]])<0 for p in ps),negative_component=sum(D(p[fields[1]])<0 for p in ps),
                    negative_remainder=sum(D(p[fields[2]])<0 for p in ps)))
    return groups

def main():
    p=argparse.ArgumentParser()
    for k in ('root','reports','captured-source','contract','output','observations-output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists() or a.observations_output.exists():raise ValueError('immutable_output_exists')
    parent_raw=a.captured_source.read_bytes()
    if hashlib.sha256(parent_raw).hexdigest()!='71fb2aa76eafd667dc3aa681a5c7b81d0a64fab972c09ce0b2e0b1d53b3e4309':raise ValueError('pinned_parent_required')
    parent=json.loads(parent_raw);rows=[];hashes={}
    for n,(count,h) in SOURCES.items():
        raw=(a.reports/n).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=h:raise ValueError('pinned_source:'+n)
        data=json.loads(raw)['rows']
        if len(data)!=count:raise ValueError('cohort_count:'+n)
        rows.extend(data);hashes[n]=h
    if len(rows)!=170 or len({r['candidate'] for r in rows})!=170:raise ValueError('exact_population')
    wanted=set()
    for r in rows:
        at,pre,ends=clocks(r);wanted.update(pre)
        for end in ends.values():wanted.update(range(at,end+1,FIVE))
    if len(wanted)>2304:raise ValueError('panel_clock_bound')
    print(json.dumps(dict(preflight_clocks=len(wanted),max_symbols=1024,max_observations=MAX_OBSERVATIONS)),flush=True)
    obs=defaultdict(lambda:defaultdict(list));retained=0
    def visit(event):
        nonlocal retained
        kind=event.get('kind');bars=[event['receipt']] if kind=='LIVE_CLOSED_RECEIPT' else event.get('receipts',[]) if kind=='REST_HISTORY_OBSERVATION' else []
        for b in bars:
            s,t=b.get('symbol'),b.get('close_time')
            if t not in wanted:continue
            if b.get('market_environment')!='binance_usdm_public' or b.get('timeframe')!='5m' or b.get('closed') is not True:raise ValueError('foreign_source')
            o,h,l,c=(D(str(b[k])) for k in ('open','high','low','close'))
            if not all(v.is_finite() and v>0 for v in (o,h,l,c)) or l>min(o,c) or h<max(o,c):raise ValueError('source_price')
            if b['open_time']!=t-FIVE+1 or t%FIVE!=FIVE-1 or not t<b['received_at_ms']<=event['recorded_at_ms']:raise ValueError('source_clock')
            cell=obs[s][t];equal=next((v for v in cell if D(v['close'])==c),None)
            if equal is not None:
                equal['received_at_ms']=min(equal['received_at_ms'],b['received_at_ms']);continue
            if len(cell)>=8 or len(obs)>1024 or retained>=MAX_OBSERVATIONS:raise ValueError('retention_bound')
            cell.append(dict(close=str(c),received_at_ms=b['received_at_ms']));retained+=1
    day=datetime.fromtimestamp(min(wanted)/1000,timezone.utc).date().isoformat()
    proof=scan(a.root/'data_lake/cpc_successor/entry_v2_coverage',day,visit,captured=parent['proof']['captured_head'],max_days=7,max_bytes=5*1024**3)
    print(json.dumps(dict(scan_complete=True,retained=retained,symbols=len(obs))),flush=True)
    output=[]
    for r in rows:
        try:output.append(measure(r,obs))
        except ValueError as exc:output.append({k:r[k] for k in ('candidate','symbol','side','outcome','net')}|dict(quality='UNKNOWN',reason=str(exc)))
    cache=dict(observations=obs,proof=proof,source_hashes=hashes,role='COMPACT_PRICE_CLOCK_VARIANTS_NOT_RAW_RECEIPTS')
    with a.observations_output.open('xb') as raw:
        with gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0) as zipped:
            with io.TextIOWrapper(zipped,encoding='utf-8') as stream:json.dump(cache,stream,separators=(',',':'),allow_nan=False)
    result=dict(rows=output,groups=summarize(output),proof=proof,source_hashes=hashes,retained=retained,
        observations_sha256=hashlib.sha256(a.observations_output.read_bytes()).hexdigest(),
        contract_sha256=hashlib.sha256(a.contract.read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        membership_contract='OBSERVED_PEERS_NOT_PROVEN_COMPLETE_EXCHANGE_UNIVERSE',
        resource_policy=dict(max_observations=MAX_OBSERVATIONS,max_days=7,max_bytes=5*1024**3),
        economic_validation=False,runtime_authority='NONE',execution_authority='NONE',financial_writes=0,exchange_requests=0)
    with a.output.open('x') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(rows=170,quality=dict(Counter(r['quality'] for r in output)),groups=result['groups'])),flush=True)

if __name__=='__main__':main()

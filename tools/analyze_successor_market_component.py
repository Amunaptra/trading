"""Fixed causal BTC benchmark; no execution authority or fitted trade filter."""
import argparse,json,hashlib
from collections import defaultdict,Counter
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
from statistics import mean
from tools.read_successor_committed_window import scan
from tools.analyze_successor_entry_breadth import price

FIVE=300000
SOURCES={
 'successor_phase_windows_20261009T225519Z.json':(100,'18a0a76aeafd3695041ee2f1a6f8031dfb78b042801fe0005eb286913aa61bfc'),
 'successor_holdout_evidence_20261009T231354Z.json':(15,'353c76d7bda21f5e80126c2dfd43875a3dc169027ec170381b6a090d7de8d86c'),
 'successor_remaining_entry_sources_20261010_v1.json':(43,'e382e1b7a632e70ccc220f52baad01f3f7dfbde56911a9a9d70e5a7e6b9850bb'),
 'successor_new_entry_sources_20261011_v1.json':(7,'a890d11761068e1f02262ce98863075e6cfea79dc3931c522f996c58fec66af3'),
 'successor_new_entry_sources_20261011_v2.json':(3,'f83fcbdcacc3cb69a592fe9ec753617c99068bc19fac402ef87541f7bff6f946'),
 'successor_new_entry_sources_20261011_v3.json':(2,'7879319c963e998de572955bfe522212c53c52d9f7193e353394b631667813af')}

def clocks(row):
    at=int(row['pattern']['signal_close_time'])
    exit_ms=int(datetime.fromisoformat(row['closed_at']).timestamp()*1000)
    exit_close=(exit_ms//FIVE)*FIVE-1
    return at,list(range(at-61*FIVE,at,FIVE)),{'fixed120m':at+24*FIVE,'last_complete_before_actual_exit':exit_close}

def fetch(obs,s,t,cutoff):
    value,reason=price(obs.get(s,{}).get(t,[]),cutoff)
    if reason:raise ValueError(reason+':'+s+':'+str(t))
    return value

def measure(row,obs):
    at,pre,ends=clocks(row);p=row['pattern'];cutoff=int(p['as_of_ms']);s=row['symbol']
    sign=D(1 if row['side']=='long' else -1)
    if row['side'] not in ('long','short') or at%FIVE!=FIVE-1 or cutoff<=at:raise ValueError('entry_identity_clock')
    own=[fetch(obs,s,t,cutoff) for t in pre];btc=[fetch(obs,'BTCUSDT',t,cutoff) for t in pre]
    x=[b/a-1 for a,b in zip(btc,btc[1:])];y=[b/a-1 for a,b in zip(own,own[1:])]
    mx,my=mean(x),mean(y);vx=sum((v-mx)**2 for v in x);vy=sum((v-my)**2 for v in y)
    if vx==0:raise ValueError('BTC_ZERO_VARIANCE')
    cov=sum((a-mx)*(b-my) for a,b in zip(x,y));beta=cov/vx;intercept=my-beta*mx
    reference=D(str(p['signal_reference']))
    signal=fetch(obs,s,at,cutoff)
    if abs(signal-reference)>reference*D('1e-12'):raise ValueError('original_signal_mismatch')
    base=fetch(obs,'BTCUSDT',at,2**63-1)
    paths={}
    for label,end in ends.items():
        if end<=at:paths[label]={'quality':'EXIT_BEFORE_NEXT_COMPLETE_5M'};continue
        try:
            # Complete source grid, not convenient isolated endpoints.
            grid=list(range(at+FIVE,end+1,FIVE))
            if len(grid)>300:raise ValueError('post_path_bound')
            ys=[fetch(obs,s,t,2**63-1) for t in grid];xs=[fetch(obs,'BTCUSDT',t,2**63-1) for t in grid]
            own_move=sign*(ys[-1]/reference-1);btc_move=xs[-1]/base-1
            component=sign*beta*btc_move
            paths[label]=dict(quality='COMPLETE_CLOSED_PUBLIC_PATH',end=end,bars=len(grid),
                signed_own_fraction=str(own_move),signed_btc_component_fraction=str(component),
                descriptive_remainder_fraction=str(own_move-component),btc_fraction=str(btc_move))
        except ValueError as exc:paths[label]={'quality':'UNKNOWN','reason':str(exc)}
    return dict(candidate=row['candidate'],symbol=s,side=row['side'],outcome=row['outcome'],net=row['net'],
        quality='CAUSAL_FIT_COMPLETE',fit_first=pre[0],fit_last=pre[-1],fit_returns=len(x),
        beta=str(beta),intercept=str(intercept),r_squared=str(cov**2/(vx*vy)) if vy else None,paths=paths)

def summarize(rows):
    groups=[]
    for side in ('all','long','short'):
        for outcome in ('all','stop','profit_lock','tp1'):
            selected=[r for r in rows if (side=='all' or r['side']==side) and (outcome=='all' or r['outcome']==outcome)]
            for label in ('fixed120m','last_complete_before_actual_exit'):
                ps=[r['paths'][label] for r in selected if r.get('paths',{}).get(label,{}).get('quality')=='COMPLETE_CLOSED_PUBLIC_PATH']
                groups.append(dict(side=side,outcome=outcome,horizon=label,denominator=len(selected),complete=len(ps),
                    means={k:str(mean(D(p[k]) for p in ps)) if ps else None for k in
                        ('signed_own_fraction','signed_btc_component_fraction','descriptive_remainder_fraction')},
                    negative_own=sum(D(p['signed_own_fraction'])<0 for p in ps),
                    negative_component=sum(D(p['signed_btc_component_fraction'])<0 for p in ps),
                    negative_remainder=sum(D(p['descriptive_remainder_fraction'])<0 for p in ps)))
    return groups

def main():
    p=argparse.ArgumentParser()
    for k in ('root','reports','captured-source','contract','output','observations-output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists() or a.observations_output.exists():raise ValueError('immutable_output_exists')
    rows=[];hashes={}
    for n,(count,h) in SOURCES.items():
        raw=(a.reports/n).read_bytes();assert hashlib.sha256(raw).hexdigest()==h,n
        data=json.loads(raw)['rows'];assert len(data)==count,n
        rows.extend(data);hashes[n]=h
    assert len(rows)==len({r['candidate'] for r in rows})==170
    wanted=defaultdict(set)
    for r in rows:
        at,pre,ends=clocks(r);post=[t for end in ends.values() for t in range(at,end+1,FIVE)]
        if max(ends.values())-at>300*FIVE:raise ValueError('post_path_bound')
        for s in (r['symbol'],'BTCUSDT'):wanted[s].update(pre+post)
    obs=defaultdict(lambda:defaultdict(list));retained=0
    def visit(event):
        nonlocal retained
        kind=event.get('kind');bars=[event['receipt']] if kind=='LIVE_CLOSED_RECEIPT' else event.get('receipts',[]) if kind=='REST_HISTORY_OBSERVATION' else []
        for b in bars:
            s,t=b.get('symbol'),b.get('close_time')
            if t not in wanted.get(s,set()):continue
            if b.get('market_environment')!='binance_usdm_public' or b.get('timeframe')!='5m' or b.get('closed') is not True:raise ValueError('foreign_source')
            o,h,l,c=(D(str(b[k])) for k in ('open','high','low','close'))
            if not all(v.is_finite() and v>0 for v in (o,h,l,c)) or l>min(o,c) or h<max(o,c):raise ValueError('source_price')
            if b['open_time']!=t-FIVE+1 or t%FIVE!=FIVE-1 or not t<b['received_at_ms']<=event['recorded_at_ms']:raise ValueError('source_clock')
            cell=obs[s][t];small={k:b[k] for k in ('close','received_at_ms','receipt_origin','source_ref')}
            if small in cell:continue
            if len(cell)>=16 or retained>=128000:raise ValueError('retention_bound')
            cell.append(small);retained+=1
    captured=json.loads(a.captured_source.read_bytes())['proof']['captured_head']
    day=datetime.fromtimestamp(min(t for ts in wanted.values() for t in ts)/1000,timezone.utc).date().isoformat()
    proof=scan(a.root/'data_lake/cpc_successor/entry_v2_coverage',day,visit,captured=captured,max_days=7,max_bytes=5*1024**3)
    output=[]
    for r in rows:
        try:output.append(measure(r,obs))
        except ValueError as exc:output.append({k:r[k] for k in ('candidate','symbol','side','outcome','net')}|dict(quality='UNKNOWN',reason=str(exc)))
    cache=dict(observations=obs,proof=proof,source_hashes=hashes)
    with a.observations_output.open('x') as f:json.dump(cache,f,indent=2,allow_nan=False)
    result=dict(rows=output,groups=summarize(output),proof=proof,source_hashes=hashes,retained=retained,
        observations_sha256=hashlib.sha256(a.observations_output.read_bytes()).hexdigest(),
        contract_sha256=hashlib.sha256(a.contract.read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        reader_sha256=hashlib.sha256((Path(__file__).parent/'read_successor_committed_window.py').read_bytes()).hexdigest(),
        resource_policy=dict(max_days=7,max_bytes=5*1024**3,max_retained=128000),
        economic_validation=False,
        execution_authority='NONE',runtime_authority='NONE',exchange_requests=0,financial_writes=0)
    with a.output.open('x') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(rows=170,quality=dict(Counter(r['quality'] for r in output)),retained=retained,groups=result['groups'])))

if __name__=='__main__':main()

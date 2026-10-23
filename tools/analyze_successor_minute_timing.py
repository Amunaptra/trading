"""Predeclared minute/controlled-wait/native5m price-path comparison, no orders."""
import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib
import itertools
import json
from pathlib import Path
from statistics import fmean
from tools.download_successor_minute_archives import SYMBOLS,MONTHS,sha
from tools.verify_successor_minute_archives import rows as archive_rows
from tools.analyze_successor_historical_price_layer import month_bounds,pivots,projection
from research_lab.cpc_successor_v1.entry_window_v2 import build_entry_window

MINUTE=60000
FIVE=300000
HOUR=3600000
DAY=86400000


@dataclass(frozen=True,slots=True)
class Bar:
    open_time:int
    close_time:int
    open:D
    high:D
    low:D
    close:D
    quote_volume:D


def aggregate(bars,width):
    result=[]
    for i in range(0,len(bars),width):
        b=bars[i:i+width]
        if len(b)!=width:raise ValueError('aggregation_incomplete')
        result.append(dict(open_time=b[0].open_time,close_time=b[-1].close_time,
            open=float(b[0].open),high=float(max(x.high for x in b)),low=float(min(x.low for x in b)),
            close=float(b[-1].close),quote_volume=sum((x.quote_volume for x in b),D(0))))
    return result


def geometry(entry,stop,level,barriers,policy,side):
    sign=D(1 if side=='long' else -1)
    entry,stop,level=map(lambda v:D(str(v)),(entry,stop,level))
    risk=sign*(entry-stop)
    if risk<=0:return None,'RISK_INVALID'
    extension=sign*(entry-level)/risk
    known=[D(str(b['price'])) for b in barriers if sign*(D(str(b['price']))-entry)>0]
    barrier=min(known,key=lambda p:abs(p-entry)) if known else None
    room=sign*(barrier-entry)/risk if barrier is not None else None
    if extension>D(str(policy['max_entry_extension_r'])):return None,'EXTENSION'
    if room is None or room<D(str(policy['min_remaining_target_space_r'])):return None,'ROOM'
    return dict(side=side,entry=str(entry),stop=str(stop),target=str(entry+sign*D(str(policy['gross_target_r']))*risk),
        risk=str(risk),level=str(level)),None


def stop_at(minute_index,five,side):
    last=(minute_index+1)//5-1
    if last<2:raise ValueError('completed_stop_history')
    completed=five[last-2:last+1]
    return min(b['low'] for b in completed) if side=='long' else max(b['high'] for b in completed)


def minute_entry(bars,five,start,level,barriers,policy,side):
    sign=1 if side=='long' else -1;first=None;reasons=Counter()
    for index in range(start+1,min(start+61,len(bars))):
        b=bars[index];outside=sign*(b.close-D(str(level)))>0
        if first is None:
            if not outside:continue
            first=index;route='MINUTE_FIRST_CLOSED_CROSS'
        else:
            if not outside:return None,dict(state='INVALIDATED',reasons=dict(reasons))
            touched=b.low<=D(str(level)) if sign>0 else b.high>=D(str(level))
            if not touched or sign*(b.close-b.open)<=0:continue
            route='MINUTE_CURRENT_WICK_RECLAIM'
        plan,reason=geometry(b.close,stop_at(index,five,side),level,barriers,policy,side)
        if plan is not None:return dict(plan,index=index,signal_close=b.close_time,route=route),dict(state='ENTRY',reasons=dict(reasons))
        reasons[reason]+=1
    return None,dict(state='RIGHT_CENSORED' if start+60>=len(bars) else 'WAIT_GEOMETRY' if first is not None else 'NO_CROSS',reasons=dict(reasons))


def controlled_wait(plan,bars,level,barriers,policy,side):
    if plan is None:return None,dict(state='NO_MINUTE_ENTRY')
    index=((plan['index']//5)+1)*5-1
    if index>=len(bars):return None,dict(state='RIGHT_CENSORED')
    b=bars[index];sign=1 if side=='long' else -1
    if sign*(b.close-D(str(level)))<=0:return None,dict(state='LEVEL_NOT_HELD')
    waited,reason=geometry(b.close,plan['stop'],level,barriers,policy,side)
    if waited is None:return None,dict(state='GEOMETRY_'+reason)
    return dict(waited,index=index,signal_close=b.close_time,route='WAIT_PARENT_CLOSE_SAME_STOP'),dict(state='ENTRY')


def path(plan,bars):
    if plan is None:return dict(state='NO_ENTRY',gross_bp=None,stress_bp=None,exit_close=None)
    entry,stop,target=map(D,(plan['entry'],plan['stop'],plan['target']));sign=D(1 if plan['side']=='long' else -1)
    index=plan['index'];end=plan['signal_close']+DAY
    if not 0<=index<len(bars) or bars[index].close_time!=plan['signal_close']:raise ValueError('entry_clock_index')
    for current in range(index+1,min(index+1441,len(bars))):
        b=bars[current]
        if b.close_time!=plan['signal_close']+(current-index)*MINUTE:raise ValueError('forward_minute_gap')
        if b.close_time>end:raise ValueError('path_clock')
        gap=sign*(b.open-stop)<=0 or sign*(b.open-target)>=0
        sl=b.low<=stop if sign>0 else b.high>=stop
        tp=b.high>=target if sign>0 else b.low<=target
        if gap:return dict(state='OPEN_GAP_UNKNOWN',gross_bp=None,stress_bp=None,exit_close=b.close_time)
        if sl and tp:return dict(state='SAME_MINUTE_BOTH_UNKNOWN',gross_bp=None,stress_bp=None,exit_close=b.close_time)
        if sl or tp:
            close=stop if sl else target;gross=sign*(close-entry)/entry*10000
            return dict(state='STOP_FIRST' if sl else 'TARGET_FIRST',gross_bp=float(gross),stress_bp=float(gross)-10.,exit_close=b.close_time)
        if b.close_time==end:
            gross=sign*(b.close-entry)/entry*10000
            return dict(state='HORIZON_MARK',gross_bp=float(gross),stress_bp=float(gross)-10.,exit_close=b.close_time)
    return dict(state='RIGHT_CENSORED',gross_bp=None,stress_bp=None,exit_close=None)


def legacy(five,start,structure,barriers,policy):
    for index in range(start+1,min(start+13,len(five))):
        at=five[index]['close_time']
        r=build_entry_window(structure=structure,closed_5m_bars=five[start-11:index+1],barriers=barriers,policy=policy,as_of_ms=at)
        if r['status']=='INVALIDATED':return None,dict(state='INVALIDATED')
        if r['status']=='ENTRY_WINDOW_OBSERVED':
            sign=D(1 if structure['side']=='long' else -1);entry=D(str(r['signal_reference']));stop=D(str(r['stop_price']))
            plan=dict(side=structure['side'],entry=str(entry),stop=str(stop),risk=str(sign*(entry-stop)),
                target=str(entry+sign*D(str(policy['gross_target_r']))*(sign*(entry-stop))),
                level=str(r['frozen_breakout_level']),source_float_target=r['target_price'],index=(index+1)*5-1,
                signal_close=at,route=r['route'])
            return plan,dict(state='ENTRY')
    return None,dict(state='RIGHT_CENSORED' if start+12>=len(five) else 'NO_ELIGIBLE_NATIVE_ENTRY')


def load(root,symbol,download):
    bars=[];proof=[]
    for month in MONTHS:
        name=f'{symbol}-1m-{month}.zip';item=download['files'][name]
        p=root/'data_lake/raw/binance_um/monthly/klines'/symbol/'1m'/name
        if sha(p)!=item['sha256']:raise ValueError('archive_pin')
        start,end=month_bounds(month);n=0
        for b in archive_rows(p):
            if b['open_time']!=start+n*MINUTE or b['close_time']!=b['open_time']+MINUTE-1:raise ValueError('minute_grid')
            bars.append(Bar(b['open_time'],b['close_time'],*(b[k] for k in ('open','high','low','close','quote_volume'))));n+=1
        if n!=(end-start)//MINUTE or sha(p)!=item['sha256']:raise ValueError('month_count_or_drift')
        proof.append(dict(path=str(p),sha256=item['sha256'],rows=n))
    return bars,proof


def analyze_symbol(root,symbol,download,policy):
    bars,proof=load(root,symbol,download);five=aggregate(bars,5);hourly=aggregate(bars,60)
    pp={side:pivots(hourly,side) for side in ('long','short')};quotes=[D(0)]
    for h in hourly:quotes.append(quotes[-1]+h['quote_volume'])
    rows=[]
    for j in range(1599,len(hourly)):
        start=(j+1)*60-1;five_start=(j+1)*12-1;decision=hourly[j]['close_time']
        quote=quotes[j+1]-quotes[j-23]
        for side in ('long','short'):
            level=max(b['high'] for b in five[five_start-11:five_start+1]) if side=='long' else min(b['low'] for b in five[five_start-11:five_start+1])
            if quote<D(str(policy['min_quote_volume_24h'])):
                rows.append(dict(symbol=symbol,side=side,decision_time=decision,arm_state='LIQUIDITY_BELOW_FLOOR'));continue
            barriers=projection(pp[side],j)
            structure=dict(schema_version='CPCSuccessorCausalStructureV1',status='EVIDENCE_PARTIAL',closed_bar_only=True,
                symbol=symbol,side=side,decision_time=decision,source_1h_close=decision,runtime_authority='NONE',execution_authority='NONE',
                regime=dict(state='CONTEXT_NOT_RECONSTRUCTED_NOT_USED'),liquidity_context=dict(quote_volume_24h=float(quote)))
            a,astate=minute_entry(bars,five,start,level,barriers,policy,side)
            w,wstate=controlled_wait(a,bars,level,barriers,policy,side)
            b,bstate=legacy(five,five_start,structure,barriers,policy)
            rows.append(dict(symbol=symbol,side=side,decision_time=decision,arm_state='ARMED',
                branches={name:dict(plan=plan,source_state=state,path=path(plan,bars)) for name,plan,state in
                    (('MINUTE',a,astate),('WAIT_SAME_STOP',w,wstate),('LEGACY5M',b,bstate))}))
        if j%1000==0:print(json.dumps(dict(progress_symbol=symbol,hour_index=j)),flush=True)
    return dict(symbol=symbol,rows=rows,archive_proof=proof,minute_rows=len(bars),
        runtime_authority='NONE',economic_validation=False,exchange_requests=0,financial_writes=0)


def main():
    p=argparse.ArgumentParser()
    for k in ('root','download','contract','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    if a.root.resolve()!=Path('/mnt/SlotEng/Project/trading') or a.output.resolve().parent!=Path('/tmp/successor_impulse_origin_20261010'):
        raise ValueError('cold_paths')
    raw=a.download.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='ec1e4f034606dc2900c5b46be3d85f91bf82997da4ed3f2baf2d3a59374c62fa':raise ValueError('download_pin')
    if a.output.exists():raise ValueError('immutable_output_exists')
    download=json.loads(raw);policy=json.loads((a.root/'research_lab/config/cpc_successor_entry_window_v2.json').read_bytes())
    if hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest()!='291652e97cfc4901fa0605cfa61184879d776016d97f618f6c30295b889ff65f':
        raise ValueError('policy_drift')
    native=a.root/'research_lab/cpc_successor_v1/entry_window_v2.py'
    if sha(native)!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':raise ValueError('native_drift')
    a.output.mkdir();completed=[]
    for symbol in SYMBOLS:
        result=analyze_symbol(a.root,symbol,download,policy);f=a.output/(symbol+'.json')
        with f.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,separators=(',',':'))
        completed.append(dict(symbol=symbol,sha256=sha(f),arms=len(result['rows'])))
        print(json.dumps(dict(completed_symbol=symbol,arms=len(result['rows']))),flush=True)
    manifest=dict(results=completed,all_symbols_complete=True,contract_sha256=sha(a.contract),
        implementation_sha256=sha(Path(__file__)),download_sha256=sha(a.download),
        native_sha256=sha(native),
        runtime_authority='NONE',economic_validation=False,portfolio_simulated=False,exchange_requests=0,financial_writes=0)
    with (a.output/'manifest.json').open('x',encoding='utf-8') as out:json.dump(manifest,out,sort_keys=True,indent=2)
    print(json.dumps(manifest))


if __name__=='__main__':main()

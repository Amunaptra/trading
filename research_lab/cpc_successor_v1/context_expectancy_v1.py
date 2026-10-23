"""Cold independent hourly source features; never imported by live entry/V4."""
from __future__ import annotations
import math
from typing import Mapping,Sequence

FEATURES=('change1_atr','change3_atr','change12_atr','acceleration3_atr',
    'ema9_26_atr','efficiency12','hour_ema9_26_atr','four_hour_change_atr',
    'atr14_50','range_position12','risk_atr','side_sign')


def trailing_state(bars:Sequence[Mapping]):
    """Single forward pass; state at i never consumes a bar later than i."""
    ema9=None;ema26=None;hour9=None;hour26=None;trs=[];states=[]
    for i,b in enumerate(bars):
        c=float(b['close']);h=float(b['high']);l=float(b['low'])
        if not all(math.isfinite(v) for v in (c,h,l)) or not 0<l<=c<=h:
            raise ValueError('invalid_price')
        if i and b['close_time']-bars[i-1]['close_time']!=300000:raise ValueError('five_minute_gap')
        previous=float(bars[i-1]['close']) if i else c
        trs.append(max(h-l,abs(h-previous),abs(l-previous)))
        ema9=c if ema9 is None else ema9+(c-ema9)*2/10
        ema26=c if ema26 is None else ema26+(c-ema26)*2/27
        if b['close_time']%3600000==3599999:
            hour9=c if hour9 is None else hour9+(c-hour9)*2/10
            hour26=c if hour26 is None else hour26+(c-hour26)*2/27
        states.append(dict(ema9=ema9,ema26=ema26,hour9=hour9,hour26=hour26,
            atr14=sum(trs[-14:])/14 if i>=13 else None,
            atr50=sum(trs[-50:])/50 if i>=49 else None))
    return states


def proposal(bars,states,index,side):
    if side not in ('long','short'):raise ValueError('side')
    if index<49 or index>=len(bars) or len(states)!=len(bars):raise ValueError('history')
    sign=1 if side=='long' else -1; b=bars[index];state=states[index]
    atr=state['atr14'];slow=state['atr50'];entry=float(b['close'])
    if atr is None or slow is None or atr<=0 or slow<=0:return dict(status='UNAVAILABLE',reason='zero_atr')
    if state['hour9'] is None or state['hour26'] is None:return dict(status='UNAVAILABLE',reason='hour_history')
    window=bars[index-2:index+1]
    stop=min(float(x['low']) for x in window) if sign>0 else max(float(x['high']) for x in window)
    risk=sign*(entry-stop)
    if risk<=0:return dict(status='UNAVAILABLE',reason='risk_invalid')
    c=lambda n:float(bars[index-n]['close'])
    d=lambda n:sign*(entry-c(n))/atr
    travel=sum(abs(float(bars[k]['close'])-float(bars[k-1]['close'])) for k in range(index-11,index+1))
    base=bars[index-11:index+1];lo=min(float(x['low']) for x in base);hi=max(float(x['high']) for x in base)
    if hi<=lo or travel<=0:return dict(status='UNAVAILABLE',reason='undefined_path_or_range')
    x=[d(1),d(3),d(12),sign*((entry-c(3))-(c(3)-c(6)))/atr,
       sign*(state['ema9']-state['ema26'])/atr,sign*(entry-c(12))/travel,
       sign*(state['hour9']-state['hour26'])/atr,d(48),atr/slow,
       sign*(2*(entry-lo)/(hi-lo)-1),risk/atr,float(sign)]
    if not all(math.isfinite(v) for v in x):raise ValueError('nonfinite_feature')
    return dict(status='PROPOSAL',entry=entry,stop=stop,risk=risk,target=entry+sign*2*risk,
        side=side,signal_close=b['close_time'],features=x,feature_names=list(FEATURES))

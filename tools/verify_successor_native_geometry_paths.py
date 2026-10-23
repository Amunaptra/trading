"""Independent frozen-OHLC replay of all original native2286 path rows."""
import argparse,gzip,hashlib,json
from collections import Counter
from decimal import Decimal
from pathlib import Path

FIVE=300000
def replay(control,clocks):
    p=control['result'];t=p['signal_close_time'];visible=p['as_of_ms'];long=control['side']=='long'
    reference,stop,target,risk=[Decimal(str(p[k])) for k in ('signal_reference','stop_price','target_price','risk_distance')]
    if control['side'] not in ('long','short') or t!=control['close_time'] or t%FIVE!=FIVE-1 or not t<visible<t+FIVE:raise ValueError('ORIGINAL_ENTRY_CLOCK')
    direction=1 if long else -1
    if risk<=0 or abs(direction*(reference-stop)-risk)>reference*Decimal('1e-12') or abs(direction*(target-reference)-2*risk)>reference*Decimal('1e-12'):raise ValueError('ORIGINAL_GEOMETRY_IDENTITY')
    def get(clock,cutoff):
        valid=[b for b in clocks.get(clock,[]) if b['received_at_ms']<=cutoff]
        if not valid:raise ValueError('MISSING_FROZEN_OHLC')
        signatures={tuple(Decimal(str(b[k])) for k in ('open','high','low','close')) for b in valid}
        if len(signatures)>1:raise ValueError('CONFLICTING_FROZEN_OHLC')
        return min(valid,key=lambda b:b['received_at_ms'])
    if abs(Decimal(get(t,visible)['close'])-reference)>reference*Decimal('1e-12'):raise ValueError('ORIGINAL_SIGNAL_REFERENCE')
    visited=[];terminal=None;touch=None;problem=None;barrier_touch=None;barrier_return=None
    barrier=Decimal(str(p['barrier_price'])) if p.get('barrier_price') is not None else None
    for offset in range(1,25):
        clock=t+offset*FIVE
        try:bar=get(clock,2**63-1)
        except ValueError as error:problem=str(error);break
        visited.append(clock)
        high,low,close=[Decimal(bar[k]) for k in ('high','low','close')]
        if barrier is not None:
            if barrier_touch is None and ((long and high>=barrier) or (not long and low<=barrier)):barrier_touch=clock
            if barrier_touch is not None and barrier_return is None and direction*(close-barrier)<0:barrier_return=clock
        stop_hit=(low<=stop) if long else (high>=stop)
        target_hit=(high>=target) if long else (low<=target)
        if terminal is None and (stop_hit or target_hit):
            touch=clock
            if bar['open_time']<visible:terminal='PRE_VISIBLE_AMBIGUOUS'
            elif stop_hit and target_hit:terminal='SAME_BAR_BOTH_AMBIGUOUS'
            elif stop_hit:terminal='STOP_FIRST'
            else:terminal='TARGET_FIRST'
    return dict(state=terminal or ('CENSORED_OR_UNKNOWN' if problem else 'NO_TOUCH'),first_touch_close=touch,
        observed_bars=len(visited),full_forward_coverage=len(visited)==24,later_missing_reason=problem,
        original_barrier_price=str(barrier) if barrier is not None else None,barrier_first_touch_close=barrier_touch,
        barrier_return_close=barrier_return,barrier_timing_role='DESCRIPTIVE_NOT_CAUSAL_RESISTANCE_OR_TRADE_OUTCOME')

def main():
    p=argparse.ArgumentParser()
    for k in ('inventory','cache','result'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();pins=dict(inventory='de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c',cache='dd13f5913a6a11778bc1b6924ee5dd117ca8599034494f9add23e38e6b21842a',result='e01128f882e22526a91a42562bb727993584c06a4f038fb028e5b357ce75313b')
    for k,h in pins.items():assert hashlib.sha256(getattr(a,k).read_bytes()).hexdigest()==h,k
    inventory=json.loads(a.inventory.read_bytes());result=json.loads(a.result.read_bytes())
    with gzip.open(a.cache,'rb') as f:raw=f.read(128*1024**2+1)
    assert len(raw)<=128*1024**2;cache=json.loads(raw);del raw
    assert cache['proof']==result['proof'] and cache['proof']['captured_head']==inventory['proof']['captured_head']
    assert result['proof']['terminal_head_verified'] is True and result['proof']['genesis_verified'] is False
    controls=[c for c in inventory['patterns'] if c['result'].get('pattern_observed') is True]
    assert len(controls)==len(result['rows'])==2286
    obs={s:{int(t):v for t,v in clocks.items()} for s,clocks in cache['observations'].items()}
    expected=[]
    for c,r in zip(controls,result['rows']):
        assert (r['candidate'],r['symbol'],r['side'],r['close_time'],r['versions'],r['status'],r['route'])==(c['candidate_id'],c['symbol'],c['side'],c['close_time'],c['versions'],c['result']['status'],c['result']['route'])
        assert r['original_geometry']=={k:c['result'].get(k) for k in r['original_geometry']}
        try:path=replay(c,obs.get(c['symbol'],{}))
        except (ValueError,KeyError) as e:path=dict(state='UNKNOWN',reason=str(e))
        assert path==r['path'],r['candidate'];expected.append(r)
    groups=[]
    for side,route,status in sorted({(r['side'],r['route'],r['status']) for r in expected}):
        sub=[r for r in expected if (r['side'],r['route'],r['status'])==(side,route,status)]
        groups.append(dict(side=side,route=route,status=status,denominator=len(sub),states=dict(Counter(r['path']['state'] for r in sub)),full_forward=sum(r['path'].get('full_forward_coverage',False) for r in sub),known_barrier_touches=sum(r['path'].get('barrier_first_touch_close') is not None for r in sub)))
    assert groups==result['groups']
    print(json.dumps(dict(independent_all2286_replay=True,groups_exact=True,retained=result['retained_variants'],scanned_bytes=result['proof']['scanned_bytes'])))

if __name__=='__main__':main()

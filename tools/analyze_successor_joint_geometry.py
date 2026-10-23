"""All original paths + joint state, explicit optimistic boundary fee proxy."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean,median

from tools.analyze_successor_joint_participation import identity
from tools.verify_successor_native_geometry_paths import replay

PINS=dict(joint='cbe77c71645337b08822ce2aa9551560f9d9c686bed6646f99678036037330c2',
          source='86a8d873a849c6da7ee1562bb345b1c3a488b34217f84518cfe9885266150379',
          native_paths='e01128f882e22526a91a42562bb727993584c06a4f038fb028e5b357ce75313b',
          cache='dd13f5913a6a11778bc1b6924ee5dd117ca8599034494f9add23e38e6b21842a')
FEE=D('0.0005')


def payoff(side,geometry,state,horizon_close=None):
    ref,sl,tp,risk=(D(str(geometry[k])) for k in ('signal_reference','stop_price','target_price','risk_distance'))
    direction=D(1 if side=='long' else -1) if side in ('long','short') else None
    if direction is None or not all(v.is_finite() and v>0 for v in (ref,sl,tp,risk)):raise ValueError('geometry')
    if (side=='long' and not sl<ref<tp) or (side=='short' and not tp<ref<sl):raise ValueError('geometry_side')
    exit_price=(sl if state=='STOP_FIRST' else tp if state=='TARGET_FIRST' else
                D(str(horizon_close)) if state=='NO_TOUCH' and horizon_close is not None else None)
    if exit_price is None:return dict(known=False,valuation='UNRESOLVED_NO_IMPUTATION')
    gross_fraction=direction*(exit_price/ref-1);fee_fraction=FEE*(1+exit_price/ref)
    gross_r=direction*(exit_price-ref)/risk;fee_r=FEE*(ref+exit_price)/risk
    return dict(known=True,valuation='ORIGINAL_BOUNDARY_PROXY' if state!='NO_TOUCH' else 'MARKED120M_NOT_RUNTIME_EXIT',
        entry=str(ref),exit=str(exit_price),fee_per_leg=str(FEE),
        gross_fraction=str(gross_fraction),fee_fraction=str(fee_fraction),net_fraction=str(gross_fraction-fee_fraction),
        gross_r=str(gross_r),fee_r=str(fee_r),net_r=str(gross_r-fee_r),
        actual_fill=False,funding_spread_slippage_included=False)


def stats(rows):
    known=[r for r in rows if r['payoff']['known']]
    resolved=[r for r in known if r['path_state'] in ('TARGET_FIRST','STOP_FIRST')]
    untouched=[r for r in known if r['path_state']=='NO_TOUCH']
    return dict(n=len(rows),states=dict(Counter(r['path_state'] for r in rows)),
        known120mproxy=len(known),unknown=len(rows)-len(known),resolved_only_n=len(resolved),marked_no_touch_n=len(untouched),
        resolved_only_net_r_sum=str(sum((D(r['payoff']['net_r']) for r in resolved),D(0))),
        resolved_only_gross_r_sum=str(sum((D(r['payoff']['gross_r']) for r in resolved),D(0))),
        known120mproxy_net_r_mean=str(mean(D(r['payoff']['net_r']) for r in known)) if known else None,
        known120mproxy_net_r_median=str(median(D(r['payoff']['net_r']) for r in known)) if known else None,
        known120mproxy_net_fraction_mean=str(mean(D(r['payoff']['net_fraction']) for r in known)) if known else None,
        known120mproxy_net_fraction_median=str(median(D(r['payoff']['net_fraction']) for r in known)) if known else None,
        known120mproxy_fee_r_mean=str(mean(D(r['payoff']['fee_r']) for r in known)) if known else None,
        known120mproxy_positive=sum(D(r['payoff']['net_fraction'])>0 for r in known),
        economic_validation=False)


def summarize(rows):
    groups=defaultdict(list);daily=defaultdict(list);market=defaultdict(list)
    for r in rows:
        for status in ('ALL',r['structural']):
            for route in ('ALL',r['route']):
                key=(r['side'],status,route,r['oi_sign'],r['flow_sign']);groups[key].append(r)
        market[(r['side'],r['market'],r['oi_sign'],r['flow_sign'])].append(r)
        date=datetime.fromtimestamp(r['close_time']/1000,timezone.utc).date().isoformat()
        daily[(date,r['side'],r['structural'],r['oi_sign'],r['flow_sign'])].append(r)
    return dict(groups=[dict(zip(('side','structural','route','oi_sign','flow_sign'),key),**stats(rs))
                        for key,rs in sorted(groups.items())],
        daily=[dict(zip(('date','side','structural','oi_sign','flow_sign'),key),**stats(rs))
               for key,rs in sorted(daily.items())],
        market_groups=[dict(zip(('side','market','oi_sign','flow_sign'),key),**stats(rs)) for key,rs in sorted(market.items())])


def analyze(joint,source,paths,obs):
    controls={identity(c):c for c in source['rows']};native={identity(c):c for c in paths['rows']}
    if len(controls)!=len(source['rows']) or len(native)!=len(paths['rows']):raise ValueError('duplicate_identity')
    rows=[];seen=set()
    for j in joint['rows']:
        key=identity(j)
        if key in seen:raise ValueError('duplicate_joint')
        seen.add(key);c,n=controls[key],native[key]
        for field in ('symbol','side','close_time'):
            if j[field]!=c[field] or j[field]!=n[field]:raise ValueError('owner_identity')
        if j['structural']!=c['structural'] or j['structural']!=n['status'] or j['price_path']!=c['path']:
            raise ValueError('original_scope_changed')
        p=dict(c['original_geometry'],barrier_price=n['original_geometry']['barrier_price'])
        for field in ('signal_reference','stop_price','target_price','risk_distance'):
            if p[field]!=n['original_geometry'][field]:raise ValueError('geometry_changed')
        fake=dict(result=p,side=c['side'],close_time=c['close_time'])
        clocks=obs.get(c['symbol'],{})
        try:measured=replay(fake,clocks)
        except (ValueError,KeyError) as exc:measured=dict(state='UNKNOWN',reason=str(exc))
        if measured!=n['path']:raise ValueError('full_path_replay_changed')
        state=measured['state'];end_close=None
        if state=='NO_TOUCH' and measured['full_forward_coverage']:
            end=c['close_time']+24*300000;variants=clocks[end]
            values={D(b['close']) for b in variants}
            if len(values)!=1:raise ValueError('horizon_close_conflict')
            end_close=str(values.pop())
        result=payoff(c['side'],p,state,end_close)
        rows.append(dict(candidate=j['candidate'],symbol=j['symbol'],side=j['side'],close_time=j['close_time'],
            versions=j['versions'],structural=j['structural'],market=c['market'],route=n['route'],oi_sign=j['oi_sign'],flow_sign=j['flow']['sign'],
            path_state=state,original_geometry=p,first_touch_close=measured.get('first_touch_close'),payoff=result))
    if seen!=set(controls) or seen!=set(native):raise ValueError('full_original_population_required')
    return dict(rows=rows,**summarize(rows),denominator=len(rows),all_native_paths_replayed=True,
        fee_role='ASSUMED_5BP_PER_LEG_NOT_VERIFIED_ACCOUNT_FEE',horizon_role='120M_PROXY_NOT_24H_RUNTIME',
        runtime_authority='NONE',economic_validation=False,threshold_search=False,request_count=0,financial_writes=0)


def run(stage,output):
    files=dict(joint='successor_joint_participation_20261012_v1.json',source='successor_selection_paths_20261011_v1.json',
        native_paths='successor_native_geometry_paths_20261011_v1.json',cache='successor_native_geometry_ohlc_20261011_v1.json.gz')
    raw={name:(stage/file).read_bytes() for name,file in files.items()}
    for name,data in raw.items():
        if len(data)>32*1024**2 or hashlib.sha256(data).hexdigest()!=PINS[name]:raise ValueError('pin:'+name)
    import io
    with gzip.GzipFile(fileobj=io.BytesIO(raw['cache'])) as stream:decoded=stream.read(128*1024**2+1)
    if len(decoded)>128*1024**2:raise ValueError('decoded_bound')
    cache=json.loads(decoded);p=json.loads(raw['native_paths'])
    if cache['proof']!=p['proof'] or cache['inventory_sha256']!=p['inventory_sha256']:raise ValueError('frozen_archive_identity')
    obs={s:{int(t):v for t,v in clocks.items()} for s,clocks in cache['observations'].items()}
    result=analyze(json.loads(raw['joint']),json.loads(raw['source']),p,obs)
    result.update(input_hashes=PINS,implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','daily','groups','market_groups')}))
    print(json.dumps([g for g in result['groups'] if g['structural']=='ENTRY_WINDOW_OBSERVED' and g['route']=='ALL']))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--stage',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();run(a.stage,a.output)

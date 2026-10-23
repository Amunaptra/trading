"""Prior completed-bar level transgression, not global impulse age or entry filter."""
import argparse
from collections import Counter
from decimal import Decimal as D
import gzip
import hashlib
import io
import json
from pathlib import Path
from tools.analyze_successor_native_geometry_paths import choose
from tools.diagnose_successor_level_entry_pair import INVENTORY_SHA, CACHE_SHA, BASELINE_SHA, FIVE
from tools.analyze_successor_market_component import SOURCES
from tools.analyze_successor_impulse_origin import measure as validate_prefix

RISK_SHA='c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654'

def measure(c,obs):
    p=c['result'];side=c['side'];decision=p['decision_time'];first=p['first_breakout_close_time']
    if side not in ('long','short') or not decision<first<=p['signal_close_time']<p['as_of_ms']:
        raise ValueError('native_clocks')
    if (first-decision)%FIVE or (first-decision)>12*FIVE:raise ValueError('context_span')
    level=D(str(p['frozen_breakout_level']));sign=D(1 if side=='long' else -1)
    bars=obs.get(c['symbol'],{});prior=[]
    for at in range(decision+FIVE,first+1,FIVE):
        b=choose(bars.get(at,[]),p['as_of_ms'])
        beyond=sign*(D(str(b['close']))-level)>0
        if beyond != (at==first):raise ValueError('first_closed_cross_mismatch')
        if at<first and (D(str(b['high']))>level if side=='long' else D(str(b['low']))<level):prior.append(at)
    return dict(quality='OBSERVED_CAUSAL_CONTEXT',
        classification='PRIOR_COMPLETED_BAR_TRADED_BEYOND_LEVEL' if prior else 'NO_PRIOR_COMPLETED_BAR_BEYOND_LEVEL',
        prior_bar_count=len(prior),first_prior_bar_close=prior[0] if prior else None,
        prior_bar_close_to_first_close_ms=first-prior[0] if prior else None,
        context_start=decision,first_closed_cross=first,
        exact_intrabar_first_cross_time=None,global_impulse_origin_identified=False)

def analyze(controls,obs,baseline,risk,prefixes=None):
    prefixes=prefixes or {}
    mapped={r['candidate']:r for r in baseline}; owners={r['candidate']:r for r in risk if r['cohort']=='original170'}
    ids={c['candidate_id'] for c in controls}
    if len(ids)!=len(controls) or len(mapped)!=len(baseline) or set(mapped)!=ids or not set(owners)<=ids:
        raise ValueError('population_identity')
    rows=[]
    for c in controls:
        cid=c['candidate_id']
        try:
            own=prefixes.get(cid)
            if own is not None:
                validate_prefix(own)
                if own['symbol']!=c['symbol'] or own['side']!=c['side']:raise ValueError('prefix_identity')
                for field in ('decision_time','first_breakout_close_time','signal_close_time','as_of_ms'):
                    if own['pattern'][field]!=c['result'][field]:raise ValueError('prefix_clock')
                if D(str(own['pattern']['frozen_breakout_level']))!=D(str(c['result']['frozen_breakout_level'])):
                    raise ValueError('prefix_level')
                own_obs={c['symbol']:{b['close_time']:[b] for b in own['causal_pre_bars']}}
                e=measure(c,own_obs)
                e['evidence_source']='PINNED_ORIGINAL_CANDIDATE_CAUSAL_PREFIX'
            else:
                e=measure(c,obs)
                e['evidence_source']='PINNED_DERIVED_OHLC_CACHE'
        except (ValueError,KeyError,TypeError) as exc:e=dict(quality='UNKNOWN',classification='UNKNOWN',reason=str(exc))
        owner=owners.get(cid)
        if owner and (owner['side']!=c['side'] or owner['symbol']!=c['symbol']):raise ValueError('owner_identity')
        rows.append(dict(candidate=cid,symbol=c['symbol'],side=c['side'],route=c['result']['route'],
            source_state=c['result']['status'],evidence=e,original_price_path_state=mapped[cid]['path']['state'],
            actual_original170=owner is not None,actual_net=owner['net'] if owner else None,
            actual_gross=owner['gross'] if owner else None,actual_commission=owner['commission'] if owner else None,
            actual_outcome=owner['outcome'] if owner else None))
    groups=[]
    for population in ('ALL_PATTERNS','ACTUAL170'):
        for side,route,source_state,label in sorted({(r['side'],r['route'],r['source_state'],r['evidence']['classification']) for r in rows}):
            rs=[r for r in rows if (r['side'],r['route'],r['source_state'],r['evidence']['classification'])==(side,route,source_state,label)
                and (population=='ALL_PATTERNS' or r['actual_original170'])]
            if not rs:continue
            groups.append(dict(population=population,side=side,route=route,source_state=source_state,label=label,n=len(rs),
                price_states=dict(Counter(r['original_price_path_state'] for r in rs)),
                actual_outcomes=dict(Counter(r['actual_outcome'] for r in rs if r['actual_original170'])),
                actual_net=str(sum((D(r['actual_net']) for r in rs if r['actual_original170']),D(0))) if population=='ACTUAL170' else None))
    return dict(rows=rows,groups=groups,runtime_authority='NONE',financial_writes=0,exchange_requests=0,
        economic_validation=False,threshold_search=False,exact_intrabar_time_verified=False,
        global_impulse_origin_identified=False,causal_loss_explanation_verified=False)

def main():
    p=argparse.ArgumentParser()
    for name in ('inventory','cache','baseline','risk','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--prefix-dir',type=Path,required=True)
    a=p.parse_args()
    def read(path,pin):
        if path.stat().st_size>256*1024**2:raise ValueError('size_bound')
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=pin:raise ValueError('input_pin')
        return raw
    inv=json.loads(read(a.inventory,INVENTORY_SHA));old=json.loads(read(a.baseline,BASELINE_SHA));risk=json.loads(read(a.risk,RISK_SHA))
    with gzip.GzipFile(fileobj=io.BytesIO(read(a.cache,CACHE_SHA))) as f:decoded=f.read(64*1024**2+1)
    if len(decoded)>64*1024**2:raise ValueError('decompression_bound')
    cache=json.loads(decoded)
    if cache['proof']['captured_head']!=inv['proof']['captured_head']:raise ValueError('head_mismatch')
    obs={s:{int(t):v for t,v in clocks.items()} for s,clocks in cache['observations'].items()}
    controls=[c for c in inv['patterns'] if c['result'].get('pattern_observed') is True]
    if len(controls)!=2286 or len(risk['rows'])!=204:raise ValueError('population_size')
    if {r['candidate'] for r in risk['rows'] if r['cohort']=='original170'}!={r['candidate'] for r in inv['actual_lineage']}:
        raise ValueError('original170_membership')
    prefixes={}
    for name,(count,pin) in SOURCES.items():
        data=json.loads(read(a.prefix_dir/name,pin))
        if len(data['rows'])!=count:raise ValueError('prefix_count')
        for row in data['rows']:
            if row['candidate'] in prefixes:raise ValueError('duplicate_prefix')
            prefixes[row['candidate']]=row
    if set(prefixes)!={r['candidate'] for r in inv['actual_lineage']}:raise ValueError('prefix_membership')
    result=analyze(controls,obs,old['rows'],risk['rows'],prefixes)
    result.update(input_pins=dict(inventory=INVENTORY_SHA,cache=CACHE_SHA,baseline=BASELINE_SHA,risk=RISK_SHA),
        prefix_input_pins=SOURCES,
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps(dict(n=len(result['rows']),groups=[g for g in result['groups'] if g['population']=='ACTUAL170'])))

if __name__=='__main__':main()

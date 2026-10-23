"""Same111source entries, explicit three-bar versus existing owner-origin arm.

Continuous price ownership is reconstructed from retained causal observations;
history before each symbol's first24bar prefix stays unknown. This is NOT a new
entry gate, a unique financial invalidation truth or an executable backtest.
"""
import argparse
from collections import Counter,defaultdict
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from statistics import median
from research_lab.cpc_successor_v1 import price_hierarchy_owner_v3 as owner
from research_lab.cpc_successor_v1.price_owned_entry_planner_v3 import stop_evidence
from tools.analyze_successor_signal_price_paths import path

RESOLVED={'PUBLIC_STOP_LEVEL_FIRST','PUBLIC_TARGET_LEVEL_FIRST'}


def contact(entry,stop,target,clock,bars,side):
    sign=D(1 if side=='long' else -1);risk=sign*(entry-stop)
    if risk<=0 or sign*(target-entry)<=0:raise ValueError('financial_geometry')
    proposal=dict(entry_reference=str(entry),stop_price=str(stop),target_price=str(target),
        risk_distance=str(risk),original_close_time=clock)
    try:result=path(proposal,bars,side)
    except ValueError as exc:
        if str(exc)!='future_price_path_gap':raise
        return dict(status='PUBLIC_PRICE_GAP_UNKNOWN')
    result['trigger_reward_r']=str(sign*(target-entry)/risk)
    if result['status'] in RESOLVED:
        level=target if result['status']=='PUBLIC_TARGET_LEVEL_FIRST' else stop
        result['level_return_bp_arithmetic']=str(sign*(level-entry)/entry*10000)
    return result


def analyze(cohort,prefixes):
    indexed={r['candidate']:r for r in prefixes['rows']};ids={r['candidate'] for r in cohort['rows']}
    if len(indexed)!=len(prefixes['rows']) or ids!=set(indexed) or len(ids)!=len(cohort['rows']):raise ValueError('whole_source_identity')
    by_symbol=defaultdict(list);prices=defaultdict(dict);overlaps=0
    def add(symbol,r):
        nonlocal overlaps
        t=r['close_time'];old=prices[symbol].get(t)
        if old:
            if any(D(str(old[k]))!=D(str(r[k])) for k in ('open','high','low','close')):raise ValueError('retained_price_conflict')
            overlaps+=1
            if r['received_at_ms']>=old['received_at_ms']:return
        prices[symbol][t]=r
    for source in cohort['rows']:
        cid=source['candidate'];prefix=indexed[cid]
        if (prefix['symbol'],prefix['side'],prefix['close_time'])!=(source['symbol'],source['side'],source['close_time']):raise ValueError('prefix_identity')
        if len(prefix['receipts'])!=24 or prefix['receipts'][-1]['close_time']!=source['close_time']:raise ValueError('original_prefix24')
        for r in prefix['receipts']:
            if r['received_at_ms']>source['native']['as_of_ms']:raise ValueError('late_original_prefix')
            add(source['symbol'],r)
        for r in source['public_bars']:add(source['symbol'],r)
        by_symbol[source['symbol']].append(source)
    rows=[];consumed=0;failures=[]
    for symbol,sources in sorted(by_symbol.items()):
        sources.sort(key=lambda r:(r['close_time'],r['side']));first=sources[0]
        begin=indexed[first['candidate']]['receipts'][0]['close_time']
        state=owner.create(symbol,context_close=first['native']['decision_time'],as_of_ms=first['native']['as_of_ms'])
        last=None
        for source in sources:
            native=source['native'];at=native['as_of_ms'];clock=source['close_time'];side=source['side'];sign=D(1 if side=='long' else -1)
            state=owner.refresh_context(state,native['decision_time'],as_of_ms=at)
            available=[r for t,r in sorted(prices[symbol].items()) if begin<=t<=clock and (last is None or t>last) and r['received_at_ms']<=at]
            for r in available:
                if last is not None and r['close_time']!=last+300000:raise ValueError('continuous_owner_price_gap')
                state=owner.consume(state,r,as_of_ms=at).owner;last=r['close_time'];consumed+=1
            if last!=clock:raise ValueError('current_source_price_not_known')
            recent=state.price.parent.recent
            three=stop_evidence(recent,None,side,'CURRENT_CLOSED_3X5M_ENVELOPE')
            if D(three['price'])!=D(str(native['stop_price'])):raise ValueError('native_three_bar_stop_parity')
            entry=D(str(native['signal_reference']));original_stop=D(three['price']);target=D(str(native['target_price']))
            parent=getattr(state.price.parent,side);child=getattr(state.price,side+'_child')
            active=(child if child is not None and child.failed_at is None else parent) if parent is not None and parent.failed_at is None else None
            base=contact(entry,original_stop,target,clock,source['public_bars'],side)
            result=dict(candidate=source['candidate'],symbol=symbol,side=side,close_time=clock,
                native_stop=str(original_stop),entry_reference=str(entry),original_target=str(target),
                native_path=base,owner_origin_quality='NO_ACTIVE_OWNER_IN_RETAINED_PREFIX',
                owner_prefix_start=begin,unknown_history_before_prefix=True,
                continuous_price_revision=state.price_revision,actual_manager_simulated=False)
            if active is not None:
                structural=stop_evidence(recent,active,side,'ACTIVE_CHILD_OR_PARENT_CONFIRMED_PRICE_ORIGIN')
                stop=D(structural['price']);risk=sign*(entry-stop);original_risk=sign*(entry-original_stop)
                if risk>0:
                    alternative_target=entry+sign*2*risk
                    fixed=contact(entry,stop,target,clock,source['public_bars'],side)
                    recomputed=contact(entry,stop,alternative_target,clock,source['public_bars'],side)
                    result.update(owner_origin_quality='MEASURED_CONVENTION_NOT_UNIQUE_FINANCIAL_INVALIDATION',
                        owner_stop_evidence=structural,stop_distance_multiplier=str(risk/original_risk),
                        owner_stop_relation='WIDER' if risk>original_risk else 'TIGHTER' if risk<original_risk else 'SAME',
                        fixed_original_target_path=fixed,recomputed_2r_target=str(alternative_target),
                        recomputed_2r_path=recomputed,owner_origin_failure_basis='EXISTING_OWNER_FAILS_ON_CLOSE_NOT_A_PROMISED_WICK_STOP')
                else:result['owner_origin_quality']='NONPOSITIVE_OWNER_STOP_GEOMETRY'
            rows.append(result)
    groups=defaultdict(list)
    for r in rows:
        for k in ('ALL',r['side'],r['owner_origin_quality']):groups[k].append(r)
    summary={}
    for key,members in sorted(groups.items()):
        measurable=[r for r in members if 'fixed_original_target_path' in r]
        values=[D(r['stop_distance_multiplier']) for r in measurable]
        arms={}
        for arm in ('fixed_original_target_path','recomputed_2r_path'):
            paired=[r for r in measurable if r['native_path']['status'] in RESOLVED and r[arm]['status'] in RESOLVED]
            arms[arm]=dict(statuses=dict(Counter(r[arm]['status'] for r in measurable)),common_resolved=len(paired),
                native_common_price_return_bp_arithmetic=str(sum((D(r['native_path']['level_return_bp_arithmetic']) for r in paired),D(0))),
                alternative_common_price_return_bp_arithmetic=str(sum((D(r[arm]['level_return_bp_arithmetic']) for r in paired),D(0))))
        summary[key]=dict(count=len(members),measurable_owner_stops=len(measurable),
            native_paths=dict(Counter(r['native_path']['status'] for r in members)),
            owner_relations=dict(Counter(r['owner_stop_relation'] for r in measurable)),
            median_distance_multiplier=str(median(values)) if values else None,arms=arms)
    return dict(rows=rows,groups=summary,source_count=len(rows),consumed_unique_prefix_bars=consumed,
        exact_price_overlap_checks=overlaps,integrity_failures=failures,
        original_entries_unchanged=True,fixed_target_and_recomputed_target_are_distinct=True,
        no_active_owner_is_unknown_not_trade_rejection=True,level_arithmetic_not_fill_or_portfolio_returns=True,
        economic_cure=False,threshold_fit=False,capital_allocation_changed=False,
        financial_writes=0,exchange_requests=0,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    for k in ('cohort','prefixes','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('cohort','prefixes')};data={k:json.loads(v) for k,v in raw.items()}
    if hashlib.sha256(raw['cohort']).hexdigest()!=data['prefixes']['cohort_sha256']:raise ValueError('cohort_pin')
    out=analyze(data['cohort'],data['prefixes']);out['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()

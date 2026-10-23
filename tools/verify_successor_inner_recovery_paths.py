"""Independent saved-price boundary replay; no production follower imports."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from statistics import median

FIVE=300000;DAY=86400000


def main():
    p=argparse.ArgumentParser()
    for k in ('archive','cohort','local','nas','output'):p.add_argument('--'+k,type=Path,required=True)
    args=p.parse_args();raw={k:getattr(args,k).read_bytes() for k in ('archive','cohort','local','nas')}
    hashes={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()};data={k:json.loads(v) for k,v in raw.items()}
    if hashes['archive']!='a4d35e7f12be630e4c9c41488937fa766179944be8effdf192b3be50c157b433' or hashes['cohort']!='c0c572a90410060a71b50f3ab3a9c4394d92658d81d8a1c56e294a783ef03de1':
        raise ValueError('source_pin')
    if data['local']!=data['nas']:raise ValueError('full_platform_exact')
    outputs=data['nas'];source={r['event_id']:r for r in data['cohort']['events']
        if r['end_state']=='FIRST_INNER_RECLAIM_OBSERVED_NOT_ENTRY_AUTHORITY'}
    if len(source)!=22 or {r['event_id'] for r in outputs['rows']}!=set(source):raise ValueError('full_trigger_population')
    counts=Counter();risks=[];targets=[];known=[];unknown=[]
    for row in outputs['rows']:
        event=source[row['event_id']]['latest'];result=row['path'];side=event['side'];sign=D(1 if side=='long' else -1)
        prices=data['archive']['histories'][event['symbol']];trigger=next(p for p in prices if p['close_time']==event['trigger_at'])
        if row['original_knowledge_cutoff']!=trigger['received_at_ms']:raise ValueError('knowledge_clock')
        entry=D(str(trigger['close']));stop=D(str(event['stop']));target=D(str(event['target']))
        risk=sign*(entry-stop);reward=sign*(target-entry)
        if (D(result['reference']),D(result['stop']),D(result['target']))!=(entry,stop,target):raise ValueError('original_geometry')
        if D(result['risk_fraction'])!=risk/entry or D(result['target_fraction'])!=reward/entry or D(result['gross_target_r'])!=reward/risk:
            raise ValueError('geometry_units')
        state='RIGHT_CENSORED';exit=None;exit_clock=None;count=0;last=event['trigger_at']
        for bar in [b for b in prices if event['trigger_at']<b['close_time']<=event['trigger_at']+DAY]:
            at=bar['close_time']
            if at-last!=FIVE:state='UNKNOWN_FORWARD_GAP';break
            last=at;count+=1;o,h,l,c=(D(str(bar[k])) for k in ('open','high','low','close'))
            hit_stop=l<=stop if side=='long' else h>=stop
            hit_target=h>=target if side=='long' else l<=target
            if hit_stop or hit_target:
                exit_clock=at
                if at-FIVE+1<trigger['received_at_ms']:state='PRE_VISIBLE_TOUCH_UNKNOWN_CLOCK';break
                if hit_stop and hit_target:state='SAME_BAR_BOTH_UNKNOWN';break
                if sign*(o-stop)<=0 or sign*(o-target)>=0:state='OPEN_GAP_TOUCH_NOT_FILL';break
                state='STOP_FIRST' if hit_stop else 'TARGET_FIRST';exit=stop if hit_stop else target;break
            if at==event['trigger_at']+DAY:state='HORIZON_PRICE_MARK_NOT_FILL';exit=c;exit_clock=at;break
        if result['state']!=state or result['exit_close_time']!=exit_clock or result['observed_post_bars']!=count:
            raise ValueError('independent_path_state')
        if result['known_price_payoff']!=(exit is not None):raise ValueError('unknown_imputed')
        if exit is not None:
            fraction=sign*(exit/entry-1);net=fraction-D('.001')
            if D(result['gross_fraction'])!=fraction or D(result['gross_r'])!=sign*(exit-entry)/risk or D(result['stress_net_fraction'])!=net or D(result['stress_net_r'])!=net/(risk/entry):
                raise ValueError('payoff_arithmetic')
            known.append(net)
        else:unknown.append((risk/entry,reward/entry))
        counts[state]+=1;risks.append(reward/risk);targets.append(reward/entry)
    known_sum=sum(known,D(0))
    diagnostics=dict(median_original_target_r=str(median(risks)),target_r_below_one=sum(r<1 for r in risks),
        target_fraction_at_or_below_10bp=sum(t<=D('.001') for t in targets),
        hypothetical_unknown_all_stop_mean_bp=str((known_sum+sum((-r-D('.001') for r,t in unknown),D(0)))/22*10000),
        hypothetical_unknown_all_target_mean_bp=str((known_sum+sum((t-D('.001') for r,t in unknown),D(0)))/22*10000),
        bound_role='EXPLORATORY_IDEAL_BARRIER_MARK_COMPLETIONS_NOT_FILL_BOUNDS_OR_QUALIFICATION')
    proof=dict(input_hashes=hashes,all22_platform_source_geometry_clock_path_and_payoff_replayed_exact=True,
        states=dict(counts),geometry_diagnostics=diagnostics,economic_validation=False,
        actual_fills_or_fees=False,unresolved_not_imputed=True,financial_writes=0,exchange_requests=0)
    with args.output.open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()

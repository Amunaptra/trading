"""Independent all-birth participation and confirmation boundary arithmetic."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

FIVE=300000;DAY=86400000


def path_check(arm,event,prices):
    at=arm['entry_close'];asof=arm['knowledge_cutoff'];result=arm['path'];sign=D(1 if event['side']=='long' else -1)
    raw=next(r for r in prices if r['close_time']==at)
    if raw['received_at_ms']!=asof or D(str(raw['close']))!=D(arm['reference']):raise ValueError('actual_receipt_reference')
    entry=D(arm['reference']);stop=D(str(event['stop']));target=D(str(event['target']));risk=sign*(entry-stop);reward=sign*(target-entry)
    if (D(result['reference']),D(result['stop']),D(result['target']))!=(entry,stop,target) or D(result['gross_target_r'])!=reward/risk:
        raise ValueError('same_original_geometry')
    state='RIGHT_CENSORED';exit=None;exit_at=None;last=at;count=0
    for r in [r for r in prices if at<r['close_time']<=at+DAY]:
        t=r['close_time']
        if t-last!=FIVE:state='UNKNOWN_FORWARD_GAP';break
        last=t;count+=1;o,h,l,c=(D(str(r[k])) for k in ('open','high','low','close'))
        sl=l<=stop if sign>0 else h>=stop;tp=h>=target if sign>0 else l<=target
        if sl or tp:
            exit_at=t
            if t-FIVE+1<asof:state='PRE_VISIBLE_TOUCH_UNKNOWN_CLOCK';break
            if sl and tp:state='SAME_BAR_BOTH_UNKNOWN';break
            if sign*(o-stop)<=0 or sign*(o-target)>=0:state='OPEN_GAP_TOUCH_NOT_FILL';break
            state='STOP_FIRST' if sl else 'TARGET_FIRST';exit=stop if sl else target;break
        if t==at+DAY:state='HORIZON_PRICE_MARK_NOT_FILL';exit=c;exit_at=t;break
    if result['state']!=state or result['exit_close_time']!=exit_at or result['observed_post_bars']!=count:
        raise ValueError('independent_path')
    if arm['known_policy_value']!=(exit is not None):raise ValueError('unknown_not_zero')
    if exit is not None:
        fraction=sign*(exit/entry-1);net=fraction-D('.001')
        expected=dict(gross_fraction=fraction,gross_r=sign*(exit-entry)/risk,stress_net_fraction=net,stress_net_r=net/(risk/entry))
        if any(D(result[k])!=v for k,v in expected.items()) or D(arm['stress_policy_fraction'])!=net:raise ValueError('payoff_arithmetic')
    elif arm['stress_policy_fraction'] is not None:raise ValueError('unknown_imputed')


def main():
    p=argparse.ArgumentParser()
    for k in ('archive','cohort','wait','local','nas','output'):p.add_argument('--'+k,type=Path,required=True)
    args=p.parse_args();raw={k:getattr(args,k).read_bytes() for k in ('archive','cohort','wait','local','nas')}
    hashes={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()};data={k:json.loads(v) for k,v in raw.items()}
    pins={'archive':'a4d35e7f12be630e4c9c41488937fa766179944be8effdf192b3be50c157b433',
        'cohort':'c0c572a90410060a71b50f3ab3a9c4394d92658d81d8a1c56e294a783ef03de1',
        'wait':'3899c0ce6a8f5ff3c2a24baa82487b114bdb31d41ed5e1b9918a7861b60440fd'}
    if any(hashes[k]!=v for k,v in pins.items()) or data['local']!=data['nas']:raise ValueError('source_full_platform_parity')
    result=data['nas'];cohort={r['event_id']:r for r in data['cohort']['events']};wait={r['event_id']:r for r in data['wait']['rows']}
    if len(result['rows'])!=199 or {r['event_id'] for r in result['rows']}!=set(cohort):raise ValueError('all_births')
    for r in result['rows']:
        item=cohort[r['event_id']];birth=item['birth'];event=birth['event'];early=r['confirmation'];late=r['inner_reclaim']
        if event['phase']=='TARGET_ALREADY_REVISITED':
            if early['status']!='NO_ENTRY' or early['stress_policy_fraction']!='0':raise ValueError('no_return_resurrection')
        else:
            if early['entry_close']!=event['born_at'] or early['knowledge_cutoff']!=birth['observed_at']:raise ValueError('causal_confirmation_entry')
            path_check(early,event,data['archive']['histories'][event['symbol']])
        if r['event_id'] in wait:
            if late['path']!=wait[r['event_id']]['path']:raise ValueError('verified_wait_path_changed')
            path_check(late,event,data['archive']['histories'][event['symbol']])
        elif item['end_state']=='CENSORED_PENDING_AT_ARCHIVE_END':
            if late['status']!='POLICY_CENSORED' or late['stress_policy_fraction'] is not None:raise ValueError('pending_policy_unknown')
        elif late['status']!='NO_ENTRY' or late['stress_policy_fraction']!='0':raise ValueError('genuine_policy_no_entry')
    pairs=[]
    for r in result['rows']:
        a,b=r['confirmation'],r['inner_reclaim']
        if all(v['path'] is not None and v['known_policy_value'] for v in (a,b)):
            delta=D(a['stress_policy_fraction'])-D(b['stress_policy_fraction'])
            pairs.append(dict(event_id=r['event_id'],symbol=r['symbol'],side=r['side'],confirmation_state=a['path']['state'],
                inner_state=b['path']['state'],confirmation_minus_inner_stress_fraction=str(delta)))
    if pairs!=result['common_known_pairs']:raise ValueError('all_common_known_pairs')
    paired_known_mean={arm:str(sum((D(next(r[arm]['stress_policy_fraction'] for r in result['rows'] if r['event_id']==v['event_id']))
                                for v in pairs),D(0))/len(pairs)*10000) for arm in ('confirmation','inner_reclaim')}
    proof=dict(input_hashes=hashes,all199_full_platform_and_participation_policy_exact=True,
        all158_confirmation_and22_wait_raw_paths_and_payoffs_exact=True,all_original_absolute_stops_targets_and_receipt_clocks=True,
        common_known_pairs=len(pairs),common_known_means_stress_bp=paired_known_mean,
        common_known_conditioned_on_future_not_policy=True,economic_validation=False,actual_fills_or_fees=False,
        financial_writes=0,exchange_requests=0)
    with args.output.open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()

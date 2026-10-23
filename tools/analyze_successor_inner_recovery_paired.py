"""All-birth fixed SL/target entry-clock comparison, no future-selected policy."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_inner_recovery_paths import follow,ARCHIVE_SHA,COHORT_SHA

WAIT_SHA='3899c0ce6a8f5ff3c2a24baa82487b114bdb31d41ed5e1b9918a7861b60440fd'


def empty(status,reason,known):
    return dict(status=status,reason=reason,reference=None,knowledge_cutoff=None,entry_close=None,path=None,
                known_policy_value=known,stress_policy_fraction='0' if known else None)


def entered(event,raw,at,prices):
    path=follow(event['side'],raw['close'],event['stop'],event['target'],raw['close_time'],at,prices)
    return dict(status='REFERENCE_ENTRY_NOT_AUTHENTICATED_FILL',reason=None,reference=str(D(str(raw['close']))),
        knowledge_cutoff=at,entry_close=raw['close_time'],path=path,
        known_policy_value=path['known_price_payoff'],stress_policy_fraction=path['stress_net_fraction'])


def summary(rows,arm):
    selected=[r[arm] for r in rows];entries=[r for r in selected if r['path'] is not None]
    known_entries=[r for r in entries if r['path']['known_price_payoff']]
    known=[D(r['stress_policy_fraction']) for r in selected if r['known_policy_value']]
    def avg(field):return str(sum((D(r['path'][field]) for r in known_entries),D(0))/len(known_entries)) if known_entries else None
    return dict(births=len(selected),reference_entries=len(entries),no_entry=sum(r['status']=='NO_ENTRY' for r in selected),
        policy_censored=sum(r['status']=='POLICY_CENSORED' for r in selected),known_entry_payoffs=len(known_entries),
        unknown_entry_payoffs=len(entries)-len(known_entries),known_participation_values=len(known),
        statuses=dict(Counter(r['status'] for r in selected)),entry_path_states=dict(Counter(r['path']['state'] for r in entries)),
        mean_known_entry_gross_r=avg('gross_r'),mean_known_entry_stress_r=avg('stress_net_r'),
        mean_known_entry_stress_fraction=avg('stress_net_fraction'),
        sum_known_equal_notional_policy_fraction=str(sum(known,D(0))),
        known_values_only_not_overall_expectancy=True)


def analyze(cohort,archive,wait):
    events=cohort['events'];wait_map={r['event_id']:r for r in wait['rows']}
    triggered={r['event_id'] for r in events if r['end_state']=='FIRST_INNER_RECLAIM_OBSERVED_NOT_ENTRY_AUTHORITY'}
    if len(wait_map)!=len(wait['rows']) or set(wait_map)!=triggered:raise ValueError('full_wait_trigger_scope')
    trigger_records={r['event']['event_id']:r for r in cohort['records'] if r['kind']=='EVENT_PHASE'
        and r['event']['phase']=='FIRST_INNER_RECLAIM_OBSERVED_NOT_ENTRY_AUTHORITY'}
    rows=[];seen=set()
    for item in events:
        birth=item['birth'];event=birth['event'];eid=event['event_id'];symbol=event['symbol']
        if eid in seen:raise ValueError('duplicate_birth')
        seen.add(eid);prices=archive['histories'][symbol];clock=event['born_at']
        index=next(i for i,r in enumerate(prices) if r['close_time']==clock);raw=prices[index]
        if raw['received_at_ms']!=birth['observed_at']:raise ValueError('original_birth_receipt')
        if event['phase']=='TARGET_ALREADY_REVISITED':
            early=empty('NO_ENTRY','TARGET_RETURN_ALREADY_OCCURRED',True)
        else:
            early=entered(event,raw,birth['observed_at'],prices[index+1:])
        if eid in wait_map:
            value=wait_map[eid];phase=trigger_records[eid]
            if value['original_knowledge_cutoff']!=phase['observed_at'] or value['trigger_close']!=item['latest']['trigger_at']:
                raise ValueError('original_wait_receipt')
            if (D(value['path']['stop']),D(value['path']['target']))!=(D(str(event['stop'])),D(str(event['target']))):
                raise ValueError('absolute_geometry_changed')
            late=dict(status='REFERENCE_ENTRY_NOT_AUTHENTICATED_FILL',reason=None,reference=value['path']['reference'],
                knowledge_cutoff=value['original_knowledge_cutoff'],entry_close=value['trigger_close'],path=value['path'],
                known_policy_value=value['path']['known_price_payoff'],stress_policy_fraction=value['path']['stress_net_fraction'])
        elif item['end_state']=='CENSORED_PENDING_AT_ARCHIVE_END':late=empty('POLICY_CENSORED','PENDING_AT_CAPTURE_END',False)
        else:late=empty('NO_ENTRY',item['end_state'],True)
        rows.append(dict(event_id=eid,symbol=symbol,side=event['side'],birth_phase=event['phase'],
            original_stop=str(D(str(event['stop']))),original_target=str(D(str(event['target']))),
            confirmation=early,inner_reclaim=late))
    if len(rows)!=cohort['births']:raise ValueError('all_births_denominator')
    common=[r for r in rows if r['confirmation']['path'] is not None and r['inner_reclaim']['path'] is not None
            and r['confirmation']['known_policy_value'] and r['inner_reclaim']['known_policy_value']]
    pairs=[]
    for r in common:
        a=r['confirmation']['path'];b=r['inner_reclaim']['path']
        pairs.append(dict(event_id=r['event_id'],symbol=r['symbol'],side=r['side'],
            confirmation_state=a['state'],inner_state=b['state'],
            confirmation_minus_inner_stress_fraction=str(D(a['stress_net_fraction'])-D(b['stress_net_fraction']))))
    groups=[]
    for side in ('ALL','long','short'):
        chosen=[r for r in rows if side=='ALL' or r['side']==side]
        for arm in ('confirmation','inner_reclaim'):groups.append(dict(side=side,arm=arm,**summary(chosen,arm)))
    return dict(rows=rows,groups=groups,common_known_pairs=pairs,common_known_pairs_future_conditional=True,
        all_births_retained=True,fixed_absolute_stop_target=True,early_selection_uses_only_birth=True,
        reference_price_not_fill=True,stress_fraction='.001',horizon_ms=86400000,
        economic_validation=False,untouched_holdout=False,portfolio_simulated=False,runtime_authority='NONE',
        financial_writes=0,exchange_requests=0)


def main():
    p=argparse.ArgumentParser()
    for k in ('archive','cohort','wait','contract','output'):p.add_argument('--'+k,type=Path,required=True)
    args=p.parse_args();loaded={};hashes={}
    for key,pin in (('archive',ARCHIVE_SHA),('cohort',COHORT_SHA),('wait',WAIT_SHA)):
        raw=getattr(args,key).read_bytes();hashes[key]=hashlib.sha256(raw).hexdigest()
        if len(raw)>96*1024**2 or hashes[key]!=pin:raise ValueError('source_pin')
        loaded[key]=json.loads(raw)
    if loaded['cohort']['births']!=199 or len(loaded['wait']['rows'])!=22:raise ValueError('frozen_scope')
    result=analyze(loaded['cohort'],loaded['archive'],loaded['wait']);result.update(input_hashes=hashes,
        contract_sha256=hashlib.sha256(args.contract.read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2,allow_nan=False)
    print(json.dumps(dict(groups=result['groups'],common_known_pairs=len(result['common_known_pairs']))))


if __name__=='__main__':main()

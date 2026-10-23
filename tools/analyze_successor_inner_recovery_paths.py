"""Unchanged own-geometry first-touch price facts; not fills or qualified edge."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_inner_recovery_cohort import ARCHIVE_SHA
from research_lab.cpc_successor_v1.setup_lifecycle_v3 import Bar,FIVE

COHORT_SHA='c0c572a90410060a71b50f3ab3a9c4394d92658d81d8a1c56e294a783ef03de1'
DAY=86400000


def follow(side,reference,stop,target,trigger_close,observed_at,forward):
    if side not in ('long','short') or type(observed_at) is not int or not trigger_close<observed_at<trigger_close+FIVE:
        raise ValueError('entry_clock_or_side')
    entry,stop,target=(D(str(v)) for v in (reference,stop,target));sign=D(1 if side=='long' else -1)
    risk=sign*(entry-stop);reward=sign*(target-entry)
    if not all(v.is_finite() and v>0 for v in (entry,stop,target)) or min(risk,reward)<=0:raise ValueError('geometry')
    base=dict(reference=str(entry),stop=str(stop),target=str(target),risk_fraction=str(risk/entry),
        target_fraction=str(reward/entry),gross_target_r=str(reward/risk),state='RIGHT_CENSORED',
        exit=None,exit_close_time=None,known_price_payoff=False,gross_r=None,gross_fraction=None,
        stress_net_fraction=None,stress_net_r=None,observed_post_bars=0)
    previous=trigger_close
    for raw in forward:
        b=Bar.parse(raw)
        if b.close_time>trigger_close+DAY:break
        if b.close_time-previous!=FIVE:return dict(base,state='UNKNOWN_FORWARD_GAP')
        previous=b.close_time;base['observed_post_bars']+=1
        op,hi,lo,close=(D(str(raw[k])) for k in ('open','high','low','close'))
        sl=lo<=stop if side=='long' else hi>=stop;tp=hi>=target if side=='long' else lo<=target
        if sl or tp:
            if b.close_time-FIVE+1<observed_at:
                return dict(base,state='PRE_VISIBLE_TOUCH_UNKNOWN_CLOCK',exit_close_time=b.close_time)
            if sl and tp:return dict(base,state='SAME_BAR_BOTH_UNKNOWN',exit_close_time=b.close_time)
            if sign*(op-stop)<=0 or sign*(op-target)>=0:
                return dict(base,state='OPEN_GAP_TOUCH_NOT_FILL',exit_close_time=b.close_time)
            price=stop if sl else target;state='STOP_FIRST' if sl else 'TARGET_FIRST'
        elif b.close_time==trigger_close+DAY:
            price=close;state='HORIZON_PRICE_MARK_NOT_FILL'
        else:continue
        fraction=sign*(price/entry-1);net=fraction-D('.001')
        return dict(base,state=state,known_price_payoff=True,exit=str(price),exit_close_time=b.close_time,
            gross_r=str(sign*(price-entry)/risk),gross_fraction=str(fraction),stress_net_fraction=str(net),
            stress_net_r=str(net/(risk/entry)))
    return base


def summarize(rows):
    known=[r['path'] for r in rows if r['path']['known_price_payoff']]
    def avg(field):return str(sum((D(r[field]) for r in known),D(0))/len(known)) if known else None
    return dict(n=len(rows),known_price_payoffs=len(known),unknown_price_payoffs=len(rows)-len(known),
        states=dict(Counter(r['path']['state'] for r in rows)),mean_gross_r=avg('gross_r'),
        mean_gross_fraction=avg('gross_fraction'),mean_stress_net_r=avg('stress_net_r'),
        mean_stress_net_fraction=avg('stress_net_fraction'),
        hypothetical_positive_net=sum(D(r['stress_net_fraction'])>0 for r in known),
        conditional_known_only_not_complete_expectancy=True)


def analyze(cohort,archive):
    selected=[r for r in cohort['events'] if r['end_state']=='FIRST_INNER_RECLAIM_OBSERVED_NOT_ENTRY_AUTHORITY']
    if cohort['births']!=199 or len(selected)!=22:raise ValueError('all_triggers_scope')
    records={r['event']['event_id']:r for r in cohort['records'] if r['kind']=='EVENT_PHASE'
             and r['event']['phase']=='FIRST_INNER_RECLAIM_OBSERVED_NOT_ENTRY_AUTHORITY'}
    output=[]
    for item in selected:
        event=item['latest'];clock=event['trigger_at'];rows=archive['histories'][event['symbol']]
        indices=[i for i,r in enumerate(rows) if r['close_time']==clock]
        if len(indices)!=1:raise ValueError('original_trigger_receipt')
        i=indices[0];record=records[event['event_id']];asof=record['observed_at']
        if rows[i]['received_at_ms']!=asof or D(str(rows[i]['close']))!=D(str(event['last_bar']['close'])):
            raise ValueError('trigger_identity')
        path=follow(event['side'],rows[i]['close'],event['stop'],event['target'],clock,asof,rows[i+1:])
        output.append(dict(event_id=event['event_id'],symbol=event['symbol'],side=event['side'],
            trigger_close=clock,original_knowledge_cutoff=asof,path=path))
    return dict(rows=output,groups=[dict(side=side,**summarize([r for r in output if side=='ALL' or r['side']==side]))
        for side in ('ALL','long','short')],all199_births_retained_in_parent=True,
        stress_cost_fraction='.001',horizon_ms=DAY,economic_validation=False,untouched_holdout=False,
        authenticated_execution_quote=False,actual_fill_validation=False,portfolio_simulated=False,
        runtime_authority='NONE',financial_writes=0,exchange_requests=0)


def main():
    p=argparse.ArgumentParser()
    for key in ('cohort','archive','contract','output'):p.add_argument('--'+key,type=Path,required=True)
    args=p.parse_args();loaded={};hashes={}
    for key,pin in (('archive',ARCHIVE_SHA),('cohort',COHORT_SHA)):
        raw=getattr(args,key).read_bytes();hashes[key]=hashlib.sha256(raw).hexdigest()
        if len(raw)>96*1024**2 or hashes[key]!=pin:raise ValueError('source_pin')
        loaded[key]=json.loads(raw)
    result=analyze(loaded['cohort'],loaded['archive']);result.update(input_hashes=hashes,
        contract_sha256=hashlib.sha256(args.contract.read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2,allow_nan=False)
    print(json.dumps(result['groups']))


if __name__=='__main__':main()

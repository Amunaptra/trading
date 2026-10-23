"""Exact current-minus-prior cash/protection attribution; no market requests."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_current_loss_delta import analyze,NATIVE
from tools.successor_entry_cash_identity import verify
from research_lab.cpc_successor_v1.signal_plan_v2 import validate_signal_plan,digest


def ms(value):return int(datetime.fromisoformat(value).timestamp()*1000)


def inspect(row,owner):
    p=owner['intent']['successor_signal_plan']
    errors=validate_signal_plan(p)
    if errors:raise ValueError(errors[0])
    if (p['candidate_id'],p['plan_hash'],p['symbol'],p['side'])!=(row['successor_candidate_id'],row['plan_hash'],row['symbol'],row['side']):
        raise ValueError('source_identity')
    binding=owner['binding']
    if binding['binding_hash']!=digest({k:v for k,v in binding.items() if k!='binding_hash'}) or binding['signal_plan_hash']!=p['plan_hash']:
        raise ValueError('binding_identity')
    qty,entry=D(str(row['qty'])),D(str(row['entry_price']))
    entry_proof=verify(row,owner['entry_order'])
    sign=D(1 if row['side']=='long' else -1)
    exit_side='SELL' if sign>0 else 'BUY'
    bound_stop=D(owner['original_stop_price']);target=D(binding['protection_spec']['target_price'])
    if bound_stop!=D(binding['protection_spec']['stop_price']):raise ValueError('original_stop_binding')
    risk=sign*(entry-bound_stop)*qty
    if risk<=0:raise ValueError('filled_stop_geometry')
    history=owner['protection_history'];protections={}
    for item in history:
        key=item['clientAlgoId']
        if key in protections and protections[key]!=item:raise ValueError('protection_history_conflict')
        protections[key]=item
    suffix=row['plan_hash'][:12]
    original_sl=[item for key,item in protections.items() if key==f"v4stop_{row['symbol']}_{suffix}" and item['orderType']=='STOP_MARKET']
    original_tp=[item for key,item in protections.items() if key==f"v4tp1_{row['symbol']}_{suffix}" and item['orderType']=='TAKE_PROFIT_MARKET']
    if len(original_sl)!=1 or len(original_tp)!=1:raise ValueError('original_verified_bracket_missing_or_ambiguous')
    actual_target=D(original_tp[0]['triggerPrice'])
    actual_stop=D(original_sl[0]['triggerPrice'])
    actual_trigger_risk=sign*(entry-actual_stop)*qty
    if actual_trigger_risk<=0 or sign*(actual_target-entry)<=0:
        raise ValueError('original_stop_or_target_geometry:'+row['symbol']+':'+row['successor_candidate_id']+
            ':'+str(bound_stop)+':'+original_sl[0]['triggerPrice']+':'+str(entry)+':'+str(actual_target))
    for protection in (original_sl[0],original_tp[0]):
        if (protection['symbol']!=row['symbol'] or protection['side']!=exit_side or protection['reduceOnly'] is not True
            or D(protection['quantity'])!=qty or protection['createTime']>ms(row['closed_at'])):
            raise ValueError('original_protection_identity_quantity_clock')
    exits=owner['exit_orders']
    if len({o['orderId'] for o in exits})!=len(exits) or not exits:raise ValueError('exit_order_identity')
    exited=D(0);quote=D(0);children=[]
    for order in exits:
        if order['symbol']!=row['symbol'] or order['status']!='FILLED' or order['reduceOnly'] is not True or order['side']!=exit_side:
            raise ValueError('exit_fill_identity')
        protection=protections.get(order['clientOrderId'])
        if protection is None:raise ValueError('unmatched_protection_child')
        if protection['createTime']>order['time']:raise ValueError('protective_order_after_exit')
        exited+=D(order['executedQty']);quote+=D(order['cumQuote'])
        children.append(dict(order_id=order['orderId'],client_id=order['clientOrderId'],
            protective_type=protection['orderType'],trigger_price=protection['triggerPrice'],
            actual_average=order['avgPrice'],quantity=order['executedQty'],quote=order['cumQuote'],
            working_type=protection['workingType'],create_time=protection['createTime'],fill_time=order['time'],
            actual_trigger_time_verified=False))
    progress=owner['exit_progress']
    if exited!=qty or progress['flat'] is not True or progress['closure_ready'] is not True or D(progress['remaining_quantity'])!=0:
        raise ValueError('full_exit_quantity_or_flatness')
    gross,fees,net=map(lambda k:D(str(row[k])),('realized_pnl_usdt','commission_usdt','net_pnl_usdt'))
    if gross-fees!=net:raise ValueError('canonical_net_identity')
    exact_order_cash_gross=sign*(quote-D(owner['entry_order']['cumQuote']))
    funding=row.get('funding_reconciliation',{})
    funding_cash=None
    if funding.get('status')=='RECONCILED_AS_OF':
        funding_cash=D(funding['funding_cash_flow_usdt'])
        if net+funding_cash!=D(funding['net_including_funding_asof_usdt']):raise ValueError('funding_net_identity')
    nominal_stop=-actual_trigger_risk
    extra_stop_loss=nominal_stop-gross if row['outcome']=='stop' else None
    if row['outcome']=='stop' and any(c['client_id']!=original_sl[0]['clientAlgoId'] for c in children):
        raise ValueError('stop_label_not_original_stop_child')
    signal_entry=D(p['entry_reference'])
    return dict(candidate=row['successor_candidate_id'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
        opened_at=row['opened_at'],closed_at=row['closed_at'],source_close=p['close_time'],source_evidence_id=p['source_evidence_id'],
        gross=str(gross),commission=str(fees),net=str(net),initial_risk=str(risk),net_r=str(net/risk),
        funding_asof_cash=str(funding_cash) if funding_cash is not None else None,
        funding_final_settlement=funding.get('final_settlement'),
        net_with_funding_asof=str(net+funding_cash) if funding_cash is not None else None,
        order_cash_gross=str(exact_order_cash_gross),canonical_minus_order_cash_gross=str(gross-exact_order_cash_gross),
        canonical_order_cash_exact=gross==exact_order_cash_gross,
        signal_entry=str(signal_entry),filled_entry=str(entry),bound_stop=str(bound_stop),bound_target=str(target),
        original_exchange_stop=str(actual_stop),exchange_trigger_risk=str(actual_trigger_risk),
        rounding_risk_reduction_usdt=str(risk-actual_trigger_risk),
        original_exchange_target=str(actual_target),exchange_target_minus_bound_target=str(actual_target-target),
        adverse_entry_displacement_usdt=str(sign*(entry-signal_entry)*qty),
        nominal_stop_gross=str(nominal_stop) if row['outcome']=='stop' else None,
        extra_stop_gross_loss_vs_trigger=str(extra_stop_loss) if extra_stop_loss is not None else None,
        stop_net_identity_verified=(net==nominal_stop-extra_stop_loss-fees) if row['outcome']=='stop' else None,
        close_delay_from_source_ms=ms(row['opened_at'])-p['close_time'],
        initial_bracket_recorded_and_child_matched=True,protective_children=children,entry_cash_identity=entry_proof,
        exact_demo_mark_trigger_path_verified=False,software_trigger_latency_inferred=False)


def compare(current,prior,baseline):
    current_review=analyze(current,baseline);prior_review=analyze(prior,baseline)
    old={r['successor_candidate_id']:r for r in prior['new_rows']}
    now={r['successor_candidate_id']:r for r in current['new_rows']}
    if not set(old)<=set(now):raise ValueError('prior_member_missing')
    for cid,row in old.items():
        for key in ('symbol','side','plan_hash','qty','entry_price','last_price','realized_pnl_usdt','commission_usdt','net_pnl_usdt','opened_at','closed_at','outcome'):
            if row[key]!=now[cid][key]:raise ValueError('prior_cash_changed:'+key)
    rows=[inspect(now[cid],current['new_owners'][cid]) for cid in sorted(set(now)-set(old))]
    groups=defaultdict(list)
    for row in rows:
        for key in ('ALL',row['side'],row['side']+':'+row['outcome']):groups[key].append(row)
    statistics={}
    for key,members in sorted(groups.items()):
        stops=[r for r in members if r['outcome']=='stop']
        statistics[key]=dict(count=len(members),outcomes=dict(Counter(r['outcome'] for r in members)),
            gross=str(sum((D(r['gross']) for r in members),D(0))),
            commission=str(sum((D(r['commission']) for r in members),D(0))),net=str(sum((D(r['net']) for r in members),D(0))),
            funding_known_count=sum(r['funding_asof_cash'] is not None for r in members),
            funding_asof_cash=str(sum((D(r['funding_asof_cash']) for r in members if r['funding_asof_cash'] is not None),D(0))),
            original_stop_risk=str(sum((D(r['initial_risk']) for r in stops),D(0))),
            exchange_trigger_stop_risk=str(sum((D(r['exchange_trigger_risk']) for r in stops),D(0))),
            stop_gross=str(sum((D(r['gross']) for r in stops),D(0))),
            stop_commission=str(sum((D(r['commission']) for r in stops),D(0))),
            stop_extra_gross_loss_vs_trigger=str(sum((D(r['extra_stop_gross_loss_vs_trigger']) for r in stops),D(0))),
            exact_order_cash_gross_matches=sum(r['canonical_order_cash_exact'] for r in members))
    net=sum((D(r['net']) for r in rows),D(0))
    if net!=D(current_review['new_net'])-D(prior_review['new_net']):raise ValueError('delta_net_reconciliation')
    if len(rows)!=current_review['total_count']-prior_review['total_count']:raise ValueError('delta_count')
    return dict(captured_at=current['captured_at'],previous_capture=prior['captured_at'],previous_clean_count=prior_review['total_count'],
        current_clean_count=current_review['total_count'],actual_new_count=len(rows),rows=rows,statistics=statistics,
        all_prior_cash_unchanged=True,delta_net=str(net),baseline_net=current_review['baseline_net'],
        current_clean_net=current_review['total_net'],post_baseline_count=current_review['new_count'],
        post_baseline_net=current_review['new_net'],native_sha256=NATIVE,
        root_cause_of_original_source_stops_complete=False,exchange_requests=0,financial_writes=0,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    for name in ('current','prior','baseline','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    raw={k:getattr(a,k).read_bytes() for k in ('current','prior','baseline')}
    result=compare(*(json.loads(raw[k]) for k in ('current','prior','baseline')))
    result['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()

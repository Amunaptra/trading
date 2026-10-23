"""Outcome-complete post-repair owned cash; never reclassify incidents as clean."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.successor_entry_cash_identity import verify as verify_entry_cash

PIN='0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3'


def summarize(rows):
    return dict(count=len(rows),outcomes=dict(Counter(r['outcome'] for r in rows)),
        gross=str(sum((D(r['gross']) for r in rows),D(0))),
        fees=str(sum((D(r['fees']) for r in rows),D(0))),
        net_excluding_funding=str(sum((D(r['net']) for r in rows),D(0))))


def analyze(capture,*,expected_count=8):
    if type(expected_count)is not int or expected_count<=0 or capture['canonical_parity']['ok'] is not True or len(capture['owners'])!=expected_count:
        raise ValueError('explicit_complete_closed_population_required')
    ids=[r['candidate'] for r in capture['owners']]
    if len(set(ids))!=expected_count:raise ValueError('duplicate_owner')
    result=[]
    for item in capture['owners']:
        owner=item['owner'];row=item['canonical'];plan=owner['signal_plan'];binding=owner['binding']
        if item['state']!='CLOSED' or not row or row['status']!='closed':raise ValueError('all_closed_canonical_required')
        cid=item['candidate']
        for key,value in (('candidate_id',cid),('symbol',row['symbol']),('side',row['side']),('plan_hash',row['plan_hash'])):
            if plan[key]!=value or owner['intent']['source_plan'][key]!=value:raise ValueError('source_owner_identity')
        if not capture['epoch_started_at_ms']<=binding['prepared_at_ms']<=capture['observed_at_ms']:
            raise ValueError('owner_outside_epoch')
        proof=verify_entry_cash(row,owner['entry_order']);qty=D(proof['quantity'])
        sign=D(1 if row['side']=='long' else -1) if row['side'] in ('long','short') else None
        if sign is None:raise ValueError('invalid_side')
        exits=owner.get('exit_orders') or [owner['exit_order']]
        if len({r['orderId'] for r in exits})!=len(exits):raise ValueError('duplicate_exit')
        if sum((D(r['executedQty']) for r in exits),D(0))!=qty:raise ValueError('exit_quantity_conservation')
        history=owner.get('protection_history',[])+owner.get('verified_protection',[])
        triggers={}
        for leg in history:
            client=leg['clientAlgoId'];price=D(leg['triggerPrice'])
            if client in triggers and triggers[client]!=price:raise ValueError('child_trigger_conflict')
            triggers[client]=price
        closing_trigger_cash=D(0)
        for order in exits:
            if (order['symbol']!=row['symbol'] or order['reduceOnly'] not in (True,'true')
                or order['side']!=('SELL' if sign>0 else 'BUY') or order['clientOrderId'] not in triggers
                or int(order['updateTime'])<owner['submitted_at_ms']):raise ValueError('owned_exit_required')
            closing_trigger_cash+=sign*(triggers[order['clientOrderId']]-D(row['entry_price']))*D(order['executedQty'])
        gross,fees,net=(D(str(row[k])) for k in ('realized_pnl_usdt','commission_usdt','net_pnl_usdt'))
        cash=sign*(sum((D(o['cumQuote']) for o in exits),D(0))-D(owner['entry_order']['cumQuote']))
        if gross-fees!=net or cash!=gross:raise ValueError('actual_cash_identity')
        q=binding['quote_clock'];claim=owner['submitted_at_ms'];entry_ms=owner['entry_order']['time']
        if (q['observed_at_ms']+q['max_age_ms']!=q['valid_until_ms'] or q['validated_at_ms']!=binding['prepared_at_ms']
            or not q['observed_at_ms']<=claim<=q['valid_until_ms']):raise ValueError('original_quote_claim_clock')
        stop_legs=[leg for leg in history if leg['clientAlgoId'].startswith('v4stop_')]
        target_legs=[leg for leg in history if leg['clientAlgoId'].startswith('v4tp1_')]
        if not stop_legs or not target_legs:raise ValueError('recorded_initial_bracket_required')
        if any(leg['reduceOnly'] not in (True,'true') for leg in stop_legs+target_legs):raise ValueError('reduce_only_protection_required')
        peak=item['recorded_mark_excursion']
        result.append(dict(candidate=cid,symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
            gross=str(gross),fees=str(fees),net=str(net),evaluation_eligible=row['evaluation_eligible'],
            evaluation_reason=row['evaluation_reason'],execution_incident=owner.get('execution_incident'),
            entry=str(row['entry_price']),original_stop=owner['original_stop_price'],
            initial_risk_cash=str(sign*(D(row['entry_price'])-D(owner['original_stop_price']))*qty),
            cash_and_owned_exit_verified=True,recorded_initial_bracket_verified=True,
            quote_age_at_claim_ms=claim-q['observed_at_ms'],
            quote_age_at_exchange_entry_ms=entry_ms-q['observed_at_ms'],
            close_to_exchange_fill_ms=entry_ms-plan['close_time'],
            exit_fill_minus_owned_trigger_cash=str(gross-closing_trigger_cash),
            sampled_peak_r=peak.get('peak_r') if peak else None,
            sampled_peak_not_complete_tick_mfe=True))
    return dict(rows=result,all_post_repair_account_cash=summarize(result),
        clean_diagnostic=summarize([r for r in result if r['evaluation_eligible'] is True]),
        excluded_diagnostic=summarize([r for r in result if r['evaluation_eligible'] is not True]),
        incident_flags_preserved=True,after_repair_is_not_causal_effect=True,
        economic_cure_established=False,local_post_clock_not_archived=True,
        exchange_entry_clock_is_not_local_post_clock=True,exchange_requests=0,runtime_changes=0,financial_writes=0)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--capture',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    raw=args.capture.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PIN:raise ValueError('frozen_epoch_capture_required')
    result=analyze(json.loads(raw));result['input_sha256']=PIN
    with args.output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},sort_keys=True))


if __name__=='__main__':main()

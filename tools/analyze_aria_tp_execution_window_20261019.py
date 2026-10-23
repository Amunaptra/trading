"""Frozen owned TP plus raw quote witness; no replay or policy optimization."""
import hashlib
import json
from decimal import Decimal as D
from pathlib import Path

PACK=Path('data_lake/research/successor_aria_tp_20261019T0923_v1')

def analyze(packet):
    row=packet['owner_record'];owner=row['owner'];canonical=row['canonical']
    cid=packet['candidate'];entry=owner['entry_order'];exit=owner['exit_order']
    qty=D(entry['executedQty'])
    assert owner['side']=='short' and D(exit['executedQty'])==qty and exit['side']=='BUY'
    terminal=next(o['response'] for o in owner['exit_algo_observations']['observations']
                  if str(o['response'].get('actualOrderId'))==str(exit['orderId']))
    assert terminal['algoId']==1000000246565799 and terminal['orderType']=='TAKE_PROFIT_MARKET'
    assert terminal['workingType']=='MARK_PRICE' and terminal['algoStatus']=='FINISHED'
    assert terminal['triggerTime']==packet['trigger_ms']
    books=[r['record'] for r in packet['observations'] if r['record']['kind']=='received_demo_book'
           and cid in r['record']['owner_candidates']]
    at_child=[r for r in books if r['event']['E']==exit['time']]
    assert len(at_child)==1
    book=at_child[0]
    before=max((r for r in books if r['received_at_ms']<=terminal['triggerTime']
                and r['event']['E']<=terminal['triggerTime']),key=lambda r:r['received_at_ms'])
    bid=D(book['event']['b']);ask=D(book['event']['a']);trigger=D(terminal['triggerPrice'])
    assert D(exit['avgPrice'])==ask and D(before['event']['a'])==ask
    raw_reference=qty*(D(entry['avgPrice'])-trigger)
    actual_gross=D(entry['cumQuote'])-D(exit['cumQuote'])
    fill_difference=qty*(trigger-D(exit['avgPrice']))
    fee=D(canonical['commission_usdt'])
    assert actual_gross==D(canonical['realized_pnl_usdt'])
    assert raw_reference+fill_difference==actual_gross
    assert actual_gross-fee==D(canonical['net_pnl_usdt'])
    return dict(candidate=cid,symbol='ARIAUSDT',side='short',quantity=str(qty),
        original_tp_algo_id=terminal['algoId'],owned_child_order_id=exit['orderId'],
        tp_created_at_ms=terminal['createTime'],trigger_at_ms=terminal['triggerTime'],
        exchange_child_at_ms=exit['time'],trigger_to_child_ms=exit['time']-terminal['triggerTime'],
        tp_preplaced_ms=terminal['triggerTime']-terminal['createTime'],trigger_price=str(trigger),
        actual_exit=str(D(exit['avgPrice'])),raw_trigger_reference_gross=str(raw_reference),
        fill_difference=str(fill_difference),actual_gross=str(actual_gross),fees=str(fee),
        actual_net_excluding_funding=str(actual_gross-fee),
        event_at_child_ms=book['event']['E'],received_at_ms=book['received_at_ms'],
        bid=str(bid),ask=str(ask),spread_mid_bps=str((ask-bid)/((ask+bid)/2)*10000),
        ask_minus_trigger_times_quantity=str((ask-trigger)*qty),
        preceding_ask_size=before['event']['A'],child_clock_ask_size=book['event']['A'],
        observed_ask_size_decrease=str(D(before['event']['A'])-D(book['event']['A'])),
        preceding_local_receipt_lead_ms=terminal['triggerTime']-before['received_at_ms'],
        raw_observations_not_attested_decision_quotes=True,
        ask_cash_consistency_not_individual_fill_or_depth_proof=True,
        exact_mark_trigger_tick_retained=False,late_tp_submit_not_supported=True,
        executable_counterfactual_not_established=True,source_alpha_failure_not_established=True,
        no_policy_change_qualified=True,exchange_requests=0,production_changes=0)

def main():
    raw=(PACK/'execution_window_v1.json').read_bytes()
    result=analyze(json.loads(raw));result['packet_sha256']=hashlib.sha256(raw).hexdigest()
    with (PACK/'analysis_v1.json').open('x') as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()

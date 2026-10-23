"""Pure evidence contract for external closure, never owned-exit attribution.

No IO or authority. A caller must obtain fresh authenticated Demo reads under
the existing writer lock and persist the incident/exclusion atomically with
closure. This module alone does not enable automatic recovery.
"""
from decimal import Decimal


def positive(value):
    result=Decimal(str(value))
    if not result.is_finite() or result<=0:raise ValueError('external_close_positive_quantity_required')
    return result


def validate_external_close(*,reservation,state,entry,exit_order,position,trades,
                            normal_orders,algo_orders,owned_exit_ids,
                            observed_at_ms,now_ms,window_start_ms,window_end_ms):
    candidate=reservation['candidate_id'];symbol=reservation['symbol']
    saved=reservation['entry_order'];intent=reservation['intent']
    if (state!='FILLED' or len(candidate)!=64
            or reservation.get('recovery_failure',{}).get('stage')!='VERIFY_CONSERVED_OWNED_EXITS'
            or reservation.get('recovery_failure',{}).get('reason')!='successor_exit_quantity_not_conserved'
            or intent.get('entry_order_id')!=saved['orderId']
            or intent.get('plan_hash')!=reservation.get('plan_hash')):
        raise ValueError('external_close_exact_incident_owner_required')
    if (type(observed_at_ms) is not int or type(now_ms) is not int
            or not 0<=now_ms-observed_at_ms<=10000
            or window_start_ms!=int(entry['time']) or window_end_ms!=observed_at_ms):
        raise ValueError('external_close_fresh_complete_window_required')
    qty=positive(entry['executedQty'])
    side='BUY' if intent['side']=='long' else 'SELL' if intent['side']=='short' else None
    if (entry.get('orderId')!=saved['orderId'] or entry.get('symbol')!=symbol
            or entry.get('clientOrderId')!='csv2_'+candidate[:30]
            or entry.get('clientOrderId')!=saved.get('clientOrderId')
            or entry.get('side')!=side or entry.get('positionSide')!='BOTH'
            or entry.get('status')!='FILLED' or qty!=positive(saved['executedQty'])
            or qty!=positive(intent['quantity'])
            or positive(entry['avgPrice'])!=positive(saved['avgPrice'])):
        raise ValueError('external_close_exact_entry_required')
    client=exit_order.get('clientOrderId')
    if (type(exit_order.get('orderId')) is not int or exit_order['orderId']<=0
            or exit_order['orderId']==entry['orderId'] or exit_order['orderId'] in owned_exit_ids
            or not isinstance(client,str) or not client or client.startswith(('v4','sv2exit_','csv2_','cpc'))
            or exit_order.get('symbol')!=symbol or exit_order.get('positionSide')!='BOTH'
            or exit_order.get('side')!=('SELL' if side=='BUY' else 'BUY')
            or exit_order.get('status')!='FILLED' or exit_order.get('reduceOnly') not in (True,'true')
            or positive(exit_order['executedQty'])!=qty
            or int(exit_order['updateTime'])<=int(entry['updateTime'])
            or int(exit_order['updateTime'])>window_end_ms):
        raise ValueError('external_close_exact_external_exit_required')
    amount=Decimal(str(position['positionAmt']))
    if (not amount.is_finite() or amount!=0 or position.get('symbol')!=symbol
            or position.get('positionSide')!='BOTH' or normal_orders or algo_orders):
        raise ValueError('external_close_flat_empty_symbol_required')
    if not isinstance(trades,list) or len(trades)>=1000:
        raise ValueError('external_close_bounded_complete_trades_required')
    relevant=[t for t in trades if int(t['time'])>=window_start_ms]
    if (any(int(t['time'])>window_end_ms for t in relevant)
            or {t['orderId'] for t in relevant}!={entry['orderId'],exit_order['orderId']}
            or len({t['id'] for t in relevant})!=len(relevant)):
        raise ValueError('external_close_exclusive_fill_sequence_required')
    for order in (entry,exit_order):
        fills=[t for t in relevant if t['orderId']==order['orderId']]
        if (sum((positive(t['qty']) for t in fills),Decimal(0))!=qty
                or any(t['symbol']!=symbol or t['positionSide']!='BOTH'
                       or t['side']!=order['side'] for t in fills)):
            raise ValueError('external_close_exact_full_fills_required')
    return dict(schema_version='SuccessorExternalClosureEvidenceV2',candidate_id=candidate,
        plan_hash=intent['plan_hash'],entry_order_id=entry['orderId'],exit_order_id=exit_order['orderId'],
        exit_client_id=client,quantity=str(qty),classification='EXTERNAL_INTERVENTION',
        operator_manual_action_confirmed=False,owned_exit=False,strategy_evaluation_eligible=False,
        observed_at_ms=observed_at_ms,exchange_writes=0)

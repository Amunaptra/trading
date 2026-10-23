"""Exact rejected-close recovery contract; never retries a closing POST.

A rejected request is not a pending exchange order. A restored live bracket may
resume management without erasing the consumed claim or incident. Unknown ACKs
remain unsafe. Old nonterminal parents stay in ownership history for cleanup;
the symbol remains reserved and cannot be recycled until cleanup succeeds.
"""
from decimal import Decimal


def transport_receipt(entry, result):
    request = result.get('request')
    if not result.get('attempted') or not isinstance(request, dict):
        return None
    expected_side = 'SELL' if entry['side'] == 'BUY' else 'BUY'
    qty = Decimal(str(request['quantity']))
    if (request.get('symbol') != entry['symbol'] or request.get('side') != expected_side
            or request.get('type') != 'MARKET' or request.get('positionSide') != 'BOTH'
            or request.get('reduceOnly') not in (True, 'true')
            or request.get('newClientOrderId') != 'sv2exit_'+str(entry['orderId'])
            or type(result.get('attempted_at_ms')) is not int
            or result['attempted_at_ms'] < int(entry.get('time', 1))
            or not qty.is_finite() or not 0 < qty <= Decimal(entry['executedQty'])):
        raise ValueError('emergency_receipt_identity_invalid')
    reply = result.get('submit_response')
    if not isinstance(reply, dict): reply = {}
    error = reply.get('error') if isinstance(reply.get('error'), dict) else {}
    # Only this observed definitive venue rejection can be resolved. HTTP5xx,
    # transport timeouts, absent replies and accepted writes NEVER qualify.
    definitive = (reply.get('ok') is False and reply.get('http_status') == 400
                  and type(error.get('code')) is int and error['code'] == -2022)
    return dict(schema_version='SuccessorEmergencyTransportReceiptV1',
                entry_order_id=entry['orderId'], request=dict(request),
                response_ok=reply.get('ok'), http_status=reply.get('http_status'),
                error_code=error.get('code'), definitive_rejection=definitive,
                attempted_at_ms=result.get('attempted_at_ms'))


def rejection_recovery_proof(*, owner, position, lookup, protection, observed_at_ms, now_ms):
    receipt = owner.get('emergency_exit_transport') or {}
    entry = owner['entry_order']; intent = owner['intent']
    side = 'SELL' if entry['side'] == 'BUY' else 'BUY'
    qty = Decimal(entry['executedQty'])
    mark = Decimal(str(position.get('markPrice', 'NaN')))
    if (not owner.get('emergency_exit_attempted')
            or receipt.get('schema_version') != 'SuccessorEmergencyTransportReceiptV1'
            or receipt.get('entry_order_id') != entry['orderId']
            or receipt.get('definitive_rejection') is not True
            or receipt.get('response_ok') is not False or receipt.get('http_status') != 400
            or receipt.get('error_code') != -2022
            or receipt.get('request', {}).get('newClientOrderId') != 'sv2exit_'+str(entry['orderId'])
            or lookup.get('status') != 'NOT_FOUND'
            or type(observed_at_ms) is not int or type(now_ms) is not int
            or not 0 <= now_ms-observed_at_ms <= 10000
            or position.get('symbol') != entry['symbol'] or position.get('positionSide') != 'BOTH'
            or Decimal(position['positionAmt']) != qty*(1 if entry['side'] == 'BUY' else -1)
            or Decimal(position['entryPrice']) != Decimal(entry['avgPrice'])
            or not mark.is_finite() or mark <= 0
            or protection.get('verified') is not True):
        raise ValueError('definitive_rejection_and_fresh_bracket_required')
    orders = protection.get('orders')
    if not isinstance(orders, list) or len(orders) != 2:
        raise ValueError('exact_live_stop_and_target_required')
    types = {o.get('orderType', o.get('type')) for o in orders}
    if 'STOP_MARKET' not in types or not types.intersection({'TAKE_PROFIT_MARKET','TAKE_PROFIT'}):
        raise ValueError('exact_live_stop_and_target_required')
    for order in orders:
        if (type(order.get('algoId')) is not int or order['algoId'] <= 0
                or order.get('symbol') != entry['symbol'] or order.get('side') != side
                or order.get('positionSide', 'BOTH') != 'BOTH'
                or order.get('algoStatus') != 'NEW' or order.get('reduceOnly') not in (True, 'true')
                or order.get('workingType') != 'MARK_PRICE' or Decimal(order['quantity']) != qty):
            raise ValueError('live_bracket_identity_invalid')
        trigger = Decimal(order['triggerPrice'])
        if not trigger.is_finite() or trigger <= 0: raise ValueError('live_bracket_trigger_invalid')
        if order.get('orderType', order.get('type')) == 'STOP_MARKET':
            original = Decimal(owner['original_stop_price'])
            if (trigger-original)*(1 if entry['side'] == 'BUY' else -1) < 0:
                raise ValueError('recovery_stop_cannot_weaken')
            if not (mark > trigger if entry['side'] == 'BUY' else mark < trigger):
                raise ValueError('recovery_stop_already_breached')
        else:
            original = Decimal(intent['source_plan']['tp1'])
            if abs(trigger-original) > abs(original)*Decimal('1e-12'):
                raise ValueError('recovery_target_changed')
    current_ids={o['algoId'] for o in orders}
    prior={int(o['algoId']):o for o in owner.get('protection_history',[])+owner.get('verified_protection',[])}
    observations=protection.get('historical_parent_observations',[])
    observed={o['algoId']:o for o in observations}
    if len(observed)!=len(observations):raise ValueError('duplicate_historical_parent_observation')
    for identity,expected in prior.items():
        if identity in current_ids:continue
        old=observed.get(identity,{})
        if (old.get('symbol')!=entry['symbol'] or old.get('clientAlgoId')!=expected.get('clientAlgoId')
                or old.get('algoStatus') not in ('CANCELED','EXPIRED','REJECTED')
                or old.get('actualOrderId') not in (None,'',0,'0')):
            raise ValueError('historical_protection_outcome_unresolved')
    return dict(schema_version='SuccessorRejectedEmergencyRecoveryV1',
                entry_order_id=entry['orderId'], observed_at_ms=observed_at_ms,
                definitive_rejection_and_protection_verified=True,
                original_emergency_claim_retained=True, new_exchange_writes=0,
                symbol_remains_reserved_until_exact_cleanup=True)


def rejection_resolved(owner):
    proof = owner.get('emergency_exit_resolution') or {}
    receipt = owner.get('emergency_exit_transport') or {}
    return (proof.get('schema_version') == 'SuccessorRejectedEmergencyRecoveryV1'
            and proof.get('definitive_rejection_and_protection_verified') is True
            and proof.get('entry_order_id') == owner.get('entry_order', {}).get('orderId')
            and receipt.get('definitive_rejection') is True and receipt.get('error_code') == -2022)

"""Pure verified-fill -> generic V4 ownership contract; no submit or file IO.

The authorized dispatcher must persist this row in V4 order_intents.jsonl
under the existing exchange write lock. Never register a draft/ACK as a fill.
"""
from datetime import datetime, timezone
from decimal import Decimal

from research_lab.cpc_successor_v1.signal_plan_v2 import ENGINE, clock, decimal, digest, validate_signal_plan
from .successor_demo_binding_v2 import ENVIRONMENT, SCHEMA


def same_exchange_entry_price(position_price, fill_price, *, entry_order=None):
    """Allow representation noise, never a tick-sized ownership discrepancy.

    Binance may expose 0.06972 as 0.06971999999999999 in positionRisk.
    For multi-price fills avgPrice is a rounded summary. Its authenticated
    cumQuote/executedQty is the precise weighted mean; do not widen a blanket
    price tolerance. Validate that mean rounds to the reported avgPrice first.
    Relative tolerance 1e-12 is far smaller than exchange price ticks. Exact
    symbol, side, quantity and entry client-ID remain independently required.
    Original order avgPrice remains the canonical fill, risk and geometry input.
    """
    actual = decimal(position_price, 'position_entry')
    expected = decimal(fill_price, 'actual_fill_price')
    if entry_order is not None and 'cumQuote' in entry_order:
        weighted = decimal(entry_order['cumQuote'], 'fill_quote')/decimal(entry_order['executedQty'], 'fill_qty')
        quantum = Decimal(1).scaleb(expected.as_tuple().exponent)
        if abs(weighted-expected) > quantum/2 + weighted*Decimal('1e-12'):
            return False
        expected = weighted
    return abs(actual-expected) <= expected*Decimal('1e-12')


def build_verified_fill_intent(*, signal_plan, binding, order, position, submitted_at_ms):
    try:
        errors = validate_signal_plan(signal_plan, now_ms=clock(submitted_at_ms))
        if errors:
            raise ValueError(errors[0])
        if (binding.get('schema_version') != SCHEMA or binding.get('engine') != ENGINE
                or binding.get('environment') != ENVIRONMENT
                or binding.get('signal_plan_hash') != signal_plan['plan_hash']
                or binding.get('candidate_id') != signal_plan['candidate_id']
                or binding.get('binding_hash') != digest({k:v for k,v in binding.items() if k != 'binding_hash'})
                or not clock(binding['prepared_at_ms']) <= submitted_at_ms < clock(binding['expires_at_ms'])
                or binding['expires_at_ms'] > signal_plan['expires_at_ms']):
            raise ValueError('successor_binding_identity_hash_or_deadline_invalid')
        spec = binding['protection_spec']
        if spec.get('tp_order_type','TAKE_PROFIT_MARKET') not in ('TAKE_PROFIT_MARKET','TAKE_PROFIT'):
            raise ValueError('successor_tp_order_type_invalid')
        if (spec['stop_price'] != signal_plan['stop_price']
                or spec['target_price'] != signal_plan['target_price']
                or spec['target_count'] != 1
                or spec['target_mode'] != 'FIXED_PRICE_NOT_RECOMPUTED_FROM_FILL'):
            raise ValueError('successor_original_geometry_changed')
        request = binding['entry_request']
        symbol, side = signal_plan['symbol'], signal_plan['side']
        client_id = 'csv2_'+signal_plan['candidate_id'][:30]
        if (request.get('newClientOrderId') != client_id or request.get('symbol') != symbol
                or request.get('side') != ('BUY' if side == 'long' else 'SELL')
                or request.get('type') != 'LIMIT' or request.get('timeInForce') != 'IOC'
                or request.get('positionSide', 'BOTH') != 'BOTH'
                or request.get('reduceOnly') not in (None, False, 'false')):
            raise ValueError('successor_entry_request_identity_invalid')
        if (order.get('symbol') != symbol or order.get('clientOrderId') != client_id
                or order.get('side') != request['side']
                or order.get('type') != 'LIMIT' or order.get('timeInForce') != 'IOC'
                or order.get('positionSide', 'BOTH') != 'BOTH'
                or order.get('status') not in ('FILLED', 'EXPIRED', 'CANCELED')
                or type(order.get('orderId')) is not int or order['orderId'] <= 0):
            raise ValueError('verified_terminal_ioc_order_required')
        quantity = decimal(order['executedQty'], 'executed_quantity')
        price = decimal(order['avgPrice'], 'actual_fill_price')
        requested = decimal(request['quantity'], 'requested_quantity')
        if quantity > requested or decimal(order['origQty'], 'order_quantity') != requested:
            raise ValueError('fill_quantity_exceeds_or_mismatches_request')
        if order['status'] == 'FILLED' and quantity != requested:
            raise ValueError('filled_status_quantity_mismatch')
        limit = decimal(request['price'], 'ioc_limit')
        if not (price <= limit if side == 'long' else price >= limit):
            raise ValueError('fill_outside_ioc_limit')
        sign = Decimal(1) if side == 'long' else Decimal(-1)
        amount = decimal(position['positionAmt'], 'position_amount', positive=False)
        if (position.get('symbol') != symbol or position.get('positionSide', 'BOTH') != 'BOTH'
                or amount != sign*quantity
                or not same_exchange_entry_price(position['entryPrice'], price, entry_order=order)):
            raise ValueError('fill_position_quantity_side_or_entry_not_reconciled')
        stop, target = (decimal(signal_plan[k], k) for k in ('stop_price','target_price'))
        if not (stop < price < target if side == 'long' else target < price < stop):
            raise ValueError('fill_outside_original_geometry')
        risk = binding['risk_evidence']
        if (quantity*abs(price-stop) > decimal(risk['max_loss_usdt'], 'reserved_risk')
                or quantity*price > decimal(risk['max_notional_usdt'], 'reserved_notional')):
            raise ValueError('actual_fill_exceeds_reserved_risk')
        source = dict(symbol=symbol, side=side, engine=ENGINE, timeframe='5m',
            reporting_cohort_id='successor_v2_demo_smoke' if signal_plan.get('synthetic_test') else 'cpc_successor_v1',
            source_layer='cpc_successor_entry_v2', source_plan_hash=signal_plan['plan_hash'],
            plan_hash=signal_plan['plan_hash'], candidate_id=signal_plan['candidate_id'],
            execution_identity='successor_v2:'+signal_plan['candidate_id'],
            entry=str(price), original_entry=signal_plan['entry_reference'],
            stop=signal_plan['stop_price'], initial_stop=signal_plan['stop_price'],
            tp1=signal_plan['target_price'], tp2=None, partial_tp1_pct=1, partial_tp2_pct=0,
            break_even_after_tp1=False, trailing_enabled=False,
            target_mode=spec['target_mode'], tradeable=False,
            entry_close_time=signal_plan['close_time'],
            entry_client_order_id=client_id, entry_order_id=order['orderId'],
            verified_fill_quantity=str(quantity))
        if 'tp_order_type' in spec:
            source['tp_order_type']=spec['tp_order_type']
        intent = dict(schema_version='execution_v4_successor_fill_intent_v2',
            reporting_cohort_id=source['reporting_cohort_id'],
            created_at=datetime.fromtimestamp(submitted_at_ms/1000, timezone.utc).isoformat(),
            symbol=symbol, side=side, engine=ENGINE, timeframe='5m',
            plan_hash=signal_plan['plan_hash'], source_plan=source,
            client_order_id=client_id, entry_order_id=order['orderId'],
            quantity=str(quantity), executed_quantity=str(quantity), entry_price=str(price),
            fill_verified=True, successor_signal_plan=signal_plan,
            successor_binding_hash=binding['binding_hash'],
            risk_reservation_reference=risk['reference'])
        return dict(status='VERIFIED_FILL_INTENT_READY', intent=intent)
    except (ValueError, TypeError, KeyError, ArithmeticError, AttributeError) as exc:
        return dict(status='REJECTED', reason=str(exc), intent=None)

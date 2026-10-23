"""Operator-approved ceilings and geometric loss estimate; no allocator or IO.

Approval of a range is not a liquidation model or a live reservation. The
dispatcher must later own both the durable slots and safe leverage selection.
"""
from decimal import Decimal

from research_lab.cpc_successor_v1.signal_plan_v2 import ENGINE, decimal


def validate_limits(limits):
    if (not isinstance(limits, dict) or limits.get('schema_version') != 'CPCSuccessorOperatorLimitsV2'
            or limits.get('engine') != ENGINE or limits.get('environment') != 'binance_futures_demo'
            or limits.get('runtime_authority') != 'NONE' or limits.get('execution_authority') != 'NONE'
            or limits.get('orders_enabled') is not False or limits.get('eligible_for_execution') is not False
            or type(limits.get('max_open_positions')) is not int or limits['max_open_positions'] != 10
            or type(limits.get('min_leverage')) is not int or limits['min_leverage'] != 5
            or type(limits.get('max_leverage')) is not int or limits['max_leverage'] != 20
            or decimal(limits.get('max_notional_usdt'), 'operator_notional') != 100
            or limits.get('position_limit_scope') != 'DEMO_ACCOUNT_OPEN_PLUS_PENDING_RESERVATIONS'
            or limits.get('size_unit') != 'TOTAL_POSITION_VALUE_NOT_MARGIN'
            or limits.get('margin_type') != 'ISOLATED'
            or limits.get('stop_price_owner') != 'STRATEGY_SIGNAL_PLAN'
            or limits.get('stop_risk_mode') != 'VARIABLE_FROM_SELECTED_SIZE_AND_ORIGINAL_STOP'
            or limits.get('fixed_target_risk_usdt') is not None
            or limits.get('notional_is_ceiling_not_required_allocation') is not True
            or limits.get('leverage_must_not_multiply_notional_ceiling') is not True):
        raise ValueError('successor_operator_limits_invalid')


def assess_selected_size(*, limits, side, entry, stop, notional_usdt, leverage,
                         open_and_reserved_positions):
    """Check proposed values, not reserve a slot or assert liquidation safety."""
    try:
        validate_limits(limits)
        price, stop_price = decimal(entry,'entry'), decimal(stop,'stop')
        notional = decimal(notional_usdt,'selected_notional')
        if side not in ('long','short') or not (stop_price < price if side=='long' else stop_price > price):
            raise ValueError('original_stop_geometry_invalid')
        if notional > decimal(limits['max_notional_usdt'],'notional_ceiling'):
            raise ValueError('selected_notional_above_operator_ceiling')
        if type(leverage) is not int or not limits['min_leverage'] <= leverage <= limits['max_leverage']:
            raise ValueError('leverage_outside_operator_range')
        # Occupancy includes orders already reserved but not yet reconciled.
        # The actual dispatcher must obtain this count transactionally.
        if type(open_and_reserved_positions) is not int or open_and_reserved_positions < 0:
            raise ValueError('account_occupancy_invalid')
        if open_and_reserved_positions >= limits['max_open_positions']:
            raise ValueError('operator_position_limit_reached')
        fraction = abs(price-stop_price)/price
        return dict(status='WITHIN_OPERATOR_LIMITS_NOT_RESERVED',
            notional_usdt=str(notional), quantity_before_exchange_rounding=str(notional/price),
            stop_distance_fraction=str(fraction), geometric_stop_loss_usdt=str(notional*fraction),
            initial_margin_estimate_usdt=str(notional/Decimal(leverage)),
            leverage=leverage, cost_included=False, liquidation_safety_verified=False,
            risk_reservation_created=False, executable=False)
    except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
        return dict(status='REJECTED', reason=str(exc), executable=False)

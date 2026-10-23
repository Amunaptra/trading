"""Demo-only allocation preparation. No exchange writes or execution authority.

Caller selects a notional <= operator ceiling and supplies current Demo facts
and explicit liquidation/cost allowances. These are not strategy thresholds.
The original signal geometry is never moved to fit available collateral.
"""
from decimal import Decimal

from research_lab.cpc_successor_v1.signal_plan_v2 import clock, decimal, digest, validate_signal_plan
from .successor_operator_limits_v2 import validate_limits
from .successor_demo_binding_v2 import prepare_demo_binding, ENVIRONMENT


def account_facts(snapshot, now_ms, *, not_before_ms):
    """One-way account-wide positions and non-reducing regular entry orders.

Producer must attest complete authenticated reads, single-asset USDT and
    timestamp each read at request START, not completion of a long retry chain.
    Capacity reads belong to the same signal window; quote's 2s rule is NOT
    an account-read timeout. Caller passes original plan preparation time.
Algo/protective orders are not counted as new position capacity.
"""
    if (snapshot.get('environment') != ENVIRONMENT or snapshot.get('complete') is not True
            or snapshot.get('position_mode') != 'ONE_WAY'
            or snapshot.get('multi_assets_margin') is not False):
        raise ValueError('complete_single_asset_demo_account_required')
    for stamp in snapshot['read_started_at_ms'].values():
        if not clock(not_before_ms) <= clock(stamp) <= clock(now_ms):
            raise ValueError('account_facts_stale_or_future')
    if set(snapshot['read_started_at_ms']) != {'positions', 'entry_orders', 'balance'}:
        raise ValueError('account_read_provenance_incomplete')
    positions, orders = snapshot['positions'], snapshot['entry_orders']
    if not isinstance(positions, list) or not isinstance(orders, list):
        raise ValueError('account_rows_invalid')
    occupied = set()
    for row in positions:
        symbol = row['symbol']
        if row.get('positionSide') != 'BOTH':
            raise ValueError('account_position_mode_mismatch')
        if decimal(row['positionAmt'], 'account_amount', positive=False) != 0:
            occupied.add(symbol)
    for row in orders:
        if row.get('positionSide') != 'BOTH':
            raise ValueError('account_order_mode_mismatch')
        reduce = row.get('reduceOnly')
        close = row.get('closePosition', False)
        if reduce not in (True, False, 'true', 'false') or close not in (True, False, 'true', 'false'):
            raise ValueError('account_order_reduction_flag_invalid')
        if reduce in (False, 'false') and close in (False, 'false'):
            occupied.add(row['symbol'])
    if any(not isinstance(s, str) or not s.isalnum() or s != s.upper() for s in occupied):
        raise ValueError('account_symbol_invalid')
    available = decimal(snapshot['available_usdt'], 'available_usdt', positive=False)
    if available < 0:
        raise ValueError('negative_available_margin')
    return occupied, available


def _brackets(facts, symbol, now_ms):
    if (facts.get('environment') != ENVIRONMENT or facts.get('symbol') != symbol
            or not 0 <= now_ms-clock(facts['observed_at_ms']) <= 60000):
        raise ValueError('current_symbol_demo_brackets_required')
    rows = facts['brackets']
    if not isinstance(rows, list) or not rows or len(rows) > 32:
        raise ValueError('brackets_missing_or_unbounded')
    result = []
    end = Decimal(0)
    for row in rows:
        floor = decimal(row['notionalFloor'], 'bracket_floor', positive=False)
        cap = decimal(row['notionalCap'], 'bracket_cap')
        rate = decimal(row['maintMarginRatio'], 'maintenance_rate', positive=False)
        cumulative = decimal(row['cum'], 'maintenance_cumulative', positive=False)
        leverage = row['initialLeverage']
        if (floor != end or cap <= floor or not 0 <= rate < 1 or cumulative < 0
                or type(leverage) is not int or leverage < 1
                or floor*rate-cumulative < 0):
            raise ValueError('bracket_ladder_invalid')
        result.append((floor, cap, rate, cumulative, leverage))
        end = cap
    return result


def select_demo_allocation(*, signal_plan, limits, bracket_facts, requested_notional_usdt,
                           entry_bound, available_usdt, cost_allowance_usdt,
                           liquidation_buffer_r, now_ms):
    """Highest permitted leverage with explicit stop-to-liquidation headroom.

Liquidation solves isolated equity = maintenance at each candidate tier;
the tier at the calculated liquidation notional must be self-consistent.
This is an estimate, not exchange verification or guaranteed stop loss.
"""
    try:
        now = clock(now_ms)
        validate_limits(limits)
        errors = validate_signal_plan(signal_plan, now_ms=now)
        if errors:
            raise ValueError(errors[0])
        notional = decimal(requested_notional_usdt, 'requested_notional')
        if notional > decimal(limits['max_notional_usdt'], 'notional_ceiling'):
            raise ValueError('selected_notional_above_operator_ceiling')
        entry = decimal(entry_bound, 'entry_bound')
        stop = decimal(signal_plan['stop_price'], 'original_stop')
        target = decimal(signal_plan['target_price'], 'original_target')
        side = signal_plan['side']
        sign = Decimal(1) if side == 'long' else Decimal(-1)
        if not (stop < entry < target if side == 'long' else target < entry < stop):
            raise ValueError('allocation_outside_original_geometry')
        cost = decimal(cost_allowance_usdt, 'cost_allowance', positive=False)
        available = decimal(available_usdt, 'available', positive=False)
        buffer = decimal(liquidation_buffer_r, 'explicit_liquidation_buffer')
        if cost < 0 or available < 0:
            raise ValueError('negative_collateral_or_cost')
        tiers = _brackets(bracket_facts, signal_plan['symbol'], now)
        entry_tier = next((t for t in tiers if t[0] <= notional < t[1]), None)
        if entry_tier is None:
            raise ValueError('entry_notional_outside_brackets')
        quantity = notional/entry
        distance = abs(entry-stop)
        for leverage in range(min(limits['max_leverage'], entry_tier[4]), limits['min_leverage']-1, -1):
            margin = notional/Decimal(leverage)
            if margin+cost > available or margin <= cost:
                continue
            liquidation = None
            for floor, cap, rate, cumulative, _ in tiers:
                price = (sign*quantity*entry-(margin-cost)-cumulative)/(quantity*(sign-rate))
                if price > 0 and floor <= quantity*price < cap:
                    liquidation = price
                    break
            if liquidation is None or sign*(stop-liquidation) < buffer*distance:
                continue
            allocation = dict(environment=ENVIRONMENT, signal_plan_hash=signal_plan['plan_hash'],
                candidate_id=signal_plan['candidate_id'], symbol=signal_plan['symbol'], side=side,
                leverage=leverage, margin_type='ISOLATED', max_notional_usdt=str(notional),
                max_loss_usdt=str(quantity*distance), entry_bound=str(entry),
                initial_margin_usdt=str(margin), collateral_hold_usdt=str(margin+cost),
                cost_allowance_usdt=str(cost), liquidation_buffer_r=str(buffer),
                estimated_liquidation_price=str(liquidation), original_stop_price=str(stop),
                observed_at_ms=now, bracket_facts_hash=digest(bracket_facts),
                operator_limits_hash=digest(limits), liquidation_exchange_verified=False)
            allocation['allocation_hash'] = digest(allocation)
            return dict(status='ALLOCATION_PREPARED', allocation=allocation, executable=False)
        raise ValueError('no_leverage_within_range_supports_original_stop_and_margin')
    except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError) as exc:
        return dict(status='REJECTED', reason=str(exc), allocation=None, executable=False)


def prepare_allocated_binding(*, signal_plan, limits, bracket_facts, requested_notional_usdt,
                              quote, rules, compatibility, policy, available_usdt,
                              cost_allowance_usdt, liquidation_buffer_r, now_ms):
    """Join allocator to the existing IOC draft; no reservation or submit yet.

Caller supplies all transport policy values explicitly. No fixture thresholds
are installed as a live default. Both price and size are rechecked after rounding.
"""
    try:
        sign = Decimal(1) if signal_plan['side'] == 'long' else Decimal(-1)
        ref = decimal(signal_plan['entry_reference'], 'entry')
        stop = decimal(signal_plan['stop_price'], 'stop')
        bound = ref+sign*decimal(policy['max_public_demo_basis_r'], 'basis_bound')*abs(ref-stop)
        selected = select_demo_allocation(signal_plan=signal_plan, limits=limits,
            bracket_facts=bracket_facts, requested_notional_usdt=requested_notional_usdt,
            entry_bound=bound, available_usdt=available_usdt, cost_allowance_usdt=cost_allowance_usdt,
            liquidation_buffer_r=liquidation_buffer_r, now_ms=now_ms)
        if selected['status'] != 'ALLOCATION_PREPARED':
            return selected
        allocation = selected['allocation']
        reservation = dict(allocation, status='RESERVED', reference='prepared:'+signal_plan['candidate_id'],
            reserved_at_ms=now_ms, expires_at_ms=signal_plan['expires_at_ms'])
        if sign < 0:
            # Reserve enough quantity headroom for a favourable short fill up
            # to the original stop, BEFORE the existing IOC builder checks it.
            reservation['max_loss_usdt'] = str(decimal(requested_notional_usdt, 'notional')*abs(bound-stop)/stop)
        result = prepare_demo_binding(signal_plan=signal_plan, quote=quote, rules=rules,
            compatibility=compatibility, reservation=reservation, policy=policy, now_ms=now_ms)
        if result['status'] != 'DEMO_BINDING_DRAFT_READY':
            return result
        binding = result['binding']
        # SHORT better-price fills can be above the sell limit. Cap by original
        # stop: any fill outside that geometry is rejected, never claimed <=100.
        ceiling_price = max(bound, stop) if sign < 0 else bound
        qty = decimal(binding['entry_request']['quantity'], 'ioc_quantity')
        step = decimal(rules['step_size'], 'step')
        from decimal import ROUND_DOWN
        qty = min(qty, decimal(requested_notional_usdt, 'notional')/ceiling_price)
        qty = (qty/step).to_integral_value(rounding=ROUND_DOWN)*step
        if qty < decimal(rules['min_qty'], 'min_qty'):
            raise ValueError('allocation_quantity_below_minimum')
        price = decimal(binding['entry_request']['price'], 'ioc_price')
        if qty*price < decimal(rules['min_notional'], 'min_notional'):
            raise ValueError('allocation_below_min_notional')
        binding['entry_request']['quantity'] = format(qty, 'f')
        binding['risk_evidence']['stop_risk_usdt'] = str(qty*abs(price-stop))
        # Step rounding changes collateral and fee/quantity ratios. Recompute
        # at final quantity, never rely on pre-rounded liquidation estimates.
        resized = select_demo_allocation(signal_plan=signal_plan, limits=limits,
            bracket_facts=bracket_facts, requested_notional_usdt=str(qty*bound),
            entry_bound=bound, available_usdt=available_usdt,
            cost_allowance_usdt=cost_allowance_usdt, liquidation_buffer_r=liquidation_buffer_r,
            now_ms=now_ms)
        if resized['status'] != 'ALLOCATION_PREPARED':
            return resized
        allocation = resized['allocation']
        allocation['max_notional_usdt'] = str(decimal(requested_notional_usdt, 'notional'))
        binding['margin_request']['leverage'] = allocation['leverage']
        binding['risk_evidence']['max_loss_usdt'] = allocation['max_loss_usdt']
        binding['risk_evidence']['max_notional_usdt'] = str(decimal(requested_notional_usdt, 'notional'))
        # The reservation holds the worst geometric notional margin (short
        # favourable fill can be higher than the IOC price) plus explicit costs.
        allocation['collateral_hold_usdt'] = str(qty*ceiling_price/Decimal(allocation['leverage'])
            +decimal(cost_allowance_usdt, 'cost', positive=False))
        if decimal(allocation['collateral_hold_usdt'], 'hold') > decimal(available_usdt, 'available', positive=False):
            raise ValueError('rounded_allocation_exceeds_available_margin')
        binding['binding_hash'] = digest({k:v for k,v in binding.items() if k != 'binding_hash'})
        allocation['entry_request_hash'] = digest(binding['entry_request'])
        allocation['allocation_hash'] = digest({k:v for k,v in allocation.items() if k != 'allocation_hash'})
        return dict(status='ALLOCATION_BINDING_PREPARED', allocation=allocation,
            binding=binding, executable=False, reservation_created=False)
    except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError) as exc:
        return dict(status='REJECTED', reason=str(exc), executable=False)

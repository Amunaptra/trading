"""Pure successor -> Demo IOC preparation, never its own permission path.

Reuses V4 entry rounding. Copies the signal's fixed stop/target verbatim;
requires caller-owned risk reservation and current Demo compatibility facts.
The live sealed successor adapter consumes this builder; the builder itself
owns no HTTP, order submission, or promotion of the signal's NONE authority.
"""
from decimal import Decimal

from research_lab.cpc_successor_v1.signal_plan_v2 import (
    ENGINE, clock, decimal, digest, validate_signal_plan,
)
from .cpc_entry_order import build_cpc_entry_order

SCHEMA = 'CPCSuccessorDemoBindingDraftV2'
ENVIRONMENT = 'binance_futures_demo'


def original_quote_deadline(binding):
    """Immutable price lifetime; constructing a new binding cannot renew it."""
    proof=binding['quote_clock']
    observed=clock(proof['observed_at_ms']);validated=clock(proof['validated_at_ms'])
    age=proof['max_age_ms']
    if (proof.get('schema_version')!='SuccessorDemoQuoteLifetimeV1'
            or type(age)is not int or not 0<age<=2000
            or validated!=binding['prepared_at_ms'] or not observed<=validated<=observed+age
            or proof.get('valid_until_ms')!=observed+age):
        raise ValueError('original_quote_clock_invalid')
    return observed+age


def prepare_demo_binding(*, signal_plan, quote, rules, compatibility, reservation, policy, now_ms):
    try:
        now = clock(now_ms)
        errors = validate_signal_plan(signal_plan, now_ms=now)
        if errors: raise ValueError(errors[0])
        symbol, side = signal_plan['symbol'], signal_plan['side']
        sign = Decimal(1) if side == 'long' else Decimal(-1)
        if (policy.get('mode') != 'PREPARATION_ONLY' or policy.get('environment') != ENVIRONMENT
                or policy.get('orders_enabled') is not False):
            raise ValueError('preparation_only_demo_policy_required')
        if (compatibility.get('symbol') != symbol or compatibility.get('environment') != ENVIRONMENT
                or compatibility.get('tradeable') is not True
                or compatibility.get('position_mode') != 'ONE_WAY'):
            raise ValueError('demo_symbol_or_position_mode_incompatible')
        if (quote.get('market_environment') != ENVIRONMENT or quote.get('symbol') != symbol
                or rules.get('market_environment') != ENVIRONMENT or rules.get('symbol') != symbol):
            raise ValueError('demo_quote_and_rules_required')
        age_limit = policy['max_quote_age_ms']
        if type(age_limit) is not int or not 0 < age_limit <= 2000:
            raise ValueError('existing_demo_quote_age_cap_invalid')
        for value in (quote, compatibility):
            stamp = clock(value['observed_at_ms'])
            if not signal_plan['prepared_at_ms'] <= stamp <= now or now-stamp > age_limit:
                raise ValueError('demo_binding_fact_stale_or_future')
        if (reservation.get('status') != 'RESERVED' or reservation.get('environment') != ENVIRONMENT
                or reservation.get('signal_plan_hash') != signal_plan['plan_hash']
                or reservation.get('candidate_id') != signal_plan['candidate_id']
                or reservation.get('symbol') != symbol or reservation.get('side') != side):
            raise ValueError('explicit_matching_risk_reservation_required')
        if (not isinstance(reservation.get('reference'), str) or not reservation['reference'].strip()
                or not signal_plan['prepared_at_ms'] <= clock(reservation['reserved_at_ms']) <= now
                or not now < clock(reservation['expires_at_ms']) <= signal_plan['expires_at_ms']):
            raise ValueError('risk_reservation_clock_or_reference_invalid')
        leverage = reservation['leverage']
        if (type(leverage) is not int or not 1 <= leverage <= 20
                or reservation.get('margin_type') != 'ISOLATED'):
            raise ValueError('existing_demo_margin_or_leverage_cap_invalid')
        entry = decimal(signal_plan['entry_reference'], 'entry')
        stop = decimal(signal_plan['stop_price'], 'stop')
        target = decimal(signal_plan['target_price'], 'target')
        public_risk = sign*(entry-stop)
        bid, ask = decimal(quote['best_bid'], 'bid'), decimal(quote['best_ask'], 'ask')
        if bid > ask: raise ValueError('crossed_demo_book')
        spread = (ask-bid)/((ask+bid)/2)*10000
        if spread > decimal(policy['max_demo_spread_bp'], 'spread_cap'):
            raise ValueError('demo_spread_above_existing_cap')
        touch = ask if side == 'long' else bid
        basis_r = abs(touch-entry)/public_risk
        basis_limit = decimal(policy['max_public_demo_basis_r'], 'explicit_basis_limit')
        if basis_r > basis_limit: raise ValueError('public_demo_basis_outside_declared_bound')
        if sign*(touch-decimal(signal_plan['frozen_breakout_level'], 'breakout')) <= 0:
            raise ValueError('demo_price_lost_original_breakout')
        if not (stop < touch < target if side == 'long' else target < touch < stop):
            raise ValueError('demo_price_outside_fixed_geometry')
        # Conservative sizing at the worst allowed basis boundary, not 100-USDT
        # measurement notional or leverage-multiplied margin. Quantity may only
        # decrease when V4's existing tick/step helper rounds the request.
        bound = entry+sign*basis_limit*public_risk
        if not (stop < bound < target if side == 'long' else target < bound < stop):
            raise ValueError('declared_entry_bound_outside_fixed_geometry')
        max_loss = decimal(reservation['max_loss_usdt'], 'reserved_max_loss')
        max_notional = decimal(reservation['max_notional_usdt'], 'reserved_max_notional')
        quantity = min(max_loss/abs(bound-stop), max_notional/bound,
            decimal(rules['max_qty'], 'entry_and_protection_max_quantity'))
        band = decimal(policy['max_entry_adverse_band_bp'], 'explicit_ioc_band')
        if band > 15: raise ValueError('existing_demo_ioc_band_cap_exceeded')
        request, reasons = build_cpc_entry_order(symbol=symbol, side=side, approved_quantity=quantity,
            quote=quote, rules=rules, now_ms=now, max_quote_age_ms=age_limit,
            max_adverse_band_bp=band, approved_entry_anchor=bound)
        if request is None: raise ValueError('ioc_request_invalid:'+','.join(reasons))
        price, qty = decimal(request['price'], 'limit_price'), decimal(request['quantity'], 'quantity')
        if not (price >= ask if side == 'long' else price <= bid):
            raise ValueError('rounded_ioc_not_marketable')
        if not (stop < price < target if side == 'long' else target < price < stop):
            raise ValueError('rounded_ioc_outside_fixed_geometry')
        if qty*price < decimal(rules['min_notional'], 'demo_min_notional'):
            raise ValueError('rounded_ioc_below_demo_min_notional')
        risk = qty*abs(price-stop)
        if risk > max_loss or qty*price > max_notional:
            raise ValueError('rounded_ioc_exceeds_reserved_risk')
        request['newClientOrderId'] = 'csv2_'+signal_plan['candidate_id'][:30]
        draft = dict(schema_version=SCHEMA, engine=ENGINE, timeframe='5m', environment=ENVIRONMENT,
            runtime_authority='NONE', execution_authority='NONE', eligible_for_execution=False,
            orders_enabled=False, executable=False, economic_validation=False,
            signal_plan_hash=signal_plan['plan_hash'], candidate_id=signal_plan['candidate_id'],
            prepared_at_ms=now, close_time=signal_plan['close_time'],
            quote_clock=dict(schema_version='SuccessorDemoQuoteLifetimeV1',
                observed_at_ms=quote['observed_at_ms'],validated_at_ms=now,max_age_ms=age_limit,
                valid_until_ms=quote['observed_at_ms']+age_limit),
            expires_at_ms=min(signal_plan['expires_at_ms'], reservation['expires_at_ms']),
            entry_request=request, margin_request=dict(leverage=leverage, margin_type='ISOLATED'),
            protection_spec=dict(stop_price=signal_plan['stop_price'], target_price=signal_plan['target_price'],
                target_mode='FIXED_PRICE_NOT_RECOMPUTED_FROM_FILL', target_count=1),
            risk_evidence=dict(reference=reservation['reference'], stop_risk_usdt=str(risk),
                max_loss_usdt=str(max_loss), max_notional_usdt=str(max_notional),
                public_demo_basis_r=str(basis_r)),
            integration_state='NOT_REGISTERED_NOT_SUBMITTABLE')
        if 'tp_order_type' in policy:
            if policy['tp_order_type'] not in ('TAKE_PROFIT_MARKET','TAKE_PROFIT'):
                raise ValueError('successor_tp_order_type_invalid')
            draft['protection_spec']['tp_order_type']=policy['tp_order_type']
        draft['binding_hash'] = digest(draft)
        return dict(status='DEMO_BINDING_DRAFT_READY', executable=False, binding=draft)
    except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError) as exc:
        return dict(status='REJECTED', executable=False, binding=None, reason=str(exc))

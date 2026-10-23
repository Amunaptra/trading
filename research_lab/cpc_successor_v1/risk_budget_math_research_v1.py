"""Inert all-in risk sizing algebra, not a live allocation policy or guarantee.

All assumptions must be supplied explicitly. No live imports, data reads,
network, defaults, order authorization or parameter optimization.
"""
from decimal import Decimal, ROUND_DOWN


def _d(value):
    result=Decimal(str(value))
    if not result.is_finite():
        raise ValueError('finite_values_required')
    return result


def size_under_assumptions(*, side, entry_bound, source_stop, adverse_exit_bound,
                           entry_fee_rate, exit_fee_rate, fixed_cost_allowance,
                           total_loss_budget, notional_ceiling, quantity_step,
                           min_quantity, min_notional):
    e,s,x,fi,fo,f,b,n,step,qmin,nmin=map(_d,(
        entry_bound,source_stop,adverse_exit_bound,entry_fee_rate,exit_fee_rate,
        fixed_cost_allowance,total_loss_budget,notional_ceiling,quantity_step,
        min_quantity,min_notional))
    if (side not in ('long','short') or min(e,s,x,b,n,step)<=0
            or min(fi,fo,f,qmin,nmin)<0 or fi>=1 or fo>=1):
        raise ValueError('invalid_explicit_assumptions')
    sign=Decimal(1 if side=='long' else -1)
    if sign*(e-s)<=0 or sign*(s-x)<0:
        raise ValueError('stop_or_adverse_exit_wrong_side')
    if b<=f:
        return dict(status='NO_FEASIBLE_QUANTITY',reason='fixed_cost_consumes_budget',
                    execution_authority='NONE')
    unit_loss=sign*(e-x)
    unit_cost=unit_loss+e*fi+x*fo
    q=min(n/e,(b-f)/unit_cost)
    q=(q/step).to_integral_value(rounding=ROUND_DOWN)*step
    if q<=0 or q<qmin or q*e<nmin:
        return dict(status='NO_FEASIBLE_QUANTITY',reason='exchange_minimum_under_budget',
                    execution_authority='NONE')
    total=q*unit_cost+f
    assert total<=b and q*e<=n
    return dict(status='RESEARCH_SIZED',quantity=str(q),notional=str(q*e),
                unchanged_source_stop=str(s),stop_trigger_loss=str(q*sign*(e-s)),
                adverse_exit_price_loss=str(q*unit_loss),
                assumed_fees=str(q*(e*fi+x*fo)),fixed_cost_allowance=str(f),
                modeled_all_in_loss=str(total),budget=str(b),
                bound_conditional_on_explicit_price_and_cost_assumptions=True,
                exchange_gap_guarantee=False,execution_authority='NONE',
                economic_advantage_established=False)

"""Caps per-trade notional so $ risk at the original stop cannot exceed a
fixed ceiling, regardless of how wide or narrow that trade's stop distance
is. Restriction-only: the result can never exceed selected_notional_usdt —
it can only reduce it. Does not read live state, does not place orders.
"""
from decimal import Decimal


def compute_capped_notional(selected_notional_usdt, entry_reference, stop_price, risk_ceiling_usdt):
    selected = Decimal(str(selected_notional_usdt))
    entry = Decimal(str(entry_reference))
    stop = Decimal(str(stop_price))
    ceiling = Decimal(str(risk_ceiling_usdt))
    if entry <= 0:
        raise ValueError('entry_reference_must_be_positive')
    stop_distance_pct = abs(entry - stop) / entry
    if stop_distance_pct == 0:
        raise ValueError('stop_distance_must_be_nonzero')
    risk_limited_notional = ceiling / stop_distance_pct
    return min(selected, risk_limited_notional)

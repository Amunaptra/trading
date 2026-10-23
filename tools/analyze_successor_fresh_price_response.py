"""Actual pre-entry price/activity response, descriptive only, no threshold."""
from decimal import Decimal as D


def measure(price,previous_close,flow,side):
    if side not in ('long','short'):raise ValueError('side')
    op,hi,lo,close=(D(str(price[key])) for key in ('open','high','low','close'))
    previous=D(str(previous_close));direction=1 if side=='long' else -1
    if not all(v.is_finite() and v>0 for v in (op,hi,lo,close,previous)) or lo>min(op,close) or hi<max(op,close):
        raise ValueError('price_geometry')
    width=hi-lo;body=direction*(close-op);step_bps=direction*(close/previous-1)*10000
    result=dict(close_time=price['close_time'],open=str(op),high=str(hi),low=str(lo),close=str(close),
        previous_close=str(previous),directional_body_bps=str(direction*(close/op-1)*10000),
        directional_close_step_bps=str(step_bps),directional_body_range_fraction=str(body/width) if width else None,
        close_location_relative_to_side=str((close-lo if side=='long' else hi-close)/width) if width else None,
        price_flow_state=flow['quality'],aggressor_pressure=None,quote_volume=None,
        close_step_bps_per_million_traded_quote=None,
        role='REALIZED_PRE_ENTRY_RESPONSE_NOT_CAUSAL_IMPACT_ABSORPTION_OR_CONTINUATION_FORECAST')
    if flow['quality']=='OK':
        quote=D(flow['values']['quote_volume']);delta=D(flow['values']['signed_quote_delta'])
        if not quote.is_finite() or quote<=0:raise ValueError('positive_quote')
        result.update(aggressor_pressure=str(direction*delta/quote),quote_volume=str(quote),
            close_step_bps_per_million_traded_quote=str(step_bps*1000000/quote))
    return result

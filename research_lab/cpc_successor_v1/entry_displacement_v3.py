"""Inert displacement evidence, independent of planned stop/risk.

No caller in live entry/coverage/V4. Does not declare FRESH or profitability.
Mean candle range is deliberately NOT labeled ATR or an impulse-age measure.
"""
from decimal import Decimal, InvalidOperation
from typing import Mapping, Sequence, Any

FIVE=300000

def measure_displacement(*,side:str,entry:Any,frozen_level:Any,
                         base_bars:Sequence[Mapping[str,Any]],base_close_time:int,
                         signal_close_time:int,as_of_ms:int)->dict:
    out=dict(schema_version='SuccessorIndependentDisplacementEvidenceV3',
             runtime_authority='NONE',execution_authority='NONE',
             eligible_for_execution=False,economic_validation=False,
             impulse_freshness='NOT_IDENTIFIED',risk_inputs_consumed=False)
    try:
        if side not in ('long','short'):raise ValueError('side_invalid')
        if not all(type(x) is int for x in (base_close_time,signal_close_time,as_of_ms)):
            raise ValueError('clock_invalid')
        if not base_close_time<signal_close_time<=as_of_ms or signal_close_time%FIVE!=FIVE-1:
            raise ValueError('causal_clock_invalid')
        if len(base_bars)!=12:raise ValueError('exact_pretrigger_base12_required')
        def number(value):
            if isinstance(value,bool):raise ValueError('boolean_price')
            n=Decimal(str(value))
            if not n.is_finite() or n<=0:raise ValueError('price_invalid')
            return n
        e,l=number(entry),number(frozen_level);sign=Decimal(1 if side=='long' else -1)
        displacement=sign*(e-l)
        if displacement<=0:raise ValueError('entry_not_beyond_level')
        highs,lows=[],[]
        for i,b in enumerate(base_bars):
            end=base_close_time-(11-i)*FIVE
            if b['close_time']!=end or b['open_time']!=end-FIVE+1 or end%FIVE!=FIVE-1:
                raise ValueError('pretrigger_base_grid_invalid')
            if type(b.get('received_at_ms')) is not int or not end<b['received_at_ms']<=as_of_ms:
                raise ValueError('causal_receipt_unavailable')
            op,hi,lo,cl=(number(b[k]) for k in ('open','high','low','close'))
            if lo>min(op,cl) or hi<max(op,cl):raise ValueError('ohlc_invalid')
            highs.append(hi);lows.append(lo)
        if l!=(max(highs) if side=='long' else min(lows)):
            raise ValueError('frozen_base_level_mismatch')
        width=max(highs)-min(lows)
        mean_range=sum((h-lo for h,lo in zip(highs,lows)),Decimal(0))/12
        if width<=0 or mean_range<=0:raise ValueError('zero_base_scale')
        return dict(out,quality='OBSERVED',side=side,base_close_time=base_close_time,
                    signal_close_time=signal_close_time,as_of_ms=as_of_ms,
                    displacement_price=str(displacement),displacement_pct_of_level=str(100*displacement/l),
                    frozen_base_width=str(width),pretrigger_mean_candle_range=str(mean_range),
                    displacement_in_base_widths=str(displacement/width),
                    displacement_in_base_mean_ranges=str(displacement/mean_range),
                    reference_role='PRETRIGGER_PRICE_SCALE_NOT_STOP_RISK_OR_ENTRY_CANDLE_RANGE')
    except (ValueError,KeyError,TypeError,InvalidOperation) as exc:
        return dict(out,quality='UNAVAILABLE',reason=str(exc))

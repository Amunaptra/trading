"""Causal two-turn 5m leg ownership; descriptive context, never a trade rule.

One explicitly named interpretation, not a unique true market impulse. Origins
are price-owned and survive hourly refreshes. No stop, target, regime or outcome
is consumed. Unseen prefix / intrabar ordering is not inferred.
"""
from dataclasses import asdict, dataclass, replace
import hashlib
import json
from .setup_lifecycle_v3 import Bar, FIVE
from .formation_motif_v3 import Turn, append_turn

VERSION='CPCSuccessorTwoTurnImpulseOriginV3.0.0-research'


@dataclass(frozen=True)
class Leg:
    identity: str
    side: str
    origin: Turn
    boundary: Turn
    first_cross: int
    peak: float
    failed_at: int|None=None


@dataclass(frozen=True)
class Observer:
    symbol: str
    recent: tuple[Bar,...]=()
    turns: tuple[Turn,...]=()
    long: Leg|None=None
    short: Leg|None=None
    ambiguous_pivots: int=0


def create(symbol):
    if not isinstance(symbol,str) or not symbol:raise ValueError('symbol_required')
    return Observer(symbol)


def pair(turns,side):
    # H -> L -> closed above H (long); mirrored L -> H for short.
    origin_kind='LOW' if side=='long' else 'HIGH'
    origins=[t for t in turns if t.kind==origin_kind]
    if not origins:return None
    origin=origins[-1]
    barriers=[t for t in turns if t.kind!=origin_kind and t.pivot_at<origin.pivot_at]
    if not barriers:return None
    barrier=barriers[-1]
    if (barrier.price-origin.price)*(1 if side=='long' else -1)<=0:return None
    return origin,barrier


def advance(state,raw,*,as_of_ms):
    b=Bar.parse(raw)
    if type(as_of_ms) is not int or b.close_time>as_of_ms or raw.get('closed') is False:
        raise ValueError('future_or_unclosed_bar')
    if state.recent:
        last=state.recent[-1]
        if b.close_time==last.close_time:
            if b!=last:raise ValueError('same_clock_price_conflict')
            return state
        if b.close_time-last.close_time!=FIVE:raise ValueError('bar_gap_or_reorder')
    recent=(state.recent+(b,))[-256:];turns=state.turns;dual=False
    if len(recent)>=5:
        five=recent[-5:];p=five[2]
        hi=p.high>max(x.high for i,x in enumerate(five) if i!=2)
        lo=p.low<min(x.low for i,x in enumerate(five) if i!=2)
        dual=hi and lo
        if hi!=lo:
            turns=append_turn(turns,Turn('HIGH' if hi else 'LOW',p.high if hi else p.low,
                                        p.close_time,b.close_time))
    legs={}
    for side in ('long','short'):
        sign=1 if side=='long' else -1;leg=getattr(state,side)
        if leg and leg.failed_at is None:
            peak=max(leg.peak,b.high) if sign>0 else min(leg.peak,b.low)
            leg=replace(leg,peak=peak,failed_at=b.close_time if sign*(b.close-leg.origin.price)<=0 else None)
        if leg is None or leg.failed_at is not None:
            seed=pair(turns,side)
            if seed and state.recent and not dual:
                origin,boundary=seed
                # Never recycle old turns after a failure or retrodate a crossing.
                new_seed=leg is None or min(origin.pivot_at,boundary.pivot_at)>leg.failed_at
                crossed=sign*(state.recent[-1].close-boundary.price)<=0<sign*(b.close-boundary.price)
                if new_seed and crossed and max(origin.confirmed_at,boundary.confirmed_at)<=b.close_time:
                    identity=dict(version=VERSION,symbol=state.symbol,side=side,
                        origin=asdict(origin),boundary=asdict(boundary),first_cross=b.close_time)
                    digest=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode()).hexdigest()
                    leg=Leg(digest,side,origin,boundary,b.close_time,b.high if sign>0 else b.low)
        legs[side]=leg
    return Observer(state.symbol,recent,turns,legs['long'],legs['short'],state.ambiguous_pivots+int(dual))


def evidence(state,side):
    if side not in ('long','short'):raise ValueError('side_invalid')
    leg=getattr(state,side);end=state.recent[-1].close_time if state.recent else None
    result=dict(schema_version=VERSION,symbol=state.symbol,side=side,observed_at=end,
        retained_prefix_start=state.recent[0].close_time if state.recent else None,
        unknown_pre_prefix_history=True,ambiguous_pivots=state.ambiguous_pivots,
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False,clock_basis='CLOSED_5M_PRICE_PROJECTION_NOT_TICK_OR_RECEIPT_REPLAY')
    if leg is None:return dict(result,status='NO_CAUSAL_TWO_TURN_LEG_OBSERVED',leg=None)
    sign=1 if side=='long' else -1;last=state.recent[-1]
    return dict(result,status='FAILED_ORIGIN' if leg.failed_at else 'OBSERVED_ACTIVE_LEG',
        leg=asdict(leg),bars_since_first_cross=(end-leg.first_cross)//FIVE,
        bars_since_origin=(end-leg.origin.pivot_at)//FIVE,
        directional_origin_to_close_pct=100*sign*(last.close-leg.origin.price)/leg.origin.price,
        directional_origin_to_peak_pct=100*sign*(leg.peak-leg.origin.price)/leg.origin.price,
        retracement_from_peak_pct=100*sign*(leg.peak-last.close)/leg.peak)

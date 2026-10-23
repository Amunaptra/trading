"""One frozen1h range attempt; no universe selector, fees, IO or orders."""
from dataclasses import asdict,dataclass,replace
from decimal import Decimal as D
import hashlib
import json
from .setup_lifecycle_v3 import Bar
from .formation_motif_v3 import Turn,append_turn

HOUR=3600000
VERSION='SuccessorClosed1hFailedRangeEscapeV1.0.0-research'


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def parse(raw,at):
    b=Bar.parse({k:raw[k] for k in ('close_time','open','high','low','close')})
    if type(at) is not int or b.close_time>at or raw.get('closed') is False or (b.close_time+1)%HOUR:
        raise ValueError('closed_1h_source_required')
    if 'open_time' in raw and raw['open_time']!=b.close_time-HOUR+1:raise ValueError('source_not_1h')
    if raw.get('timeframe','1h')!='1h':raise ValueError('source_not_1h')
    return b


@dataclass(frozen=True)
class State:
    identity:str
    symbol:str
    turns:tuple[Turn,...]
    upper:float
    lower:float
    center:str
    formed_at:int
    last:Bar
    phase:str='WAIT_FIRST_CLOSED_ESCAPE'
    escape_side:str|None=None
    escaped_at:int|None=None
    excursion:float|None=None
    returned_at:int|None=None


@dataclass(frozen=True)
class Transition:
    state:State
    observation:dict|None=None


def seed(symbol,turns,forming_bars,*,as_of_ms):
    if not isinstance(symbol,str) or not symbol or not 5<=len(forming_bars)<=256:
        raise ValueError('range_identity_or_prefix_bound')
    bars=tuple(parse(b,as_of_ms) for b in forming_bars)
    if any(b.close_time-a.close_time!=HOUR for a,b in zip(bars,bars[1:])):raise ValueError('forming_hour_gap')
    observed=()
    for i in range(4,len(bars)):
        five=bars[i-4:i+1];p=five[2]
        high=p.high>max(b.high for j,b in enumerate(five) if j!=2)
        low=p.low<min(b.low for j,b in enumerate(five) if j!=2)
        if high and low:observed=()  # Unknown pivot order cannot seed ancestry.
        elif high or low:
            observed=append_turn(observed,Turn('HIGH' if high else 'LOW',p.high if high else p.low,p.close_time,bars[i].close_time))
    turns=tuple(turns)
    if len(turns)!=4 or turns!=observed or turns[-1].confirmed_at!=bars[-1].close_time:
        raise ValueError('four_latest_confirmed_hour_turns_required')
    highs=[t.price for t in turns if t.kind=='HIGH'];lows=[t.price for t in turns if t.kind=='LOW']
    if len(highs)!=2 or len(lows)!=2 or highs[1]>highs[0] or lows[1]<lows[0]:
        raise ValueError('observed_converging_or_balanced_required')
    upper,lower=max(highs),min(lows)
    if lower>=upper:raise ValueError('range_inverted')
    if turns[0].pivot_at<bars[0].close_time or any(not lower<=b.close<=upper for b in bars if b.close_time>=turns[0].pivot_at):
        raise ValueError('forming_range_already_closed_breached_or_unknown')
    center=str((D(str(upper))+D(str(lower)))/2)
    identity=digest(dict(version=VERSION,symbol=symbol,source_timeframe='1h',turns=[asdict(t) for t in turns],
                         formed_at=bars[-1].close_time,upper=upper,lower=lower,center=center))
    return State(identity,symbol,turns,upper,lower,center,bars[-1].close_time,bars[-1])


def observe(state,entry,at):
    side='short' if state.escape_side=='up' else 'long';sign=D(-1 if side=='short' else 1)
    e,stop,target=D(str(entry)),D(str(state.excursion)),D(state.center)
    risk=sign*(e-stop);reward=sign*(target-e)
    if risk<=0 or reward<=0:raise ValueError('source_observation_geometry')
    body=dict(schema_version='SuccessorClosed1hFailedAuctionPriceObservationV1',source_version=VERSION,
        symbol=state.symbol,side=side,source_timeframe='1h',range_identity=state.identity,
        source_formed_at=state.formed_at,source_escaped_at=state.escaped_at,source_returned_at=state.returned_at,
        source_as_of_ms=at,range_upper=str(state.upper),range_lower=str(state.lower),range_center=state.center,
        entry_reference=str(e),stop_price=str(stop),target_price=str(target),risk_distance=str(risk),
        gross_target_r=str(reward/risk),target_mode='FROZEN_RANGE_INTERIOR_NOT_2R',
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        executable=False,orders_enabled=False,economic_validation=False,
        clock_basis='CLOSED1H_SOURCE_PRICE_OBSERVATION_NOT_EXECUTABLE_RECEIPT_OR_FILL')
    body['price_evidence_id']=digest(body)
    # Observation receipt/prepare time is evidence, never a new attempt identity.
    body['observation_id']=digest([VERSION,state.symbol,side,state.identity,state.escaped_at,state.returned_at])
    return body


def advance(state,raw,*,as_of_ms):
    bar=parse(raw,as_of_ms)
    if bar.close_time==state.last.close_time:
        if bar!=state.last:raise ValueError('same_hour_price_conflict')
        return Transition(state)
    if bar.close_time-state.last.close_time!=HOUR:raise ValueError('source_hour_gap_or_reorder')
    if state.returned_at is not None:return Transition(replace(state,last=bar))
    if state.escaped_at is None:
        side='up' if bar.close>state.upper else 'down' if bar.close<state.lower else None
        return Transition(replace(state,last=bar,escape_side=side,escaped_at=bar.close_time if side else None,
            excursion=bar.high if side=='up' else bar.low if side else None,
            phase='CLOSED_ESCAPE_OBSERVED' if side else state.phase))
    up=state.escape_side=='up';peak=max(state.excursion,bar.high) if up else min(state.excursion,bar.low)
    changed=replace(state,last=bar,excursion=peak)
    still_outside=bar.close>state.upper if up else bar.close<state.lower
    if still_outside:return Transition(changed)
    changed=replace(changed,returned_at=bar.close_time)
    inside=state.lower<=bar.close<=state.upper
    target_ahead=D(str(bar.close))>D(state.center) if up else D(str(bar.close))<D(state.center)
    if not inside:return Transition(replace(changed,phase='PASSED_RANGE_WITHOUT_INSIDE_RETURN_NO_ENTRY'))
    if not target_ahead:return Transition(replace(changed,phase='CENTER_ALREADY_PASSED_NO_ENTRY'))
    changed=replace(changed,phase='FIRST_INSIDE_RETURN_PRICE_OBSERVATION')
    return Transition(changed,observe(changed,bar.close,as_of_ms))

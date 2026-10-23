"""Bounded causal price formation; no economic qualification or financial IO."""
from __future__ import annotations
from dataclasses import asdict, dataclass, replace
import hashlib
import json
from .setup_lifecycle_v3 import Bar, FIVE

VERSION='CPCSuccessorFormationMotifV3.0.0-research'


@dataclass(frozen=True)
class Turn:
    kind: str
    price: float
    pivot_at: int
    confirmed_at: int


@dataclass(frozen=True)
class Formation:
    setup_id: str
    turns: tuple[Turn,...]
    archetype: str
    upper: float
    lower: float
    formed_at: int
    parent_id: str|None=None
    first_cross: int|None=None
    side: str|None=None
    failed_at: int|None=None


@dataclass(frozen=True)
class Observer:
    symbol: str
    recent: tuple[Bar,...]=()
    turns: tuple[Turn,...]=()
    active: Formation|None=None
    event: str='WAIT_FOUR_ALTERNATING_TURNS'


def create(symbol):
    if not isinstance(symbol,str) or not symbol:raise ValueError('symbol_required')
    return Observer(symbol)


def archetype(turns):
    if len(turns)!=4 or any(a.kind==b.kind for a,b in zip(turns,turns[1:])):
        raise ValueError('four_alternating_turns_required')
    highs=[t.price for t in turns if t.kind=='HIGH'];lows=[t.price for t in turns if t.kind=='LOW']
    if len(highs)!=2 or len(lows)!=2:raise ValueError('two_highs_two_lows_required')
    dh=highs[1]-highs[0];dl=lows[1]-lows[0]
    if dh==0 and dl==0:return 'BALANCED'
    if dh<=0 and dl>=0:return 'CONVERGING'
    if dh>=0 and dl<=0:return 'EXPANDING'
    return 'UPWARD_STAIRS' if dh>0 and dl>0 else 'DOWNWARD_STAIRS'


def append_turn(turns,turn):
    if turns and turns[-1].kind==turn.kind:
        extreme=turn.price>turns[-1].price if turn.kind=='HIGH' else turn.price<turns[-1].price
        return turns[:-1]+(turn,) if extreme else turns
    return (turns+(turn,))[-4:]


def make_formation(symbol,turns,at,parent=None):
    shape=archetype(turns)
    upper=max(t.price for t in turns if t.kind=='HIGH');lower=min(t.price for t in turns if t.kind=='LOW')
    if lower>=upper:raise ValueError('inverted_formation')
    identity=dict(version=VERSION,symbol=symbol,turns=[asdict(t) for t in turns])
    sid=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return Formation(sid,turns,shape,upper,lower,at,parent_id=parent)


def advance(state,raw,*,as_of_ms):
    b=Bar.parse(raw)
    if type(as_of_ms) is not int or b.close_time<0 or b.close_time>as_of_ms or raw.get('closed') is False:
        raise ValueError('future_or_unclosed_bar')
    if state.recent:
        last=state.recent[-1]
        if b.close_time==last.close_time:
            if b!=last:raise ValueError('same_clock_price_conflict')
            return state
        if b.close_time-last.close_time!=FIVE:raise ValueError('bar_gap_or_reorder')
    recent=(state.recent+(b,))[-256:];turns=state.turns;new_turn=False;dual=False
    if len(recent)>=5:
        five=recent[-5:];p=five[2]
        hi=p.high>max(x.high for i,x in enumerate(five) if i!=2)
        lo=p.low<min(x.low for i,x in enumerate(five) if i!=2)
        dual=hi and lo
        if hi!=lo:
            turn=Turn('HIGH' if hi else 'LOW',p.high if hi else p.low,p.close_time,b.close_time)
            updated=append_turn(turns,turn);new_turn=updated!=turns;turns=updated
    active=state.active;event='AMBIGUOUS_TURN_ORDER' if dual else 'WAIT_FOUR_ALTERNATING_TURNS'
    if active is not None:
        if active.failed_at is not None:event='FAILED_ATTEMPT_NOT_RESURRECTED'
        elif active.first_cross is None:
            side='long' if b.close>active.upper else 'short' if b.close<active.lower else None
            if side:
                active=replace(active,first_cross=b.close_time,side=side);event='FIRST_CLOSED_FORMATION_CROSS'
            else:event='INSIDE_FROZEN_FORMATION'
        else:
            outside=b.close>active.upper if active.side=='long' else b.close<active.lower
            if outside:event='CONTINUING_OLD_FORMATION_CROSS'
            else:
                active=replace(active,failed_at=b.close_time);event='FAILED_FORMATION_CROSS'
    if new_turn and len(turns)==4:
        reset_after=(active.failed_at or active.first_cross) if active else None
        may_form=active is None or (reset_after is not None and min(t.pivot_at for t in turns)>reset_after)
        if may_form:
            candidate=make_formation(state.symbol,turns,b.close_time,active.setup_id if active else None)
            start=turns[0].pivot_at
            if start<recent[0].close_time:event='UNKNOWN_FORMATION_HISTORY_NOT_RETAINED'
            elif any(x.close>candidate.upper or x.close<candidate.lower for x in recent if x.close_time>=start):
                event='FORMING_BOUNDARY_ALREADY_CLOSED_BREACHED'
            else:active=candidate;event='FOUR_TURN_FORMATION_OBSERVED_NOT_ECONOMICALLY_QUALIFIED'
    return Observer(state.symbol,recent,turns,active,event)


def evidence(state):
    return dict(schema_version=VERSION,symbol=state.symbol,event=state.event,
        observed_at=state.recent[-1].close_time if state.recent else None,
        formation=asdict(state.active) if state.active else None,
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False,base_quality='STRUCTURAL_MOTIF_NOT_DIRECTIONAL_EXPECTANCY',
        clock_basis='CLOSED_PRICE_PROJECTION_NOT_AUTHENTICATED_RECEIPT_REPLAY')

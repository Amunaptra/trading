"""Bounded causal parent/child ownership, not admission or order authority."""
from dataclasses import asdict,dataclass,replace
import hashlib,json
from . import impulse_origin_v3 as root

VERSION='CPCSuccessorSetupHierarchyV3.1.0-research'


@dataclass(frozen=True)
class Child:
    identity: str
    parent_id: str
    side: str
    origin: root.Turn
    boundary: root.Turn
    first_cross: int
    sequence: int
    structural_class: str
    predecessor_id: str|None
    peak: float
    failed_at: int|None=None
    failure_reason: str|None=None


@dataclass(frozen=True)
class Observer:
    parent: root.Observer
    long_child: Child|None=None
    short_child: Child|None=None
    events: tuple[dict,...]=()


def create(symbol):return Observer(root.create(symbol))


def structure_class(side,origin,boundary,reference):
    sign=1 if side=='long' else -1
    a=sign*(origin.price-reference.origin.price)
    b=sign*(boundary.price-reference.boundary.price)
    return 'PROGRESSIVE' if a>0 and b>0 else 'REGRESSIVE' if a<0 and b<0 else 'MIXED_OR_EQUAL'


def advance(state,raw,*,as_of_ms):
    parent=root.advance(state.parent,raw,as_of_ms=as_of_ms)
    if parent is state.parent:return state
    bar=parent.recent[-1];events=[];children={}
    # Dual pivot confirmation has unknown order; keep context but no child birth.
    dual=parent.ambiguous_pivots>state.parent.ambiguous_pivots
    for side in ('long','short'):
        sign=1 if side=='long' else -1;leg=getattr(parent,side)
        child=getattr(state,side+'_child')
        if leg and leg.first_cross==bar.close_time:
            events.append(dict(kind='PARENT_BIRTH',side=side,owner=asdict(leg)))
        if child and (leg is None or leg.identity!=child.parent_id):
            events.append(dict(kind='CHILD_PARENT_REPLACED',side=side,owner=asdict(child)))
            child=None
        if child and child.failed_at is None:
            reason=('PARENT_ORIGIN_FAILED' if leg.failed_at is not None else
                    'CHILD_ORIGIN_FAILED' if sign*(bar.close-child.origin.price)<=0 else None)
            child=replace(child,peak=max(child.peak,bar.high) if sign>0 else min(child.peak,bar.low),
                          failed_at=bar.close_time if reason else None,failure_reason=reason)
            if reason:events.append(dict(kind='CHILD_INVALIDATED',side=side,owner=asdict(child)))
        seed=root.pair(parent.turns,side)
        if leg and leg.failed_at is None and seed and state.parent.recent and not dual:
            origin,boundary=seed
            after=max(leg.first_cross,child.first_cross if child else leg.first_cross)
            new_prices=min(origin.pivot_at,boundary.pivot_at)>after
            crossed=sign*(state.parent.recent[-1].close-boundary.price)<=0<sign*(bar.close-boundary.price)
            if new_prices and crossed and max(origin.confirmed_at,boundary.confirmed_at)<=bar.close_time:
                reference=child or leg
                payload=dict(version=VERSION,symbol=parent.symbol,side=side,parent_id=leg.identity,
                             origin=asdict(origin),boundary=asdict(boundary),first_cross=bar.close_time)
                identity=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
                previous=child
                child=Child(identity,leg.identity,side,origin,boundary,bar.close_time,
                    previous.sequence+1 if previous else 1,structure_class(side,origin,boundary,reference),
                    previous.identity if previous else None,bar.high if sign>0 else bar.low)
                if previous:events.append(dict(kind='CHILD_SUPERSEDED_CONTEXT_NOT_TRADE_EXIT',side=side,owner=asdict(previous)))
                events.append(dict(kind='CHILD_BIRTH',side=side,owner=asdict(child)))
        children[side]=child
    return Observer(parent,children['long'],children['short'],tuple(events))


def evidence(state,side):
    if side not in ('long','short'):raise ValueError('side_invalid')
    child=getattr(state,side+'_child');parent=root.evidence(state.parent,side)
    end=parent['observed_at']
    return dict(schema_version=VERSION,symbol=state.parent.symbol,side=side,parent=parent,
        child=asdict(child) if child else None,
        child_age_bars=(end-child.first_cross)//root.FIVE if child else None,
        child_state='FAILED_CHILD' if child and child.failed_at else 'ACTIVE_CHILD' if child else 'NO_OBSERVED_CHILD',
        birth_events=[event for event in state.events if event['side']==side],
        unknown_pre_prefix_history=True,runtime_authority='NONE',execution_authority='NONE',
        eligible_for_execution=False,economic_validation=False,
        context_replacement_is_trade_exit=False,
        clock_basis='CLOSED_5M_PRICE_HIERARCHY_NOT_TICK_OR_RECEIPT_REPLAY')

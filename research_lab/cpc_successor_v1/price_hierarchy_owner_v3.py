"""Bounded continuous price owner; no admission, SL/TP, IO or order authority."""
from dataclasses import asdict, dataclass, replace
import hashlib
import json
import math
from . import setup_hierarchy_v3 as hierarchy
from . import impulse_origin_v3 as root
from .setup_lifecycle_v3 import Bar, FIVE

VERSION = 'SuccessorPersistentPriceHierarchyOwnerV3.0.0-research'
BOUND = 32768


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def context_clock(value, at):
    if type(at) is not int or type(value) is not int or value < 0 or (value+1)%3600000 or value>at:
        raise ValueError('closed_hour_context_required')
    return value


@dataclass(frozen=True)
class Owner:
    price: hierarchy.Observer
    context_close: int
    prefix_start: int|None = None
    price_revision: int = 0


@dataclass(frozen=True)
class Transition:
    owner: Owner
    new_events: tuple[dict,...] = ()
    consumed_new_price: bool = False


def create(symbol, *, context_close, as_of_ms):
    return Owner(hierarchy.create(symbol), context_clock(context_close,as_of_ms))


def refresh_context(owner, context_close, *, as_of_ms):
    value=context_clock(context_close,as_of_ms)
    if owner.price.parent.recent and owner.price.parent.recent[-1].close_time>as_of_ms:
        raise ValueError('context_observation_precedes_owned_price')
    if value<owner.context_close:raise ValueError('context_rewind')
    return owner if value==owner.context_close else replace(owner,context_close=value)


def consume(owner, raw, *, as_of_ms):
    price=hierarchy.advance(owner.price,raw,as_of_ms=as_of_ms)
    if price is owner.price:
        return Transition(owner)  # Retained prior birth is not a new event.
    price=replace(price,parent=replace(price.parent,recent=price.parent.recent[-5:]))
    changed=replace(owner,price=price,prefix_start=owner.prefix_start if owner.prefix_start is not None
                    else price.parent.recent[-1].close_time,price_revision=owner.price_revision+1)
    return Transition(changed,price.events,True)


def checkpoint(owner):
    body=dict(schema_version=VERSION,owner=asdict(owner),runtime_authority='NONE',
              execution_authority='NONE',eligible_for_execution=False,economic_validation=False,
              unknown_pre_prefix_history=True)
    body['checkpoint_sha256']=digest(body)
    if len(json.dumps(body,allow_nan=False).encode())>BOUND:raise ValueError('owner_checkpoint_bound')
    return body


def _clock(value,last):
    if type(value) is not int or value<0 or (value+1)%FIVE or value>last:
        raise ValueError('owner_closed_clock_invalid')
    return value


def _price(value):
    if isinstance(value,bool) or type(value) not in (int,float) or not math.isfinite(value) or value<=0:
        raise ValueError('owner_price_invalid')
    return value


def _turn(raw,last):
    turn=root.Turn(**raw)
    if turn.kind not in ('HIGH','LOW'):raise ValueError('owner_turn_kind')
    _price(turn.price);_clock(turn.pivot_at,last);_clock(turn.confirmed_at,last)
    if turn.confirmed_at!=turn.pivot_at+2*FIVE:raise ValueError('owner_pivot_confirmation')
    return turn


def _parent(raw,symbol,side,last):
    if raw is None:return None
    data=dict(raw);data['origin']=_turn(data['origin'],last);data['boundary']=_turn(data['boundary'],last)
    leg=root.Leg(**data);sign=1 if side=='long' else -1
    if leg.side!=side or leg.origin.kind!=('LOW' if sign>0 else 'HIGH') or leg.boundary.kind==leg.origin.kind:
        raise ValueError('owner_parent_side')
    _clock(leg.first_cross,last);_price(leg.peak)
    if not leg.boundary.pivot_at<leg.origin.pivot_at or max(leg.origin.confirmed_at,leg.boundary.confirmed_at)>leg.first_cross:
        raise ValueError('owner_parent_ancestry')
    if sign*(leg.boundary.price-leg.origin.price)<=0:raise ValueError('owner_parent_geometry')
    if leg.failed_at is not None and _clock(leg.failed_at,last)<leg.first_cross:raise ValueError('owner_parent_failure_clock')
    expected=digest(dict(version=root.VERSION,symbol=symbol,side=side,
        origin=asdict(leg.origin),boundary=asdict(leg.boundary),first_cross=leg.first_cross))
    if leg.identity!=expected:raise ValueError('owner_parent_identity')
    return leg


def _child(raw,symbol,side,parent,last):
    if raw is None:return None
    data=dict(raw);data['origin']=_turn(data['origin'],last);data['boundary']=_turn(data['boundary'],last)
    child=hierarchy.Child(**data)
    _clock(child.first_cross,last);_price(child.peak)
    if child.side!=side or not isinstance(child.parent_id,str) or len(child.parent_id)!=64 or any(
            c not in '0123456789abcdef' for c in child.parent_id):raise ValueError('owner_child_parent')
    if parent and child.parent_id!=parent.identity:raise ValueError('owner_child_parent')
    if (parent and min(child.origin.pivot_at,child.boundary.pivot_at)<=parent.first_cross) or max(
            child.origin.confirmed_at,child.boundary.confirmed_at)>child.first_cross:
        raise ValueError('owner_child_ancestry')
    sign=1 if side=='long' else -1
    if child.origin.kind!=('LOW' if sign>0 else 'HIGH') or child.boundary.kind==child.origin.kind or (
            not child.boundary.pivot_at<child.origin.pivot_at or sign*(child.boundary.price-child.origin.price)<=0):
        raise ValueError('owner_child_geometry')
    if type(child.sequence) is not int or child.sequence<1 or (child.sequence==1)!=(child.predecessor_id is None):
        raise ValueError('owner_child_sequence')
    if child.predecessor_id is not None and (not isinstance(child.predecessor_id,str) or len(child.predecessor_id)!=64
            or any(c not in '0123456789abcdef' for c in child.predecessor_id) or child.predecessor_id==child.identity):
        raise ValueError('owner_child_predecessor')
    if child.structural_class not in ('PROGRESSIVE','REGRESSIVE','MIXED_OR_EQUAL'):raise ValueError('owner_child_class')
    if (child.failed_at is None)!=(child.failure_reason is None):raise ValueError('owner_child_failure_state')
    if child.failed_at is not None:
        if _clock(child.failed_at,last)<child.first_cross or child.failure_reason not in ('PARENT_ORIGIN_FAILED','CHILD_ORIGIN_FAILED'):
            raise ValueError('owner_child_failure_clock')
    if parent and parent.failed_at is not None and child.failed_at is None:raise ValueError('failed_parent_active_child')
    expected=digest(dict(version=hierarchy.VERSION,symbol=symbol,side=side,parent_id=child.parent_id,
        origin=asdict(child.origin),boundary=asdict(child.boundary),first_cross=child.first_cross))
    if child.identity!=expected:raise ValueError('owner_child_identity')
    return child


def restore(payload, *, as_of_ms):
    if len(json.dumps(payload,allow_nan=False).encode())>BOUND:raise ValueError('owner_checkpoint_bound')
    body={k:v for k,v in payload.items() if k!='checkpoint_sha256'}
    if payload.get('checkpoint_sha256')!=digest(body):raise ValueError('owner_checksum_mismatch')
    if payload.get('schema_version')!=VERSION or any(payload.get(k)!='NONE' for k in ('runtime_authority','execution_authority')) or (
            payload.get('eligible_for_execution') is not False or payload.get('economic_validation') is not False
            or payload.get('unknown_pre_prefix_history') is not True):raise ValueError('owner_capability_contract')
    data=payload['owner'];raw=data['price'];p=raw['parent'];symbol=p['symbol']
    if not isinstance(symbol,str) or not symbol:raise ValueError('owner_symbol')
    context=context_clock(data['context_close'],as_of_ms)
    recent=tuple(Bar.parse(b) for b in p['recent'])
    if not 0<=len(recent)<=5:raise ValueError('owner_recent_bound')
    revision=data['price_revision'];prefix=data['prefix_start']
    if type(revision) is not int or revision<0:raise ValueError('owner_revision')
    if not recent:
        if revision or prefix is not None or p['turns'] or p['long'] or p['short'] or raw['long_child'] or raw['short_child'] or raw['events']:
            raise ValueError('owner_empty_inconsistent')
        return create(symbol,context_close=context,as_of_ms=as_of_ms)
    last=recent[-1].close_time
    if last>as_of_ms or any(b.close_time-a.close_time!=FIVE for a,b in zip(recent,recent[1:])):
        raise ValueError('owner_recent_chronology')
    _clock(prefix,last)
    if revision!=(last-prefix)//FIVE+1 or len(recent)!=min(5,revision):raise ValueError('owner_prefix_revision')
    if recent[0].close_time!=last-(len(recent)-1)*FIVE:raise ValueError('owner_recent_clock')
    turns=tuple(_turn(t,last) for t in p['turns'])
    if len(turns)>4 or any(a.kind==b.kind or a.pivot_at>=b.pivot_at for a,b in zip(turns,turns[1:])):
        raise ValueError('owner_turn_ancestry')
    if type(p['ambiguous_pivots']) is not int or p['ambiguous_pivots']<0:raise ValueError('owner_ambiguity_count')
    long=_parent(p['long'],symbol,'long',last);short=_parent(p['short'],symbol,'short',last)
    parent=root.Observer(symbol,recent,turns,long,short,p['ambiguous_pivots'])
    long_child=_child(raw['long_child'],symbol,'long',long,last)
    short_child=_child(raw['short_child'],symbol,'short',short,last)
    if raw['long_child'] is not None and long is None or raw['short_child'] is not None and short is None:
        raise ValueError('owner_current_child_without_parent')
    events=tuple(raw['events'])
    allowed={'PARENT_BIRTH','CHILD_PARENT_REPLACED','CHILD_INVALIDATED','CHILD_SUPERSEDED_CONTEXT_NOT_TRADE_EXIT','CHILD_BIRTH'}
    if len(events)>8 or any(e.get('kind') not in allowed or e.get('side') not in ('long','short') or not isinstance(e.get('owner'),dict) for e in events):
        raise ValueError('owner_event_bound_or_shape')
    for event in events:
        obj=event['owner'];side=event['side']
        if event['kind']=='PARENT_BIRTH':
            leg=_parent(obj,symbol,side,last)
            if leg.first_cross!=last or leg!=getattr(parent,side):raise ValueError('owner_birth_event_mismatch')
        elif event['kind'] in ('CHILD_BIRTH','CHILD_INVALIDATED'):
            child=_child(obj,symbol,side,getattr(parent,side),last)
            if child!= (long_child if side=='long' else short_child):raise ValueError('owner_child_event_mismatch')
            if event['kind']=='CHILD_BIRTH' and child.first_cross!=last:raise ValueError('owner_child_birth_clock')
            if event['kind']=='CHILD_INVALIDATED' and child.failed_at!=last:raise ValueError('owner_child_failure_event_clock')
        else:
            parent_for_event=getattr(parent,side)
            if parent_for_event is not None and obj.get('parent_id')!=parent_for_event.identity:
                parent_for_event=None
            _child(obj,symbol,side,parent_for_event,last)
            # Replaced predecessor parent can be outside current state. Validate
            # its own identity/clocks, not an invented complete earlier ancestry.
    return Owner(hierarchy.Observer(parent,long_child,short_child,events),context,prefix,revision)


def evidence(owner,side):
    return dict(schema_version=VERSION,context_close=owner.context_close,
        price_revision=owner.price_revision,prefix_start=owner.prefix_start,
        retained_price_bars=len(owner.price.parent.recent),hierarchy=hierarchy.evidence(owner.price,side),
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False,entry_admission='NOT_IMPLEMENTED',
        persistence_role='TRUSTED_CALLER_OWNS_ATOMIC_IO_NOT_EXACTLY_ONCE_ORDER_DELIVERY')

"""Bounded continuous cold observation; no strategy or execution authority."""
from dataclasses import asdict,dataclass,replace
import hashlib
import json
from tools.probe_successor_inner_recovery import Event,Turn,Bar,FIVE,identity,advance as advance_event

VERSION='SuccessorInnerRecoveryContinuousOwnerV1-research'
PHASES={'PENDING_INNER_RECOVERY','TARGET_ALREADY_REVISITED','ALREADY_CROSSED_BY_CONFIRMATION',
    'PRE_TRIGGER_BOTH_BOUNDARIES_UNKNOWN_ORDER','PRE_TRIGGER_STOP_INVALIDATED','PRE_TRIGGER_TARGET_REVISITED',
    'FIRST_INNER_RECLAIM_OBSERVED_NOT_ENTRY_AUTHORITY','REPLACED_BY_DISTINCT_EPISODE'}


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class Owner:
    symbol:str
    recent:tuple[Bar,...]=()
    turns:tuple[Turn,...]=()
    long:Event|None=None
    short:Event|None=None
    long_claim:str|None=None
    short_claim:str|None=None
    consumed:int=0
    last_received_at:int|None=None
    records:tuple[dict,...]=()


def create(symbol):
    if not isinstance(symbol,str) or not symbol:raise ValueError('symbol')
    return Owner(symbol)


def candidate(symbol,side,turns,recent):
    if len(turns)!=6:return None
    expected=('HIGH','LOW')*3 if side=='long' else ('LOW','HIGH')*3
    if tuple(t.kind for t in turns)!=expected:return None
    sign=1 if side=='long' else -1;a,b,c,d,e,f=[sign*t.price for t in turns]
    if not(c>a and d>b and e<c and f>=d and f<e<c):return None
    last=recent[-1]
    if turns[-1].confirmed_at!=last.close_time:return None
    inner,stop,target=turns[4].price,turns[5].price,turns[2].price
    after=[r for r in recent if r.close_time>turns[-1].pivot_at]
    if len(after)!=2:raise ValueError('confirmation_price_history')
    touched=any(r.high>=target if side=='long' else r.low<=target for r in after)
    crossed=any(sign*(r.close-inner)>0 for r in after)
    phase='TARGET_ALREADY_REVISITED' if touched else 'ALREADY_CROSSED_BY_CONFIRMATION' if crossed else 'PENDING_INNER_RECOVERY'
    return Event(identity(symbol,side,turns),symbol,side,turns,inner,stop,target,last.close_time,last,phase)


def advance(owner,raw,*,as_of_ms):
    bar=Bar.parse(raw)
    received=raw.get('received_at_ms',as_of_ms)
    if type(as_of_ms) is not int or type(received) is not int or not bar.close_time<=received<=as_of_ms or raw.get('closed') is False:
        raise ValueError('future_or_unclosed_receipt')
    if owner.recent:
        last=owner.recent[-1]
        if bar.close_time==last.close_time:
            if bar!=last:raise ValueError('same_clock_conflict')
            return owner
        if bar.close_time-last.close_time!=FIVE:raise ValueError('gap_or_reorder')
        if received<owner.last_received_at:raise ValueError('receipt_clock_reorder')
    recent=(owner.recent+(bar,))[-5:];turns=owner.turns;changed=False;records=[];events={};claims={}
    for side in ('long','short'):
        event=getattr(owner,side)
        if event:
            value=advance_event(event,raw,as_of_ms=as_of_ms)
            if value.phase!=event.phase:records.append(dict(kind='EVENT_PHASE',event=asdict(value),observed_at=received))
            event=value
        events[side]=event;claims[side]=getattr(owner,side+'_claim')
    if len(recent)==5:
        pivot=recent[2];others=[p for i,p in enumerate(recent) if i!=2]
        hi=pivot.high>max(p.high for p in others);lo=pivot.low<min(p.low for p in others)
        if hi and lo:
            turns=();records.append(dict(kind='DUAL_TURN_UNKNOWN_ANCESTRY',pivot_at=pivot.close_time,observed_at=received))
        elif hi!=lo:
            turn=Turn('HIGH' if hi else 'LOW',pivot.high if hi else pivot.low,pivot.close_time,bar.close_time)
            if turns and turns[-1].kind==turn.kind:
                extreme=turn.price>turns[-1].price if hi else turn.price<turns[-1].price
                if extreme:turns=turns[:-1]+(turn,);changed=True
            else:turns=(turns+(turn,))[-6:];changed=True
    if changed:
        for side in ('long','short'):
            value=candidate(owner.symbol,side,turns,recent)
            if value is None:continue
            claim=digest(dict(version=VERSION,symbol=owner.symbol,side=side,anchors=[asdict(t) for t in turns[:5]]))
            if claims[side]==claim:
                records.append(dict(kind='SUPPRESSED_SAME_COUNTERATTEMPT_VARIANT',side=side,
                    related_event_id=events[side].event_id,variant_event_id=value.event_id,observed_at=received))
                continue
            old=events[side]
            if old and old.phase=='PENDING_INNER_RECOVERY':
                old=replace(old,phase='REPLACED_BY_DISTINCT_EPISODE')
                records.append(dict(kind='EVENT_PHASE',event=asdict(old),observed_at=received))
            events[side]=value;claims[side]=claim
            records.append(dict(kind='EVENT_BIRTH',event=asdict(value),episode_claim=claim,observed_at=received))
    return Owner(owner.symbol,recent,turns,events['long'],events['short'],claims['long'],claims['short'],
        owner.consumed+1,received,tuple(records))


def checkpoint(owner):
    value=dict(version=VERSION,owner=asdict(owner),runtime_authority='NONE',execution_authority='NONE')
    return dict(value,sha256=digest(value))


def restore(value,*,as_of_ms):
    body={k:v for k,v in value.items() if k!='sha256'}
    if len(json.dumps(value,allow_nan=False))>65536 or digest(body)!=value['sha256']:raise ValueError('checkpoint_checksum_or_bound')
    if value['version']!=VERSION or any(value[k]!='NONE' for k in ('runtime_authority','execution_authority')):
        raise ValueError('checkpoint_authority')
    raw=dict(value['owner']);raw['recent']=tuple(Bar.parse(r) for r in raw['recent'])
    raw['turns']=tuple(Turn(**t) for t in raw['turns']);raw['records']=tuple(raw['records'])
    for side in ('long','short'):
        e=raw[side]
        if e is not None:
            e=dict(e);e['turns']=tuple(Turn(**t) for t in e['turns']);e['last_bar']=Bar.parse(e['last_bar']);event=Event(**e)
            if event.phase not in PHASES or event.symbol!=raw['symbol'] or event.side!=side:raise ValueError('checkpoint_event_identity')
            # Existing frozen event validator checks id/geometry without advancing.
            advance_event(event,asdict(event.last_bar),as_of_ms=as_of_ms)
            if event.born_at!=event.turns[-1].confirmed_at or event.born_at>event.last_bar.close_time:
                raise ValueError('checkpoint_event_clock')
            if (event.phase=='FIRST_INNER_RECLAIM_OBSERVED_NOT_ENTRY_AUTHORITY')!=(event.trigger_at is not None):
                raise ValueError('checkpoint_trigger_phase')
            if event.trigger_at is not None and not event.born_at<event.trigger_at<=event.last_bar.close_time:
                raise ValueError('checkpoint_trigger_clock')
            raw[side]=event
    owner=Owner(**raw)
    if len(owner.recent)>5 or len(owner.turns)>6 or type(owner.consumed) is not int or owner.consumed<len(owner.recent):
        raise ValueError('checkpoint_resources')
    if owner.recent:
        if owner.last_received_at>as_of_ms or owner.recent[-1].close_time>owner.last_received_at:
            raise ValueError('checkpoint_future')
        if any(b.close_time-a.close_time!=FIVE for a,b in zip(owner.recent,owner.recent[1:])):raise ValueError('checkpoint_gap')
    for a,b in zip(owner.turns,owner.turns[1:]):
        if a.kind==b.kind or a.pivot_at>=b.pivot_at:raise ValueError('checkpoint_turn_order')
    if any(t.confirmed_at!=t.pivot_at+2*FIVE or not owner.recent or t.confirmed_at>owner.recent[-1].close_time for t in owner.turns):
        raise ValueError('checkpoint_turn_clock')
    for side in ('long','short'):
        e=getattr(owner,side);claim=getattr(owner,side+'_claim')
        if e and (not owner.recent or e.last_bar!=owner.recent[-1]):raise ValueError('checkpoint_latest_event')
        expected=digest(dict(version=VERSION,symbol=owner.symbol,side=side,anchors=[asdict(t) for t in e.turns[:5]])) if e else None
        if claim!=expected:raise ValueError('checkpoint_episode_claim')
    return owner

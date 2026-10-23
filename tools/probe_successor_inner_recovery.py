"""Cold identity/causality probe only. No execution policy, IO or financial plan."""
from dataclasses import asdict,dataclass,replace
import hashlib
import json
from research_lab.cpc_successor_v1.formation_motif_v3 import Turn
from research_lab.cpc_successor_v1.setup_lifecycle_v3 import Bar,FIVE

VERSION='SuccessorSecondAttemptInnerRecoveryIdentityV1-research'


@dataclass(frozen=True)
class Event:
    event_id:str
    symbol:str
    side:str
    turns:tuple[Turn,...]
    inner:float
    stop:float
    target:float
    born_at:int
    last_bar:Bar
    phase:str
    trigger_at:int|None=None


def identity(symbol,side,turns):
    body=dict(version=VERSION,symbol=symbol,side=side,turns=[asdict(t) for t in turns])
    return hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def derive(rows,as_of_ms):
    if type(as_of_ms) is not int or not 5<=len(rows)<=256:raise ValueError('prefix_bound_or_clock')
    bars=[];turns=();dual=[]
    for raw in rows:
        b=Bar.parse(raw)
        if b.close_time>as_of_ms or raw.get('closed') is False:raise ValueError('future_or_unclosed')
        if bars and b.close_time-bars[-1].close_time!=FIVE:raise ValueError('gap_duplicate_reorder')
        bars.append(b)
        if len(bars)<5:continue
        five=bars[-5:];p=five[2]
        hi=p.high>max(x.high for i,x in enumerate(five) if i!=2)
        lo=p.low<min(x.low for i,x in enumerate(five) if i!=2)
        if hi and lo:
            turns=();dual.append(p.close_time);continue
        if hi==lo:continue
        t=Turn('HIGH' if hi else 'LOW',p.high if hi else p.low,p.close_time,b.close_time)
        if turns and turns[-1].kind==t.kind:
            extreme=t.price>turns[-1].price if t.kind=='HIGH' else t.price<turns[-1].price
            if extreme:turns=turns[:-1]+(t,)
        else:turns=(turns+(t,))[-6:]
    return bars,turns,dual


def seal(symbol,side,rows,*,as_of_ms):
    if not isinstance(symbol,str) or not symbol or side not in ('long','short'):raise ValueError('identity')
    bars,turns,dual=derive(rows,as_of_ms)
    base=dict(version=VERSION,observed_at=bars[-1].close_time,dual_pivot_clocks=dual,
        runtime_authority='NONE',execution_authority='NONE',economic_validation=False,event=None)
    if len(turns)!=6:return dict(base,status='INSUFFICIENT_SIX_TURN_HISTORY')
    sign=1 if side=='long' else -1;expected=('HIGH','LOW')*3 if side=='long' else ('LOW','HIGH')*3
    if tuple(t.kind for t in turns)!=expected:return dict(base,status='OTHER_STRUCTURE')
    a,b,c,d,e,f=[sign*t.price for t in turns]
    if not (c>a and d>b and e<c and f>=d and f<e<c):return dict(base,status='OTHER_STRUCTURE')
    if turns[-1].confirmed_at!=bars[-1].close_time:return dict(base,status='NOT_A_CURRENT_BIRTH')
    inner,stop,target=turns[4].price,turns[5].price,turns[2].price
    after=[r for r in bars if r.close_time>turns[5].pivot_at]
    target_touched=any(r.high>=target if side=='long' else r.low<=target for r in after)
    already_crossed=any(sign*(r.close-inner)>0 for r in after)
    phase='TARGET_ALREADY_REVISITED' if target_touched else 'ALREADY_CROSSED_BY_CONFIRMATION' if already_crossed else 'PENDING_INNER_RECOVERY'
    event=Event(identity(symbol,side,turns),symbol,side,turns,inner,stop,target,turns[-1].confirmed_at,bars[-1],phase)
    return dict(base,status='EVENT_IDENTITY_OBSERVED_NOT_QUALIFIED',event=event)


def advance(event,raw,*,as_of_ms):
    if event.event_id!=identity(event.symbol,event.side,event.turns):raise ValueError('identity_changed')
    if (event.inner,event.stop,event.target)!=(event.turns[4].price,event.turns[5].price,event.turns[2].price):
        raise ValueError('geometry_changed')
    bar=Bar.parse(raw)
    if type(as_of_ms) is not int or bar.close_time>as_of_ms or raw.get('closed') is False:raise ValueError('future_or_unclosed')
    if bar.close_time==event.last_bar.close_time:
        if bar!=event.last_bar:raise ValueError('same_clock_conflict')
        return event
    if bar.close_time-event.last_bar.close_time!=FIVE:raise ValueError('gap_or_reorder')
    if event.phase!='PENDING_INNER_RECOVERY':return replace(event,last_bar=bar)
    stop=bar.low<=event.stop if event.side=='long' else bar.high>=event.stop
    target=bar.high>=event.target if event.side=='long' else bar.low<=event.target
    sign=1 if event.side=='long' else -1
    phase=('PRE_TRIGGER_BOTH_BOUNDARIES_UNKNOWN_ORDER' if stop and target else
        'PRE_TRIGGER_STOP_INVALIDATED' if stop else 'PRE_TRIGGER_TARGET_REVISITED' if target else
        'FIRST_INNER_RECLAIM_OBSERVED_NOT_ENTRY_AUTHORITY' if sign*(bar.close-event.inner)>0 else event.phase)
    trigger=bar.close_time if phase=='FIRST_INNER_RECLAIM_OBSERVED_NOT_ENTRY_AUTHORITY' else None
    return replace(event,last_bar=bar,phase=phase,trigger_at=trigger)

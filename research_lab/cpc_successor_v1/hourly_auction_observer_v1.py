"""Bounded continuous 1h range discovery and outcome-independent ownership."""
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from . import hourly_failed_auction_v1 as core

VERSION = 'SuccessorHourlyAuctionObserverV1-research'


@dataclass(frozen=True)
class Observer:
    symbol: str
    recent: tuple = ()
    turns: tuple = ()
    # (pivot_at, minimum closed price since pivot, maximum closed price)
    extrema: tuple = ()
    active: core.State | None = None


@dataclass(frozen=True)
class Transition:
    state: Observer
    events: tuple = ()
    observation: dict | None = None


def create(symbol):
    if not isinstance(symbol, str) or not symbol:
        raise ValueError('symbol_required')
    return Observer(symbol)


def candidate(state, at):
    """Build only from this observer's already-confirmed continuous ancestry."""
    turns = state.turns
    highs = [t.price for t in turns if t.kind == 'HIGH']
    lows = [t.price for t in turns if t.kind == 'LOW']
    if len(turns) != 4 or len(highs) != 2 or len(lows) != 2:
        return None, None
    if highs[1] > highs[0] or lows[1] < lows[0]:
        return None, None
    upper, lower = max(highs), min(lows)
    ancestry = {p: (lo, hi) for p, lo, hi in state.extrema}
    minimum, maximum = ancestry[turns[0].pivot_at]
    identity = core.digest(dict(version=core.VERSION, symbol=state.symbol,
        source_timeframe='1h', turns=[asdict(t) for t in turns], formed_at=at,
        upper=upper, lower=lower, center=str((Decimal(str(upper))+Decimal(str(lower)))/2)))
    evidence = dict(kind='RANGE_CANDIDATE', range_identity=identity, at=at,
        turns=[asdict(t) for t in turns], forming_min_close=minimum,
        forming_max_close=maximum, upper=upper, lower=lower)
    if lower >= upper:
        return None, dict(evidence, disposition='INVERTED_RANGE')
    if minimum < lower or maximum > upper:
        return None, dict(evidence, disposition='FORMING_CLOSED_BREACH')
    sealed = core.State(identity, state.symbol, turns, upper, lower,
        str((Decimal(str(upper))+Decimal(str(lower)))/2), at, state.recent[-1])
    return sealed, evidence


def advance(state, raw, *, as_of_ms):
    bar = core.parse(raw, as_of_ms)
    if state.recent:
        last = state.recent[-1]
        if bar.close_time == last.close_time:
            if bar != last:
                raise ValueError('same_hour_price_conflict')
            return Transition(state)
        if bar.close_time-last.close_time != core.HOUR:
            raise ValueError('source_hour_gap_or_reorder')
    events = []
    active = state.active
    observation = None
    if active is not None:
        old = active
        result = core.advance(active, raw, as_of_ms=as_of_ms)
        active, observation = result.state, result.observation
        if old.escaped_at is None and active.escaped_at is not None:
            events.append(dict(kind='FIRST_ESCAPE', range_identity=active.identity,
                at=bar.close_time, side=active.escape_side))
        if active.returned_at is not None:
            events.append(dict(kind='FIRST_RETURN', range_identity=active.identity,
                at=bar.close_time, disposition=active.phase))
            active = None
    recent = (state.recent+(bar,))[-5:]
    extrema = {p: (min(lo, bar.close), max(hi, bar.close)) for p, lo, hi in state.extrema}
    turns = state.turns
    changed = False
    if len(recent) == 5:
        pivot = recent[2]
        hi = pivot.high > max(b.high for i, b in enumerate(recent) if i != 2)
        lo = pivot.low < min(b.low for i, b in enumerate(recent) if i != 2)
        if hi and lo:
            turns, extrema = (), {}
            events.append(dict(kind='AMBIGUOUS_PIVOT_ANCESTRY_RESET', at=bar.close_time))
        elif hi or lo:
            turn = core.Turn('HIGH' if hi else 'LOW', pivot.high if hi else pivot.low,
                pivot.close_time, bar.close_time)
            updated = core.append_turn(turns, turn)
            changed = updated != turns
            if changed:
                extrema[turn.pivot_at] = (min(b.close for b in recent[2:]), max(b.close for b in recent[2:]))
                turns = updated
    extrema_tuple = tuple((t.pivot_at, *extrema[t.pivot_at]) for t in turns)
    updated = Observer(state.symbol, recent, turns, extrema_tuple, active)
    if changed and len(turns) == 4:
        sealed, evidence = candidate(updated, bar.close_time)
        if evidence is not None:
            if sealed is None:
                events.append(evidence)
            elif active is not None and active.escaped_at is not None:
                events.append(dict(evidence, disposition='SUPPRESSED_ESCAPED_OWNER', owner=active.identity))
            else:
                if active is not None:
                    events.append(dict(kind='WAITING_RANGE_REPLACED', range_identity=active.identity,
                        at=bar.close_time, replacement=sealed.identity))
                events.append(dict(evidence, disposition='OWNED_VALID_BIRTH'))
                updated = replace(updated, active=sealed)
    return Transition(updated, tuple(events), observation)

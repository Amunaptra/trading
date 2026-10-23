"""All confirmed correction seeds before crossing; cold descriptive observer."""
from dataclasses import asdict, dataclass, replace
import hashlib
import json
from . import impulse_origin_v3 as root

VERSION = 'CPCSuccessorCorrectionPhaseV3.0.0-research'


@dataclass(frozen=True)
class Seed:
    identity: str
    side: str
    origin: root.Turn
    boundary: root.Turn
    confirmed_at: int
    status: str
    first_cross: int | None = None
    origin_wick_touched: bool = False


@dataclass(frozen=True)
class Observer:
    prices: root.Observer
    long: Seed | None = None
    short: Seed | None = None
    events: tuple[dict, ...] = ()


def create(symbol):
    return Observer(root.create(symbol))


def advance(state, raw, *, as_of_ms):
    prices = root.advance(state.prices, raw, as_of_ms=as_of_ms)
    if prices is state.prices:
        return state
    bar = prices.recent[-1]; events = []; seeds = {}
    for side in ('long', 'short'):
        sign = 1 if side == 'long' else -1
        seed = getattr(state, side); pair = root.pair(prices.turns, side)
        new = (pair is not None and pair[0].confirmed_at == bar.close_time
               and max(t.confirmed_at for t in pair) <= bar.close_time
               and (seed is None or pair != (seed.origin, seed.boundary)))
        if new:
            if seed and seed.status == 'PENDING':
                events.append(dict(kind='SEED_TERMINAL', owner=asdict(replace(seed, status='REPLACED')),
                                   at=bar.close_time))
            origin, boundary = pair
            payload = dict(version=VERSION, symbol=prices.symbol, side=side,
                           origin=asdict(origin), boundary=asdict(boundary), confirmed_at=bar.close_time)
            identity = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            status = 'ALREADY_BEYOND_ON_CONFIRMATION' if sign*(bar.close-boundary.price) > 0 else 'PENDING'
            seed = Seed(identity, side, origin, boundary, bar.close_time, status)
            events.append(dict(kind='SEED_CONFIRMED', owner=asdict(seed), at=bar.close_time))
        elif seed and seed.status == 'PENDING':
            touched = bar.low <= seed.origin.price if side == 'long' else bar.high >= seed.origin.price
            seed = replace(seed, origin_wick_touched=seed.origin_wick_touched or touched)
            if sign*(bar.close-seed.origin.price) <= 0:
                seed = replace(seed, status='ORIGIN_CLOSE_FAILED')
                events.append(dict(kind='SEED_TERMINAL', owner=asdict(seed), at=bar.close_time))
            elif sign*(state.prices.recent[-1].close-seed.boundary.price) <= 0 < sign*(bar.close-seed.boundary.price):
                seed = replace(seed, status='CROSSED', first_cross=bar.close_time)
                events.append(dict(kind='SEED_CROSSED', owner=asdict(seed), at=bar.close_time))
        seeds[side] = seed
    return Observer(prices, seeds['long'], seeds['short'], tuple(events))

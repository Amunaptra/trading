"""Causal frozen-range lifecycle, not an economic strategy or order authority.

The seed is an observed range, NOT a qualified base. Its identity cannot change
on a context refresh. Phase facts are independent of stops, targets and regime.
This module is staged research; the production entry builder does not import it.
"""
from __future__ import annotations
from dataclasses import dataclass, replace
import hashlib
import json
import math
from typing import Any, Mapping, Sequence

FIVE=300_000
VERSION='CPCSuccessorSetupLifecycleV3.0.0-research'


@dataclass(frozen=True)
class Bar:
    close_time: int
    open: float
    high: float
    low: float
    close: float

    @classmethod
    def parse(cls, raw: Mapping[str,Any]) -> 'Bar':
        end=raw['close_time']
        if type(end) is not int or (end+1)%FIVE:
            raise ValueError('bar_clock_invalid')
        if 'open_time' in raw and raw['open_time']!=end-FIVE+1:
            raise ValueError('bar_open_clock_invalid')
        values=[]
        for key in ('open','high','low','close'):
            if isinstance(raw[key],bool):raise ValueError('boolean_price')
            values.append(float(raw[key]))
        o,h,l,c=values
        if not all(math.isfinite(v) and v>0 for v in values) or l>min(o,c) or h<max(o,c):
            raise ValueError('bar_price_invalid')
        return cls(end,o,h,l,c)


@dataclass(frozen=True)
class SetupState:
    setup_id: str
    symbol: str
    side: str
    upper: float
    lower: float
    seed_end: int
    last_bar: Bar
    phase: str='OBSERVED_RANGE_NOT_QUALIFIED_BASE'
    first_cross: int|None=None
    peak: float|None=None
    correction_started: int|None=None
    correction_peak: float|None=None
    level_touch_after_correction: bool=False
    failed_at: int|None=None
    correction_count: int=0
    resume_count: int=0


def _closed_at(raw: Mapping[str,Any], as_of_ms: int) -> Bar:
    bar=Bar.parse(raw)
    if type(as_of_ms) is not int or bar.close_time>as_of_ms or raw.get('closed') is False:
        raise ValueError('future_or_unclosed_bar')
    return bar


def seed_range(symbol: str, side: str, rows: Sequence[Mapping[str,Any]], *, as_of_ms: int) -> SetupState:
    if not symbol or side not in ('long','short') or not 3<=len(rows)<=24:
        raise ValueError('seed_identity_or_bound')
    bars=[_closed_at(r,as_of_ms) for r in rows]
    if any(b.close_time-a.close_time!=FIVE for a,b in zip(bars,bars[1:])):
        raise ValueError('seed_not_contiguous')
    identity=dict(symbol=symbol,side=side,closed_seed=[b.__dict__ for b in bars])
    digest=hashlib.sha256(json.dumps(identity,sort_keys=True,allow_nan=False).encode()).hexdigest()
    return SetupState(digest,symbol,side,max(b.high for b in bars),min(b.low for b in bars),
        bars[-1].close_time,bars[-1])


def advance(state: SetupState, raw: Mapping[str,Any], *, as_of_ms: int) -> SetupState:
    bar=_closed_at(raw,as_of_ms)
    if bar.close_time==state.last_bar.close_time:
        if bar!=state.last_bar:raise ValueError('same_clock_price_conflict')
        return state
    if bar.close_time-state.last_bar.close_time!=FIVE:
        raise ValueError('setup_bar_gap_or_reorder')
    if state.failed_at is not None:
        # A failed attempt cannot resurrect as a new fresh cross on this seed.
        return replace(state,last_bar=bar)
    sign=1 if state.side=='long' else -1
    level=state.upper if sign>0 else state.lower
    extreme=bar.high if sign>0 else bar.low
    outside=sign*(bar.close-level)>0
    if state.first_cross is None:
        return replace(state,last_bar=bar,
            phase='FIRST_RANGE_CROSS_NOT_QUALIFIED_SETUP' if outside else 'OBSERVED_RANGE_NOT_QUALIFIED_BASE',
            first_cross=bar.close_time if outside else None,peak=extreme if outside else None)
    if not outside:
        return replace(state,last_bar=bar,failed_at=bar.close_time,phase='FAILED_RANGE_CROSS')
    retreat=sign*(bar.close-state.last_bar.close)<0
    correction=state.correction_started
    correction_peak=state.correction_peak
    touched=state.level_touch_after_correction
    corrections=state.correction_count
    if correction is None and retreat:
        correction=bar.close_time;correction_peak=state.peak;corrections+=1;touched=False
    level_touch=bar.low<=level if sign>0 else bar.high>=level
    if correction is not None:
        touched=touched or level_touch
        if sign*(bar.close-correction_peak)>0:
            phase='CLOSED_RETEST_RESUME' if touched else 'CLOSED_MOMENTUM_RESUME_NO_LEVEL_RETEST'
            correction=None;correction_peak=None;touched=False
            resumes=state.resume_count+1
        else:
            phase='CLOSED_CORRECTION_NOT_RESUMED'
            resumes=state.resume_count
    else:
        phase='LEVEL_TOUCH_WITHOUT_SEPARATE_CORRECTION' if level_touch else 'CONTINUING_OLD_CROSS'
        resumes=state.resume_count
    peak=max(state.peak,extreme) if sign>0 else min(state.peak,extreme)
    return replace(state,last_bar=bar,phase=phase,peak=peak,correction_started=correction,
        correction_peak=correction_peak,level_touch_after_correction=touched,
        correction_count=corrections,resume_count=resumes)


def evidence(state: SetupState) -> dict[str,Any]:
    return dict(schema_version=VERSION,setup_id=state.setup_id,symbol=state.symbol,side=state.side,
        range_upper=state.upper,range_lower=state.lower,seed_end=state.seed_end,
        observed_at=state.last_bar.close_time,phase=state.phase,first_cross=state.first_cross,
        failed_at=state.failed_at,correction_count=state.correction_count,resume_count=state.resume_count,
        seed_quality='NOT_ESTABLISHED_BY_RANGE_BOUNDS',freshness_role='EVENT_AGE_NOT_STOP_NORMALIZED_DISPLACEMENT',
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False)

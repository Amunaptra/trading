"""Bounded signal-owned setup checkpoint, research only; no IO or order authority.

Context refresh cannot reseed a movement. Seed replacement is explicit and
requires a failed old attempt and a separate closed post-failure range. Range
qualification is NOT implemented here. Checksum detects accidental corruption,
not malicious forgery or economic validity. Caller owns atomic persistence.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass, replace
import hashlib
import json
import math
from typing import Mapping, Any, Sequence
from .setup_lifecycle_v3 import Bar, SetupState, FIVE, advance, seed_range, evidence

VERSION='CPCSuccessorSetupOwnerV3.1.0-research'
PHASES={'OBSERVED_RANGE_NOT_QUALIFIED_BASE','FIRST_RANGE_CROSS_NOT_QUALIFIED_SETUP',
    'CONTINUING_OLD_CROSS','LEVEL_TOUCH_WITHOUT_SEPARATE_CORRECTION',
    'CLOSED_CORRECTION_NOT_RESUMED','CLOSED_RETEST_RESUME',
    'CLOSED_MOMENTUM_RESUME_NO_LEVEL_RETEST','FAILED_RANGE_CROSS'}


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False,
        separators=(',',':')).encode()).hexdigest()


def context_clock(value,as_of_ms):
    if type(value) is not int or value<0 or (value+1)%3600000 or value>as_of_ms:
        raise ValueError('closed_hour_context_required')
    return value


@dataclass(frozen=True)
class SetupOwner:
    state: SetupState
    seed: tuple[Bar,...]
    recent: tuple[Bar,...]
    context_close: int
    revision: int=0


def create_owner(symbol: str,side: str,rows: Sequence[Mapping[str,Any]],*,context_close: int,as_of_ms: int):
    state=seed_range(symbol,side,rows,as_of_ms=as_of_ms)
    seed=tuple(Bar.parse(row) for row in rows)
    return SetupOwner(state,seed,seed,context_clock(context_close,as_of_ms))


def refresh_context(owner: SetupOwner,context_close: int,*,as_of_ms: int):
    current=context_clock(context_close,as_of_ms)
    if current<owner.context_close:raise ValueError('context_clock_rewind')
    # Context is metadata. It neither resets state nor creates a price event.
    return owner if current==owner.context_close else replace(owner,context_close=current)


def consume_bar(owner: SetupOwner,row: Mapping[str,Any],*,as_of_ms: int):
    state=advance(owner.state,row,as_of_ms=as_of_ms)
    return owner if state is owner.state else replace(owner,state=state,
        recent=(owner.recent+(state.last_bar,))[-24:],revision=owner.revision+1)


def replace_failed_seed(owner: SetupOwner,rows: Sequence[Mapping[str,Any]],*,as_of_ms: int):
    if owner.state.failed_at is None:raise ValueError('active_setup_cannot_be_reseeded')
    candidate=seed_range(owner.state.symbol,owner.state.side,rows,as_of_ms=as_of_ms)
    if (Bar.parse(rows[0]).close_time<=owner.state.failed_at
            or candidate.seed_end<owner.state.last_bar.close_time):
        raise ValueError('new_seed_requires_separate_post_failure_evidence')
    seed=tuple(Bar.parse(row) for row in rows)
    return SetupOwner(candidate,seed,seed,owner.context_close,
        owner.revision+1)


def checkpoint(owner: SetupOwner):
    payload=dict(schema_version=VERSION,state=asdict(owner.state),seed=[asdict(b) for b in owner.seed],
        recent=[asdict(b) for b in owner.recent],
        context_close=owner.context_close,revision=owner.revision,
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False)
    payload['checkpoint_sha256']=digest(payload)
    return payload


def restore_checkpoint(payload: Mapping[str,Any],*,as_of_ms: int):
    """Restore bounded trusted checkpoint; never guess phase from latest OHLC."""
    body={k:v for k,v in payload.items() if k!='checkpoint_sha256'}
    if len(json.dumps(payload,allow_nan=False))>20000:raise ValueError('checkpoint_bound')
    if payload.get('checkpoint_sha256')!=digest(body):raise ValueError('checkpoint_checksum_mismatch')
    if (payload.get('schema_version')!=VERSION or payload.get('runtime_authority')!='NONE'
            or payload.get('execution_authority')!='NONE' or payload.get('eligible_for_execution') is not False
            or payload.get('economic_validation') is not False):
        raise ValueError('checkpoint_contract_invalid')
    context=context_clock(payload['context_close'],as_of_ms)
    revision=payload['revision']
    if type(revision) is not int or revision<0:raise ValueError('checkpoint_revision_invalid')
    raw=dict(payload['state']);raw['last_bar']=Bar.parse(raw['last_bar'])
    state=SetupState(**raw)
    seed=seed_range(state.symbol,state.side,payload['seed'],as_of_ms=as_of_ms)
    if (state.setup_id!=seed.setup_id or state.upper!=seed.upper or state.lower!=seed.lower
            or state.seed_end!=seed.seed_end or state.phase not in PHASES
            or state.last_bar.close_time<seed.seed_end or state.last_bar.close_time>as_of_ms):
        raise ValueError('checkpoint_seed_or_phase_invalid')
    for key in ('correction_count','resume_count'):
        if type(getattr(state,key)) is not int or getattr(state,key)<0:
            raise ValueError('checkpoint_count_invalid')
    for key in ('first_cross','correction_started','failed_at'):
        clock=getattr(state,key)
        if clock is not None and (type(clock) is not int or (clock+1)%FIVE
                or not state.seed_end<clock<=state.last_bar.close_time):
            raise ValueError('checkpoint_event_clock_invalid')
    for price in (state.peak,state.correction_peak):
        if price is not None and (isinstance(price,bool) or not math.isfinite(price) or price<=0):
            raise ValueError('checkpoint_event_price_invalid')
    if ((state.first_cross is None)!=(state.phase=='OBSERVED_RANGE_NOT_QUALIFIED_BASE')
            or (state.first_cross is None)!=(state.peak is None)
            or (state.failed_at is not None)!=(state.phase=='FAILED_RANGE_CROSS')
            or (state.correction_started is None)!=(state.correction_peak is None)
            or (state.correction_started is not None and state.phase not in
                ('CLOSED_CORRECTION_NOT_RESUMED','FAILED_RANGE_CROSS'))
            or (state.phase=='CLOSED_CORRECTION_NOT_RESUMED' and
                (state.correction_started is None or state.correction_count<1))
            or (state.failed_at is not None and state.first_cross>state.failed_at)
            or (state.phase=='FIRST_RANGE_CROSS_NOT_QUALIFIED_SETUP' and state.first_cross!=state.last_bar.close_time)
            or (state.phase in ('CLOSED_RETEST_RESUME','CLOSED_MOMENTUM_RESUME_NO_LEVEL_RETEST')
                and state.resume_count<1)):
        raise ValueError('checkpoint_phase_state_inconsistent')
    if state.first_cross is None and state.last_bar.close_time==state.seed_end and state.last_bar!=seed.last_bar:
        raise ValueError('checkpoint_seed_price_conflict')
    recent=tuple(Bar.parse(b) for b in payload['recent'])
    if (not 3<=len(recent)<=24 or recent[-1]!=state.last_bar
            or recent[0].close_time<payload['seed'][0]['close_time']
            or any(b.close_time-a.close_time!=FIVE for a,b in zip(recent,recent[1:]))):
        raise ValueError('checkpoint_recent_bars_invalid')
    return SetupOwner(state,tuple(Bar.parse(b) for b in payload['seed']),recent,context,revision)


def owner_evidence(owner: SetupOwner):
    return dict(schema_version=VERSION,context_close=owner.context_close,revision=owner.revision,
        setup_lifecycle=evidence(owner.state),checkpoint_sha256=checkpoint(owner)['checkpoint_sha256'],
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False,base_qualification='NOT_IMPLEMENTED')

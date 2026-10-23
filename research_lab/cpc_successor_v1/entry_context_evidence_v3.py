"""Inert causal context assembly: displacement and price ownership, not a gate.

Reuses existing hierarchy unchanged. Native level and observed leg boundary
are different identities; no unique global impulse is inferred from a prefix.
"""
from typing import Mapping, Sequence, Any
from decimal import Decimal,InvalidOperation
from . import setup_hierarchy_v3 as hierarchy
from .entry_displacement_v3 import measure_displacement,FIVE

def build_context(*,symbol:str,side:str,pattern:Mapping[str,Any],
                  causal_bars:Sequence[Mapping[str,Any]],conflicting_close_times:Sequence[int])->dict:
    out=dict(schema_version='SuccessorIndependentEntryContextV3',symbol=symbol,side=side,
             runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
             economic_validation=False,admission_decision='NOT_PROVIDED',
             unknown_pre_prefix_history=True)
    try:
        end,cutoff,decision=(pattern[k] for k in ('signal_close_time','as_of_ms','decision_time'))
        if not all(type(x) is int for x in (end,cutoff,decision)) or not decision<end<=cutoff:
            raise ValueError('pattern_clock_invalid')
        if pattern.get('symbol')!=symbol or pattern.get('side')!=side:
            raise ValueError('pattern_owner_invalid')
        if not 12<=len(causal_bars)<=256:raise ValueError('bounded_prefix_required')
        bars=sorted(causal_bars,key=lambda b:b['close_time']);times=[b['close_time'] for b in bars]
        if len(set(times))!=len(times) or times[-1]!=end:
            raise ValueError('signal_prefix_identity_invalid')
        if set(times).intersection(conflicting_close_times):raise ValueError('prefix_price_conflict')
        if any(type(b.get('received_at_ms')) is not int or not b['close_time']<b['received_at_ms']<=cutoff
               or b.get('closed') is False for b in bars):raise ValueError('late_or_unclosed_prefix')
        if any(right-left!=FIVE for left,right in zip(times,times[1:])):
            raise ValueError('prefix_gap')
        reference=Decimal(str(pattern['signal_reference']))
        if not reference.is_finite() or reference<=0 or reference!=Decimal(str(bars[-1]['close'])):
            raise ValueError('signal_reference_price_mismatch')
        base=[b for b in bars if decision-11*FIVE<=b['close_time']<=decision]
        displacement=measure_displacement(side=side,entry=pattern['signal_reference'],
            frozen_level=pattern['frozen_breakout_level'],base_bars=base,
            base_close_time=decision,signal_close_time=end,as_of_ms=cutoff)
        state=hierarchy.create(symbol)
        for bar in bars:state=hierarchy.advance(state,bar,as_of_ms=cutoff)
        observed=hierarchy.evidence(state,side)
        parent=observed['parent'];child=observed['child']
        phase=('FAILED_PARENT' if parent['status']=='FAILED_ORIGIN' else
               'FAILED_CHILD' if child and child['failed_at'] is not None else
               'FIRST_OBSERVED_CHILD_CROSS' if child and child['first_cross']==end else
               'CONTINUING_OBSERVED_CHILD' if child else
               'FIRST_OBSERVED_PARENT_CROSS' if parent.get('leg') and parent['leg']['first_cross']==end else
               'CONTINUING_OBSERVED_PARENT' if parent.get('leg') else 'NO_OBSERVED_PRICE_OWNER')
        return dict(out,quality='CAUSAL_PREFIX_OBSERVED',displacement=displacement,
                    hierarchy=observed,phase=phase,prefix_first_close=times[0],prefix_bars=len(bars),
                    identity_relation='NATIVE_HOURLY_LEVEL_AND_TWO_TURN_PRICE_OWNER_NOT_ASSUMED_EQUAL',
                    native_first_cross=pattern.get('first_breakout_close_time'))
    except (ValueError,KeyError,TypeError,IndexError,InvalidOperation) as exc:
        return dict(out,quality='UNAVAILABLE',reason=str(exc))

"""Inert, causal level-role hypothesis. Never imported by a live worker."""
import math
from .barrier_inventory_v2 import build_inventory, compare_room, HOUR

CONTRACT_ID='CPCSuccessorBarrierRelevanceHypothesisV2.1.0'

def classify_roles(bars, archived_inventory, *, side, context_time):
    """Require exact frozen inventory parity before using any reconstructed bar.

    A return across a level is not by itself evidence of a fresh rejection.
    Rejection requires a strictly later touching candle closing away from the
    level with a counter-directional body. This is a hypothesis, not an edge.
    """
    rebuilt=build_inventory(bars,context_time,side)
    if rebuilt!=archived_inventory:raise ValueError('frozen_inventory_reconstruction_mismatch')
    visible=sorted([r for r in bars if r['close_time']<=context_time],key=lambda r:r['close_time'])[-720:]
    sign=1 if side=='long' else -1
    result=[]
    for level in rebuilt:
        price=level['price'];later=[r for r in visible if r['close_time']>level['confirmed_at_ms']]
        breaches=[i for i,r in enumerate(later) if sign*(float(r['close'])-price)>0]
        returned=rejected=None
        if not breaches:role='UNBROKEN_OPPOSING_LEVEL'
        elif sign*(float(visible[-1]['close'])-price)>0:role='FLIPPED_BEHIND_CONTEXT'
        else:
            tail=later[breaches[-1]+1:]
            returned=tail[0]['close_time']
            rejected=next((r['close_time'] for r in tail[1:]
                if float(r['low'])<=price<=float(r['high'])
                and sign*(float(r['close'])-price)<0
                and sign*(float(r['close'])-float(r['open']))<0),None)
            role='REACTIVATED_OPPOSING_LEVEL' if rejected is not None else 'RETURNED_UNTESTED_LEVEL'
        result.append(dict(level,role_hypothesis=role,last_return_at_ms=returned,
            last_return_rejection_confirmed_at_ms=rejected,
            role_contract=CONTRACT_ID,role_is_economically_validated=False))
    return result

def compare_relevance(roles, *, side, reference, risk_distance, context_time, as_of_ms, minimum_room_r):
    original=[{k:v for k,v in r.items() if k not in (
        'role_hypothesis','last_return_at_ms','last_return_rejection_confirmed_at_ms',
        'role_contract','role_is_economically_validated')} for r in roles]
    # Reuse strict identity/future/lifecycle validation; never mutate this baseline.
    baseline=compare_room(original,side=side,reference=reference,risk_distance=risk_distance,
        context_time=context_time,as_of_ms=as_of_ms,minimum_room_r=minimum_room_r)['ALL_CONFIRMED_LEGACY']
    sign=1 if side=='long' else -1
    ahead=[];excluded=[]
    for row in roles:
        if row['role_contract']!=CONTRACT_ID:raise ValueError('role_contract_mismatch')
        if row['role_hypothesis'] not in ('UNBROKEN_OPPOSING_LEVEL','REACTIVATED_OPPOSING_LEVEL',
            'RETURNED_UNTESTED_LEVEL','FLIPPED_BEHIND_CONTEXT'):raise ValueError('role_invalid')
        for key in ('last_return_at_ms','last_return_rejection_confirmed_at_ms'):
            if row[key] is not None and not row['confirmed_at_ms']<row[key]<=context_time:
                raise ValueError('role_confirmation_future_or_invalid')
        if row['last_return_rejection_confirmed_at_ms'] is not None and (
            row['last_return_at_ms'] is None or row['last_return_rejection_confirmed_at_ms']<=row['last_return_at_ms']):
            raise ValueError('rejection_must_follow_return')
        if sign*(row['price']-reference)<=0:continue
        if row['role_hypothesis']=='RETURNED_UNTESTED_LEVEL':excluded.append(row)
        else:
            # A level beyond context price but ahead of a later 5m entry implies
            # an intrahour return. Do not pretend its role stayed flipped.
            ahead.append(dict(row,selection_role='POST_CONTEXT_RETURN_UNRESOLVED_KEEP'
                if row['role_hypothesis']=='FLIPPED_BEHIND_CONTEXT' else row['role_hypothesis']))
    nearest=min(ahead,key=lambda r:abs(r['price']-reference)) if ahead else None
    room=sign*(nearest['price']-reference)/risk_distance if nearest else None
    if room is not None and not math.isfinite(room):raise ValueError('invalid_room')
    return dict(contract_id=CONTRACT_ID,ALL_CONFIRMED_LEGACY=baseline,
        RETURN_REJECTION_HYPOTHESIS=dict(nearest_barrier=nearest,remaining_target_space_r=room,
            geometry_state='ROOM_BOUND_PASSED' if room is not None and room>=minimum_room_r else 'WAIT_GEOMETRY'),
        excluded_untested_levels=len(excluded),excluded_nearest=min(excluded,key=lambda r:abs(r['price']-reference)) if excluded else None,
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,economic_validation=False)

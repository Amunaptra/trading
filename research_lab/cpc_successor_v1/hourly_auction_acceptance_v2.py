"""Cold reference ownership revision, not a profitability or execution claim.

A new complete converging/balanced interval strictly outside an escaped owner,
whose entire four-turn ancestry starts after that escape, replaces the old
reference. No clock expiry, outcome, return, target or stop selects replacement.
"""
from dataclasses import replace
from . import hourly_auction_observer_v1 as original

VERSION = 'SuccessorExteriorBalanceReferenceOwnershipV2-research'
create = original.create


def exterior_replacement(old, new):
    if old is None or old.escaped_at is None or old.returned_at is not None:
        return False
    if new.turns[0].pivot_at <= old.escaped_at:
        return False
    return (new.lower > old.upper if old.escape_side == 'up' else
            new.upper < old.lower if old.escape_side == 'down' else False)


def advance(state, raw, *, as_of_ms):
    # Original owner has first priority for a same-close return. Candidate
    # formation and all original stop/center/return arithmetic are unchanged.
    result = original.advance(state, raw, as_of_ms=as_of_ms)
    suppressed = [e for e in result.events if e.get('disposition') == 'SUPPRESSED_ESCAPED_OWNER']
    if not suppressed:
        return result
    if len(suppressed) != 1 or result.observation is not None:
        raise ValueError('single_unreturned_escaped_owner_required')
    sealed, evidence = original.candidate(result.state, result.state.recent[-1].close_time)
    old = result.state.active
    if sealed is None or evidence['range_identity'] != suppressed[0]['range_identity']:
        raise ValueError('confirmed_candidate_identity')
    if not exterior_replacement(old, sealed):
        return result
    terminal = dict(kind='EXTERIOR_BALANCE_REPLACED_ESCAPED_REFERENCE',
        range_identity=old.identity, replacement=sealed.identity,
        at=sealed.formed_at, escaped_at=old.escaped_at,
        escape_side=old.escape_side, new_first_pivot_at=sealed.turns[0].pivot_at,
        old_upper=old.upper, old_lower=old.lower, new_upper=sealed.upper, new_lower=sealed.lower,
        observed_rule='FOUR_POST_ESCAPE_TURNS_IN_STRICTLY_EXTERIOR_CONFIRMED_BALANCE',
        economic_acceptance_proved=False, runtime_authority='NONE', execution_authority='NONE')
    events = []
    for event in result.events:
        if event is suppressed[0]:
            events.extend([terminal, dict(evidence, disposition='OWNED_VALID_BIRTH',
                                        replaces_exterior_reference=old.identity)])
        else:
            events.append(event)
    return original.Transition(replace(result.state, active=sealed), tuple(events), None)

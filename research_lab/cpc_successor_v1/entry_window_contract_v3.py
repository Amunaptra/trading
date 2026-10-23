"""Cold source-contract migration, not a replacement economic entry policy.

Reuse V2 geometry exactly. Rename its stop-scaled fraction and attach independent
pre-trigger displacement; never infer freshness or promote execution authority.
No live caller. V2 consumers cannot consume this new schema accidentally.
"""
from typing import Any, Mapping, Sequence
from decimal import Decimal, InvalidOperation

from .entry_displacement_v3 import measure_displacement, FIVE
from .entry_window_v2 import build_entry_window as build_legacy_window

VERSION = 'CPCSuccessorIndependentEntryContractV3.1.0'


def reference_coverage(window, prior_windows, as_of_ms):
    """Retain causal earlier frozen bounds; no clock expiry or admission rule.

    References are source-owned boundaries, NOT economically validated S/R.
    Even supplied history is partial: other market obstacles are not excluded.
    """
    out=dict(runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False,coverage_complete=False,admission_rule_changed=False)
    if not window.get('pattern_observed'):
        return dict(out,quality='NOT_APPLICABLE',reason='no_current_pattern')
    if prior_windows is None:
        return dict(out,quality='UNAVAILABLE',reason='prior_frozen_references_not_supplied')
    try:
        if not isinstance(prior_windows,(list,tuple)) or len(prior_windows)>720:raise ValueError('reference_bound')
        if (window.get('schema_version')!='CPCSuccessorEntryWindowV2' or window.get('side') not in ('long','short')
                or type(as_of_ms)is not int or type(window.get('decision_time'))is not int
                or not window['decision_time']<=window['signal_close_time']<=as_of_ms):raise ValueError('current_reference_identity')
        def price(value):
            if isinstance(value,bool):raise ValueError('boolean_price')
            number=Decimal(str(value))
            if not number.is_finite() or number<=0:raise ValueError('invalid_price')
            return number
        side=window['side'];sign=Decimal(1 if side=='long' else -1)
        entry=price(window['signal_reference']);risk=sign*(entry-price(window['stop_price']))
        if risk<=0:raise ValueError('risk_invalid')
        references={};contexts={}
        for prior in prior_windows:
            if (prior.get('schema_version')!='CPCSuccessorEntryWindowV2'
                    or prior.get('symbol')!=window['symbol'] or prior.get('side')!=side
                    or prior.get('runtime_authority')!='NONE' or prior.get('execution_authority')!='NONE'
                    or prior.get('eligible_for_execution') is not False):raise ValueError('reference_source_identity')
            context=prior['decision_time'];observed=prior['as_of_ms']
            if (type(context)is not int or type(observed)is not int or context<0 or (context+1)%3600000
                    or not context<window['decision_time'] or not context<=observed<=as_of_ms
                    or prior.get('base_close_time')!=context):raise ValueError('reference_clock')
            level=price(prior['frozen_breakout_level']);key=(context,level)
            if context in contexts and contexts[context]!=level:raise ValueError('prior_context_price_conflict')
            contexts[context]=level
            references[key]=dict(kind='PRIOR_FROZEN_BASE_BOUNDARY_NOT_CONFIRMED_PIVOT',
                context_close=context,price=str(level),observed_at_ms=observed)
        ahead=[dict(r,distance_r=str(sign*(price(r['price'])-entry)/risk))
            for r in references.values() if sign*(price(r['price'])-entry)>0]
        pivot=window.get('barrier_price')
        if pivot is not None and sign*(price(pivot)-entry)>0:
            ahead.append(dict(kind='LEGACY_CONFIRMED_PIVOT',price=str(price(pivot)),
                distance_r=str(sign*(price(pivot)-entry)/risk)))
        nearest=min(ahead,key=lambda r:Decimal(r['distance_r'])) if ahead else None
        return dict(out,quality='OBSERVED_PARTIAL',supplied_distinct_prior_references=len(references),
            known_ahead_references=ahead,nearest_known_ahead_reference=nearest,
            known_reference_distance_r=nearest['distance_r'] if nearest else None,
            no_prior_reference_retired_by_context_clock=True)
    except (ValueError,KeyError,TypeError,InvalidOperation) as exc:
        return dict(out,quality='UNAVAILABLE',reason=str(exc))


def build_entry_contract(*, structure: Mapping[str, Any],
                         closed_5m_bars: Sequence[Mapping[str, Any]],
                         barriers: Sequence[Mapping[str, Any]],
                         policy: Mapping[str, Any], as_of_ms: int,
                         prior_windows=None) -> dict[str, Any]:
    """Preserve legacy default decisions; correction changes measurement semantics.

    Nondefault stop/extension settings are deliberately not silently migrated.
    Missing receipts leave displacement UNAVAILABLE, not a new admission veto.
    """
    metadata = dict(schema_version='CPCSuccessorEntryContractV3', version=VERSION,
        runtime_authority='NONE', execution_authority='NONE',
        eligible_for_execution=False, economic_validation=False,
        policy_replacement=False, impulse_freshness='NOT_IDENTIFIED',
        measurement_role='INDEPENDENT_DISPLACEMENT_NOT_ECONOMIC_ADMISSION',
        legacy_trigger_basis='PRIOR_WALLCLOCK_HOUR_12X5M_RANGE',
        price_owned_entry_policy_installed=False,
        migration_scope='DEFAULT_BASE12_STOP3_EXTENSION1_ONLY')
    if (policy.get('base_bars') != 12 or policy.get('stop_structure_bars') != 3
            or policy.get('max_entry_extension_r') != 1
            or any(isinstance(policy.get(k), bool) for k in
                   ('base_bars', 'stop_structure_bars', 'max_entry_extension_r'))):
        return dict(metadata, status='UNAVAILABLE',
                    reason_codes=['nondefault_contract_requires_separate_migration'])
    legacy = build_legacy_window(structure=structure, closed_5m_bars=closed_5m_bars,
                                barriers=barriers, policy=policy, as_of_ms=as_of_ms)
    result = dict(legacy, **metadata)
    result['geometry_source_version'] = legacy['version']
    result['confirmed_pivot_distance_r']=result.pop('remaining_target_space_r',None)
    result['room_claim']='CONFIRMED_PIVOT_DISTANCE_IS_NOT_COMPLETE_TARGET_PATH'
    result['reference_coverage']=reference_coverage(legacy,prior_windows,as_of_ms)
    fraction = result.pop('entry_extension_r', None)
    result['stop_geometry_fraction'] = fraction
    result['stop_geometry_fraction_role'] = 'DISPLACEMENT_DIVIDED_BY_PLANNED_LOSS_DISTANCE'
    result['legacy_extension_ceiling_role'] = 'NONDISCRIMINATING_DEFAULT_NOT_FRESHNESS_PROOF'
    result['independent_displacement'] = dict(quality='NOT_APPLICABLE',
                                             reason='no_current_pattern')
    if legacy.get('pattern_observed'):
        decision = legacy['decision_time']
        signals = [b for b in closed_5m_bars
                   if b['close_time'] == legacy['signal_close_time']]
        receipt = signals[0].get('received_at_ms') if len(signals) == 1 else None
        if (type(receipt) is not int
                or not legacy['signal_close_time'] < receipt <= as_of_ms
                or signals[0].get('closed') is False):
            result['independent_displacement'] = dict(quality='UNAVAILABLE',
                reason='signal_receipt_unavailable_or_not_closed')
            return result
        base = sorted((b for b in closed_5m_bars
                       if decision - 11 * FIVE <= b['close_time'] <= decision),
                      key=lambda b: b['close_time'])
        result['independent_displacement'] = measure_displacement(
            side=legacy['side'], entry=legacy['signal_reference'],
            frozen_level=legacy['frozen_breakout_level'], base_bars=base,
            base_close_time=decision, signal_close_time=legacy['signal_close_time'],
            as_of_ms=as_of_ms)
    return result

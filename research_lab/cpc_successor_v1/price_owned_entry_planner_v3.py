"""Explicit COLD price-owned policy, not legacy parity or a profitable strategy.

Birth, physical reference cross and single-bar reference rejection are distinct.
No hour refresh creates a birth; no age/peak-recross cutoff. All outputs have NO
execution authority. Existing market/fee/liquidity join is still required.
"""
from decimal import Decimal as D
from .price_hierarchy_owner_v3 import VERSION as OWNER_VERSION
from .price_hierarchy_owner_v3 import digest

POLICY_SCHEMA='SuccessorPriceOwnedEntryResearchPolicyV3'
VERSION='SuccessorPriceOwnedEntryPlannerV3.2-research'


def stop_evidence(recent, active, side, basis):
    """Financial invalidation is explicit; setup identity does not select it.

    The three-bar envelope is the existing strategy convention, not a claim
    that this stop is optimal. Owner-origin remains an explicit research arm.
    """
    if basis=='ACTIVE_CHILD_OR_PARENT_CONFIRMED_PRICE_ORIGIN':
        if active is None:raise ValueError('confirmed_owner_origin_not_available')
        return dict(basis=basis,price=str(active.origin.price),
            confirmed_at_ms=active.origin.confirmed_at,owner_identity=active.identity)
    if basis=='CURRENT_CLOSED_3X5M_ENVELOPE':
        rows=recent[-3:]
        if len(rows)!=3 or any(b.close_time-a.close_time!=300000 for a,b in zip(rows,rows[1:])):
            raise ValueError('three_bar_stop_history_missing')
        values=[D(str(r.low if side=='long' else r.high)) for r in rows]
        return dict(basis=basis,price=str(min(values) if side=='long' else max(values)),
            confirmed_at_ms=rows[-1].close_time,source_closes=[r.close_time for r in rows])
    raise ValueError('financial_invalidation_basis_unbound')

def plan(store,*,symbol,side,as_of_ms,policy,confirmed_barriers=()):
    out=dict(schema_version=VERSION,symbol=symbol,side=side,runtime_authority='NONE',execution_authority='NONE',
        eligible_for_execution=False,economic_validation=False,policy_replacement=True,
        market_quality_status='BOOK_FEES_LIQUIDITY_NOT_JOINED',history_before_owner_prefix_unknown=True,
        intrabar_order_proved=False)
    try:
        if (policy.get('schema_version')!=POLICY_SCHEMA or policy.get('price_owner_contract')!=OWNER_VERSION
                or policy.get('runtime_authority')!='NONE' or policy.get('execution_authority')!='NONE'
                or policy.get('eligible_for_execution') is not False
                or not isinstance(policy.get('policy_id'),str) or not policy['policy_id']
                or policy.get('stop_basis') not in ('ACTIVE_CHILD_OR_PARENT_CONFIRMED_PRICE_ORIGIN','CURRENT_CLOSED_3X5M_ENVELOPE')
                or policy.get('target_reference_scope')!='OBSERVED_FROZEN_1H_RANGES_AND_CONFIRMED_CONTEXT_PIVOTS'
                or policy.get('retest_definition')!='SINGLE_BAR_TOUCH_AND_DIRECTIONAL_CLOSE_NOT_CLOSED_CORRECTION_PROOF'):
            raise ValueError('price_owned_policy_unbound')
        owner_role=policy.get('price_owner_role','MANDATORY_ACTIVE_PARENT')
        range_role=policy.get('frozen_range_role','TRIGGER_AND_TARGET_CONSTRAINT')
        if owner_role not in ('MANDATORY_ACTIVE_PARENT','CONTEXT_NOT_MANDATORY_ENTRY_PERMISSION') or range_role not in (
                'TRIGGER_AND_TARGET_CONSTRAINT','TRIGGER_AND_CONTEXT_NOT_TARGET_VETO'):
            raise ValueError('declared_reference_roles_invalid')
        if side not in ('long','short') or type(as_of_ms)is not int:raise ValueError('price_entry_identity')
        target_r=D(str(policy['gross_target_r']));minimum=D(str(policy['min_known_reference_distance_r']))
        if not target_r.is_finite() or not minimum.is_finite() or target_r<=0 or minimum<target_r:
            raise ValueError('declared_geometry_policy_invalid')
        state=store.load(symbol,as_of_ms=as_of_ms);recent=state.price.parent.recent
        if len(recent)<2:return dict(out,status='WAIT_PRICE_HISTORY')
        current,previous=recent[-1],recent[-2]
        if store.forward_close(symbol)!=current.close_time:
            return dict(out,status='WAIT_FORWARD_PRICE_EVENT',reason='warm_history_is_not_a_new_entry')
        if type(policy.get('original_close_deadline_ms'))is not int or policy['original_close_deadline_ms']!=15000:raise ValueError('original_source_deadline_unbound')
        if as_of_ms>=current.close_time+15000:return dict(out,status='STALE_ORIGINAL_PRICE_EVENT',original_close_time=current.close_time)
        if current.close_time!=((as_of_ms+1)//300000)*300000-1:raise ValueError('current_closed_price_required')
        parent=getattr(state.price.parent,side);child=getattr(state.price,side+'_child')
        parent_active=parent is not None and parent.failed_at is None
        if not parent_active and owner_role=='MANDATORY_ACTIVE_PARENT':return dict(out,status='WAIT_ACTIVE_PRICE_STRUCTURE')
        active=(child if child is not None and child.failed_at is None else parent) if parent_active else None
        if active is None and policy['stop_basis']=='ACTIVE_CHILD_OR_PARENT_CONFIRMED_PRICE_ORIGIN':
            return dict(out,status='WAIT_KNOWN_GEOMETRY',reason='confirmed_owner_origin_not_available')
        financial_stop=stop_evidence(recent,active,side,policy['stop_basis'])
        sign=D(1 if side=='long' else -1);entry=D(str(current.close));stop=D(financial_stop['price'])
        risk=sign*(entry-stop)
        references=store.nearby_references(symbol,side,entry,context_close=state.context_close,as_of_ms=as_of_ms)
        structural=[dict(kind='OWNED_PRICE_BOUNDARY',price=str(active.boundary.price),observed_at_ms=active.boundary.confirmed_at)] if active else []
        triggers=[]
        if active is not None and active.first_cross==current.close_time:
            triggers.append(dict(route='PRICE_CHILD_BIRTH' if active is child else 'PRICE_PARENT_BIRTH',
                reference=structural[0],fresh_owner_birth=True))
        for ref in references+structural:
            if ref['observed_at_ms']>as_of_ms:raise ValueError('future_owned_reference')
            level=D(ref['price']);before=sign*(D(str(previous.close))-level);after=sign*(entry-level)
            if after<=0:continue
            if before<=0:
                triggers.append(dict(route='PHYSICAL_KNOWN_REFERENCE_CLOSE_CROSS',reference=ref,fresh_owner_birth=False))
            elif (D(str(current.low))<=level if side=='long' else D(str(current.high))>=level) and sign*(entry-D(str(current.open)))>0:
                triggers.append(dict(route='ACTIVE_REFERENCE_SINGLE_BAR_REJECTION',reference=ref,fresh_owner_birth=False,
                    separate_closed_correction_proved=False))
        identity=active.identity if active else digest(dict(symbol=symbol,side=side,price_event_close=current.close_time))
        out.update(owner_id=identity,price_owner_role=owner_role,active_structural_owner=active is not None,
            owner_id_kind='STRUCTURAL_PRICE_OWNER' if active else 'ORIGINAL_CLOSED_PRICE_EVENT',
            parent_id=parent.identity if parent else None,original_owner_first_cross=active.first_cross if active else None,
            original_close_time=current.close_time,entry_reference=str(entry),stop_price=str(stop),
            risk_distance=str(risk),target_price=str(entry+sign*target_r*risk),price_revision=state.price_revision,
            financial_stop_evidence=financial_stop)
        out['original_expires_at_ms']=current.close_time+15000
        out['policy_sha256']=digest(policy)
        out['proposal_id']=digest(dict(version=VERSION,policy=out['policy_sha256'],symbol=symbol,side=side,owner=identity,close=current.close_time))
        if not triggers:return dict(out,status='WAIT_PRICE_TRIGGER',reason='context_refresh_is_not_price_entry')
        if risk<=0:
            return dict(out,status='WAIT_KNOWN_GEOMETRY',reason='non_positive_strategy_stop_distance',
                trigger_evidence=triggers)
        ahead=[dict(r,distance_r=str(sign*(D(r['price'])-entry)/risk)) for r in references if sign*(D(r['price'])-entry)>0]
        out['known_ahead_range_context']=ahead
        out['frozen_range_role']=range_role
        if range_role=='TRIGGER_AND_CONTEXT_NOT_TARGET_VETO':ahead=[]
        if len(confirmed_barriers)>720:raise ValueError('barrier_resource_bound')
        for ref in confirmed_barriers:
            if (type(ref['confirmed_at_ms'])is not int or ref['confirmed_at_ms']>as_of_ms
                    or (ref['confirmed_at_ms']+1)%3600000 or ref.get('timeframe','1h')!='1h'):
                raise ValueError('future_or_wrong_context_barrier')
            price=D(str(ref['price']))
            if not price.is_finite() or price<=0:raise ValueError('barrier_price')
            if sign*(price-entry)>0:ahead.append(dict(kind='CONFIRMED_CONTEXT_PIVOT',price=str(price),distance_r=str(sign*(price-entry)/risk)))
        # Local 5m turns own triggers/invalidations. Do not quietly turn every
        # local pivot into a new veto on the declared context-target horizon.
        out['local_price_turn_evidence']=[dict(kind=t.kind,price=str(t.price),confirmed_at=t.confirmed_at)
            for t in state.price.parent.turns]
        nearest=min(ahead,key=lambda r:D(r['distance_r'])) if ahead else None
        out.update(trigger_evidence=triggers,nearest_known_ahead_reference=nearest,reference_coverage_complete=False,
            known_reference_distance_r=nearest['distance_r'] if nearest else None)
        if nearest is None:return dict(out,status='WAIT_KNOWN_GEOMETRY',reason='no_known_target_reference_distance')
        if D(nearest['distance_r'])<minimum:return dict(out,status='WAIT_KNOWN_GEOMETRY',reason='known_reference_before_declared_target_path')
        return dict(out,status='PRICE_OWNED_GEOMETRY_PROPOSAL_NOT_MARKET_ADMITTED')
    except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
        return dict(out,status='UNAVAILABLE',reason=str(exc))

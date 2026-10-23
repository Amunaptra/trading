"""Immutable successor signal geometry, without risk allocation or V4 authority.

Consumes a FULL current-close join, not the lossy UI snapshot. No IO. Drafts
cannot enter the old CPC registry and never renew the original close deadline.
"""
from __future__ import annotations

import hashlib
import json
from decimal import Decimal, InvalidOperation
from .coverage_survivor63_contract import validate_survivor63
from .full_universe_contract_v2 import FULL_SCHEMA, validate_full_universe

ENGINE = 'cpc_successor_entry_v2'
SCHEMA = 'CPCSuccessorSignalPlanDraftV2'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                    separators=(',', ':')).encode()).hexdigest()


def decimal(value, field, *, positive=True):
    if type(value) not in (str, int, float, Decimal):
        raise ValueError(field+'_invalid')
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(field+'_invalid') from None
    if not number.is_finite() or (positive and number <= 0):
        raise ValueError(field+'_invalid')
    return number


def clock(value):
    if type(value) is not int or value <= 0:
        raise ValueError('plan_clock_invalid')
    return value


def no_authority(value):
    if (not isinstance(value, dict) or value.get('runtime_authority') != 'NONE'
            or value.get('execution_authority') != 'NONE'
            or value.get('eligible_for_execution') is not False):
        raise ValueError('observation_authority_invalid')


def candidate_identity(symbol, side, close):
    # Evidence/generation/prepare time must not create a second order identity
    # for the same engine + symbol + side + original close after restart.
    return digest([ENGINE, symbol, side, close])


def validate_signal_plan(draft, *, now_ms=None):
    try:
        no_authority(draft)
        if (draft.get('schema_version') != SCHEMA or draft.get('engine') != ENGINE
                or draft.get('timeframe') != '5m' or draft.get('economic_validation') is not False
                or draft.get('orders_enabled') is not False or draft.get('executable') is not False):
            raise ValueError('successor_plan_identity_invalid')
        body = {k:v for k,v in draft.items() if k != 'plan_hash'}
        if draft.get('plan_hash') != digest(body):
            raise ValueError('successor_plan_hash_mismatch')
        close, prepared = clock(draft['close_time']), clock(draft['prepared_at_ms'])
        until = clock(draft['expires_at_ms'])
        if close % 300000 != 299999 or not close < prepared < until or until != close+15000:
            raise ValueError('original_close_deadline_invalid')
        symbol = draft['symbol']
        if not isinstance(symbol, str) or not symbol.isalnum() or symbol != symbol.upper() or not symbol.endswith('USDT'):
            raise ValueError('plan_symbol_invalid')
        if draft.get('side') not in ('long', 'short'):
            raise ValueError('plan_side_invalid')
        if draft.get('candidate_id') != candidate_identity(symbol, draft['side'], close):
            raise ValueError('candidate_identity_invalid')
        e, s, t = [decimal(draft[k], k) for k in ('entry_reference', 'stop_price', 'target_price')]
        if not (s < e < t if draft['side'] == 'long' else t < e < s):
            raise ValueError('fixed_geometry_invalid')
        for field in ('join_evidence_id', 'source_evidence_id', 'membership_sha256', 'entry_policy_sha256'):
            value = draft[field]
            if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
                raise ValueError(field+'_invalid')
        if now_ms is not None and not prepared <= clock(now_ms) < until:
            raise ValueError('original_close_expired_or_future')
        return []
    except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
        return [str(exc)]


def prepare_signal_plan(*, joined, membership, policy, now_ms):
    """Copy observed fixed geometry; no portfolio sizing or permission promotion."""
    try:
        now = clock(now_ms)
        no_authority(joined); no_authority(membership); no_authority(policy)
        if (joined.get('schema_version') != 'CPCSuccessorEntryMarketJoinV2'
                or joined.get('status') != 'ENTRY_MARKET_WINDOW_OBSERVED'
                or joined.get('economic_validation') is not False):
            raise ValueError('market_window_not_observed')
        if joined.get('evidence_id') != digest({k:v for k,v in joined.items() if k != 'evidence_id'}):
            raise ValueError('full_join_evidence_required')
        manifest_body = {k:v for k,v in membership.items() if k != 'membership_sha256'}
        manifest_hash = hashlib.sha256(json.dumps(manifest_body, sort_keys=True).encode()).hexdigest()
        full = membership.get('schema_version') == FULL_SCHEMA
        if full:
            validate_full_universe(membership)
        elif len(membership.get('symbols', [])) == 63:
            validate_survivor63(membership)
        if (not full and (membership.get('schema_version') != 'CPCSuccessorCoverageMembershipV2'
                or membership.get('orders_enabled') is not False
                or membership.get('membership_sha256') != manifest_hash
                or len(membership.get('symbols', [])) not in (32, 63, 64)
                or len(set(membership['symbols'])) != len(membership['symbols'])
                or (len(membership['symbols']) == 64 and membership.get('selection') !=
                    'RETAIN_DEPLOYED32_PLUS32_HISTORY_DEMO_ELIGIBLE_LEXICAL_QUANTILES'))):
            raise ValueError('coverage_membership_invalid')
        if policy.get('schema_version') != 'CPCSuccessorEntryWindowPolicyV2':
            raise ValueError('entry_policy_invalid')
        symbol, side = joined['symbol'], joined['side']
        if symbol not in membership['symbols']:
            raise ValueError('outside_approved_coverage')
        source, entry, cost, geometry = [joined[k] for k in ('source', 'entry', 'cost', 'current_geometry')]
        no_authority(source); no_authority(entry); no_authority(cost)
        if any(x.get('symbol') != symbol or x.get('side') != side for x in (entry, cost)):
            raise ValueError('joined_symbol_side_mismatch')
        if source.get('symbol') != symbol or source.get('market_environment') != 'binance_usdm_public':
            raise ValueError('public_source_required')
        close = clock(source['latest_close_time'])
        joined_at = clock(joined['as_of_ms'])
        if (not close < joined_at <= now < close+15000
                or ((clock(entry['as_of_ms'])+1)//300000)*300000-1 != close
                or entry['decision_time'] != (close//3600000)*3600000-1):
            raise ValueError('original_close_expired_or_mismatched')
        if geometry['stop_price'] != entry['stop_price'] or geometry['target_price'] != entry['target_price']:
            raise ValueError('original_stop_target_changed')
        if (decimal(cost['estimated_cost_r'], 'cost', positive=False) > decimal(policy['max_cost_r'], 'cost_ceiling')
                or decimal(cost['cost_adjusted_target_r'], 'net_target', positive=False) < decimal(policy['min_net_target_r'], 'net_floor')):
            raise ValueError('observed_cost_not_within_existing_policy')
        draft = dict(schema_version=SCHEMA, engine=ENGINE, timeframe='5m', context_timeframes=['1h', '4h'],
            runtime_authority='NONE', execution_authority='NONE', eligible_for_execution=False,
            executable=False, orders_enabled=False, economic_validation=False,
            symbol=symbol, side=side, close_time=close, prepared_at_ms=joined_at,
            candidate_id=candidate_identity(symbol, side, close),
            expires_at_ms=close+15000, join_evidence_id=joined['evidence_id'],
            source_evidence_id=source['source_evidence_id'], membership_sha256=manifest_hash,
            entry_policy_sha256=hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest(),
            entry_reference=str(decimal(geometry['entry_vwap'], 'entry')),
            stop_price=str(decimal(geometry['stop_price'], 'stop')),
            target_price=str(decimal(geometry['target_price'], 'target')),
            frozen_breakout_level=str(decimal(entry['frozen_breakout_level'], 'breakout')),
            estimated_public_cost_r=str(decimal(cost['estimated_cost_r'], 'cost', positive=False)),
            estimated_public_net_target_r=str(decimal(cost['cost_adjusted_target_r'], 'net_target', positive=False)),
            target_mode='FIXED_PRICE_NOT_RECOMPUTED_FROM_FILL', risk_allocation='UNBOUND')
        draft['plan_hash'] = digest(draft)
        errors = validate_signal_plan(draft, now_ms=now)
        if errors: raise ValueError(errors[0])
        return dict(status='SIGNAL_PLAN_DRAFT_READY', executable=False, plan=draft)
    except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
        return dict(status='REJECTED', executable=False, reason=str(exc), plan=None)

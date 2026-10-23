"""Inert closed-5m entry-window prototype; 1h/4h regime is context, not a gate.

This is NOT imported by capture, the V1 evaluator, the hourly sweep or V4.
It does not supply missing book/fee evidence or assert economic success.
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from .barrier_inventory_v2 import build_inventory

FIVE_MINUTES = 300_000
VERSION = 'CPCSuccessorClosed5mEntryWindowV2.1.0'


def _number(value):
    if isinstance(value, bool):
        raise ValueError('boolean_measurement')
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('nonfinite_measurement')
    return result


def confirmed_barriers(closed_1h_bars, decision_time, side):
    """Same pivot geometry, now retaining closed-cross/role/age provenance."""
    return build_inventory(closed_1h_bars, decision_time, side)


def build_entry_window(*, structure: Mapping[str, Any], closed_5m_bars: Sequence[Mapping[str, Any]],
                       barriers: Sequence[Mapping[str, Any]], policy: Mapping[str, Any],
                       as_of_ms: int) -> dict[str, Any]:
    result = {'schema_version': 'CPCSuccessorEntryWindowV2', 'version': VERSION,
              'runtime_authority': 'NONE', 'execution_authority': 'NONE',
              'eligible_for_execution': False, 'policy_id': policy.get('policy_id'),
              'regime_role': 'CONTEXT_ONLY_NOT_HARD_REJECTION',
              'clock_basis': 'CLOSED_BAR_REPLAY_NOT_CONTEMPORANEOUS_RECEIPT_PROOF',
              'regime_context': structure.get('regime'), 'symbol': structure.get('symbol'),
              'side': structure.get('side'), 'decision_time': structure.get('decision_time'),
              'as_of_ms': as_of_ms}
    try:
        if policy.get('schema_version') != 'CPCSuccessorEntryWindowPolicyV2':
            raise ValueError('policy_schema_invalid')
        if any(r.get('runtime_authority') != 'NONE' or r.get('execution_authority') != 'NONE'
               for r in (structure, policy)) or policy.get('eligible_for_execution') is not False:
            raise ValueError('authority_invalid')
        if structure.get('schema_version') != 'CPCSuccessorCausalStructureV1' or structure.get('status') not in (
                'EVIDENCE_READY', 'EVIDENCE_PARTIAL') or structure.get('closed_bar_only') is not True:
            raise ValueError('structure_invalid')
        side = structure['side']
        if side not in ('long', 'short'):
            raise ValueError('side_invalid')
        sign = 1 if side == 'long' else -1
        decision = int(structure['decision_time'])
        if int(structure['source_1h_close']) != decision or decision > as_of_ms:
            raise ValueError('context_clock_invalid')
        if _number(structure['liquidity_context']['quote_volume_24h']) < policy['min_quote_volume_24h']:
            raise ValueError('quote_volume_below_floor')
        base_count, limit = int(policy['base_bars']), int(policy['max_post_decision_bars'])
        stop_count = int(policy['stop_structure_bars'])
        if not (3 <= base_count <= 24 and 1 <= limit <= 12 and 1 <= stop_count <= base_count):
            raise ValueError('resource_bounds_invalid')
        latest_closed = ((as_of_ms+1)//FIVE_MINUTES)*FIVE_MINUTES-1
        if len(closed_5m_bars) > 100 or latest_closed-decision > limit*FIVE_MINUTES:
            raise ValueError('input_or_decision_age_bound')
        visible = []
        for raw in closed_5m_bars:
            if int(raw['close_time']) > as_of_ms:
                continue
            start, end = int(raw['open_time']), int(raw['close_time'])
            if start % FIVE_MINUTES or end != start+FIVE_MINUTES-1:
                raise ValueError('bar_boundary_invalid')
            r = dict(raw, open_time=start, close_time=end)
            for key in ('open', 'high', 'low', 'close'):
                r[key] = _number(raw[key])
            if min(r[k] for k in ('open', 'high', 'low', 'close')) <= 0 or (
                r['low'] > min(r['open'], r['close']) or r['high'] < max(r['open'], r['close'])):
                raise ValueError('bar_geometry_invalid')
            visible.append(r)
        visible.sort(key=lambda r: r['close_time'])
        if len({r['close_time'] for r in visible}) != len(visible):
            raise ValueError('duplicate_bar')
        base = [r for r in visible if r['close_time'] <= decision][-base_count:]
        post = [r for r in visible if decision < r['close_time'] <= decision+limit*FIVE_MINUTES]
        if len(base) != base_count or base[-1]['close_time'] != decision:
            raise ValueError('base_history_missing')
        used = base+post
        if any(right['open_time']-left['open_time'] != FIVE_MINUTES for left, right in zip(used, used[1:])):
            raise ValueError('five_minute_gap')
        latest_closed = ((as_of_ms+1)//FIVE_MINUTES)*FIVE_MINUTES-1
        if latest_closed > decision and (not post or post[-1]['close_time'] != latest_closed):
            raise ValueError('latest_closed_5m_missing')
        level = max(r['high'] for r in base) if sign > 0 else min(r['low'] for r in base)
        result['frozen_breakout_level'] = level
        result['base_close_time'] = decision
        crossed = next((i for i, r in enumerate(post) if sign*(r['close']-level) > 0), None)
        if crossed is None:
            return dict(result, status='WAIT_BREAKOUT', reason_codes=['no_closed_5m_breakout'])
        first = post[crossed]
        if any(sign*(r['close']-level) <= 0 for r in post[crossed+1:]):
            return dict(result, status='INVALIDATED', first_breakout_close_time=first['close_time'],
                        reason_codes=['closed_back_inside_frozen_base'])
        candidate = first
        route = 'CLOSED_5M_BREAKOUT'
        # Later updates never relabel an old breakout as a fresh current entry.
        # A current update must have a real closed retest/reclaim after the cross.
        if crossed != len(post)-1:
            candidates = [r for r in post[crossed+1:]
                          if (r['low'] <= level if sign > 0 else r['high'] >= level)
                          and sign*(r['close']-level) > 0
                          and sign*(r['close']-r['open']) > 0]
            if not candidates or candidates[-1]['close_time'] != post[-1]['close_time']:
                return dict(result, status='WAIT_RETEST', first_breakout_close_time=first['close_time'],
                            reason_codes=['old_breakout_not_a_current_entry'])
            candidate, route = candidates[-1], 'CLOSED_5M_RETEST_RECLAIM'
        index = used.index(candidate)
        stop_rows = used[index-stop_count+1:index+1]
        stop = min(r['low'] for r in stop_rows) if sign > 0 else max(r['high'] for r in stop_rows)
        entry = candidate['close']
        risk = sign*(entry-stop)
        if risk <= 0:
            raise ValueError('risk_distance_invalid')
        extension = sign*(entry-level)/risk
        known = []
        for barrier in barriers:
            if int(barrier['confirmed_at_ms']) > decision:
                raise ValueError('future_barrier_confirmation')
            price = _number(barrier['price'])
            if sign*(price-entry) > 0:
                known.append(barrier)
        barrier_evidence = min(known, key=lambda row: abs(_number(row['price'])-entry)) if known else None
        barrier = _number(barrier_evidence['price']) if barrier_evidence else None
        room = sign*(barrier-entry)/risk if barrier is not None else None
        result.update(route=route, pattern_observed=True, signal_close_time=candidate['close_time'],
                      first_breakout_close_time=first['close_time'], signal_reference=entry,
                      stop_price=stop, risk_distance=risk, entry_extension_r=extension,
                      barrier_price=barrier, remaining_target_space_r=room,
                      barrier_evidence=barrier_evidence,
                      barrier_role_contract='ALL_CONFIRMED_LEGACY_WITH_LIFECYCLE_PROVENANCE_NOT_VALIDATED',
                      target_price=entry+sign*policy['gross_target_r']*risk)
        reasons = []
        if extension > policy['max_entry_extension_r']:
            reasons.append('entry_extension_above_ceiling')
        if room is None:
            reasons.append('remaining_target_space_unavailable')
        elif room < policy['min_remaining_target_space_r']:
            reasons.append('insufficient_remaining_target_space')
        return dict(result, status='WAIT_GEOMETRY' if reasons else 'ENTRY_WINDOW_OBSERVED',
                    reason_codes=reasons or ['closed_5m_structure_window'],
                    market_quality_status='NOT_JOINED_BOOK_DEPTH_FEES_RECEIPTS_REQUIRED',
                    economic_validation=False)
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        return dict(result, status='UNAVAILABLE', reason_codes=[str(exc)])

"""Inert barrier provenance and two explicitly separate room hypotheses.

A previously crossed level may act as resistance/support again. The unbroken
comparison is a hypothesis, not permission to discard revisited levels live.
"""
from __future__ import annotations

import hashlib
import json
import math

HOUR = 3_600_000
VERSION = 'CPCSuccessorBarrierInventoryV2.1.0'


def _positive(value):
    if isinstance(value, bool):
        raise ValueError('boolean_price')
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError('invalid_price')
    return number


def build_inventory(closed_1h_bars, decision_time, side):
    if side not in ('long', 'short'):
        raise ValueError('invalid_side')
    if type(decision_time) is not int or decision_time % HOUR != HOUR-1:
        raise ValueError('invalid_context_boundary')
    if len(closed_1h_bars) > 2160:
        raise ValueError('history_resource_bound')
    rows = []
    for raw in closed_1h_bars:
        end = raw['close_time']
        if type(end) is not int:
            raise ValueError('invalid_bar_clock')
        if end > decision_time:
            continue
        start = raw['open_time']
        if type(start) is not int or start % HOUR or end != start+HOUR-1:
            raise ValueError('invalid_bar_boundary')
        row = {'open_time': start, 'close_time': end}
        row.update({k: _positive(raw[k]) for k in ('open', 'high', 'low', 'close')})
        if row['low'] > min(row['open'], row['close']) or row['high'] < max(row['open'], row['close']):
            raise ValueError('invalid_bar_geometry')
        rows.append(row)
    rows.sort(key=lambda r: r['close_time'])
    if len({r['close_time'] for r in rows}) != len(rows):
        raise ValueError('duplicate_hour')
    if len(rows) < 5 or rows[-1]['close_time'] != decision_time:
        raise ValueError('context_history_missing')
    if any(b['open_time']-a['open_time'] != HOUR for a,b in zip(rows, rows[1:])):
        raise ValueError('context_history_gap')
    rows = rows[-720:]
    sign, field = (1, 'high') if side == 'long' else (-1, 'low')
    inventory = []
    for i in range(2, len(rows)-2):
        price = rows[i][field]
        window = [r[field] for r in rows[i-2:i+3]]
        if price != (max(window) if sign > 0 else min(window)):
            continue
        later = rows[i+3:]
        breaches = [r for r in later if sign*(r['close']-price) > 0]
        touches = [r for r in later if r['low'] <= price <= r['high']]
        state = ('UNBROKEN_SINCE_CONFIRMATION' if not breaches else
                 'CROSSED_STILL_BEYOND' if sign*(rows[-1]['close']-price) > 0 else
                 'CROSSED_AND_RETURNED')
        identity = [VERSION, side, rows[i]['close_time'], rows[i+2]['close_time'], price]
        inventory.append({
            'barrier_id': hashlib.sha256(json.dumps(identity, separators=(',', ':')).encode()).hexdigest(),
            'side': side, 'price': price, 'pivot_close_time': rows[i]['close_time'],
            'confirmed_at_ms': rows[i+2]['close_time'], 'evaluated_at_ms': decision_time,
            'lifecycle_state': state, 'closed_breach_count': len(breaches),
            'first_closed_breach_ms': breaches[0]['close_time'] if breaches else None,
            'last_closed_breach_ms': breaches[-1]['close_time'] if breaches else None,
            'wick_touch_count': len(touches),
            'age_hours': (decision_time-rows[i]['close_time'])//HOUR,
        })
    return inventory


def compare_room(inventory, *, side, reference, risk_distance, context_time,
                 as_of_ms, minimum_room_r):
    if side not in ('long', 'short') or as_of_ms < context_time:
        raise ValueError('invalid_comparison_identity')
    entry, risk, minimum = map(_positive, (reference, risk_distance, minimum_room_r))
    sign = 1 if side == 'long' else -1
    if len(inventory) > 720:
        raise ValueError('inventory_resource_bound')
    ahead = []
    for row in inventory:
        if row['side'] != side or row['evaluated_at_ms'] != context_time:
            raise ValueError('barrier_identity_mismatch')
        if row['confirmed_at_ms'] > context_time or row['pivot_close_time'] > row['confirmed_at_ms']:
            raise ValueError('future_barrier_confirmation')
        if any(row[k] is not None and not row['confirmed_at_ms'] < row[k] <= context_time
               for k in ('first_closed_breach_ms', 'last_closed_breach_ms')):
            raise ValueError('future_or_invalid_breach')
        if row['lifecycle_state'] not in ('UNBROKEN_SINCE_CONFIRMATION', 'CROSSED_STILL_BEYOND', 'CROSSED_AND_RETURNED'):
            raise ValueError('invalid_lifecycle_state')
        if (row['closed_breach_count'] == 0) != (row['lifecycle_state'] == 'UNBROKEN_SINCE_CONFIRMATION'):
            raise ValueError('inconsistent_lifecycle_state')
        if sign*(_positive(row['price'])-entry) > 0:
            ahead.append(row)
    def measure(rows):
        nearest = min(rows, key=lambda row: abs(row['price']-entry)) if rows else None
        room = sign*(nearest['price']-entry)/risk if nearest else None
        return {'nearest_barrier': nearest, 'remaining_target_space_r': room,
                'geometry_state': 'ROOM_BOUND_PASSED' if room is not None and room >= minimum else 'WAIT_GEOMETRY',
                'reason': 'remaining_target_space_unavailable' if room is None else
                          'sufficient_remaining_target_space' if room >= minimum else 'insufficient_remaining_target_space'}
    return {'schema_version': 'CPCSuccessorBarrierRoomComparisonV2', 'version': VERSION,
            'runtime_authority': 'NONE', 'execution_authority': 'NONE',
            'eligible_for_execution': False, 'economic_validation': False,
            'side': side, 'context_time': context_time, 'as_of_ms': as_of_ms,
            'signal_reference': entry, 'risk_distance': risk, 'minimum_room_r': minimum,
            'ALL_CONFIRMED_LEGACY': measure(ahead),
            'UNBROKEN_ONLY_HYPOTHESIS': measure([r for r in ahead if r['closed_breach_count'] == 0]),
            'revisited_levels_excluded_in_hypothesis': sum(r['closed_breach_count'] > 0 for r in ahead),
            'warning': 'Crossed-and-returned levels may remain economically relevant; neither model is promoted.'}

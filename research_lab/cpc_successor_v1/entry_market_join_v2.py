"""Pure V2 receipt -> structure -> frozen-book cost join; never an executor."""
from __future__ import annotations

import hashlib
import json
import math

from .entry_window_v2 import build_entry_window
from .five_minute_source_v2 import visible_public_bars
from .liquidity_cost import build_liquidity_cost_evidence


def join_entry_market(*, structure, receipts, barriers, policy, quote, depth,
                      commission, as_of_ms, max_close_delay_ms, notional_usdt):
    result = {'schema_version': 'CPCSuccessorEntryMarketJoinV2',
              'symbol': structure.get('symbol'), 'side': structure.get('side'),
              'as_of_ms': as_of_ms, 'runtime_authority': 'NONE',
              'execution_authority': 'NONE', 'eligible_for_execution': False,
              'economic_validation': False,
              'cost_environment_contract': 'PUBLIC_BOOK_WITH_DEMO_FEES_NOT_DEMO_FILL_PROOF'}
    try:
        source = visible_public_bars(receipts, symbol=structure['symbol'],
            as_of_ms=as_of_ms, max_close_delay_ms=max_close_delay_ms)
        result['source'] = source
        entry = build_entry_window(structure=structure, closed_5m_bars=source['bars'],
            barriers=barriers, policy=policy, as_of_ms=as_of_ms)
        result['entry'] = entry
        if entry.get('pattern_observed') is not True:
            return dict(result, status=entry['status'], reason_codes=entry['reason_codes'])
        result['clock_basis'] = 'OBSERVED_PUBLIC_CLOSED_5M_RECEIPTS'
        if quote.get('market_environment') != 'binance_usdm_public' or depth.get(
                'market_environment') != 'binance_usdm_public':
            raise ValueError('entry_market_not_public')
        sign = 1 if entry['side'] == 'long' else -1
        # First walk identifies VWAP; recompute costs in the actual entry-to-stop
        # risk, keeping the ORIGINAL structural stop and target fixed.
        def measure(reference, risk, target_r):
            return build_liquidity_cost_evidence(symbol=entry['symbol'], side=entry['side'],
                as_of_ms=as_of_ms, signal_reference=reference, risk_distance=risk,
                gross_target_r=target_r, entry_notional_usdt=notional_usdt,
                quote=quote, depth=depth, commission=commission,
                max_quote_age_ms=5000, max_depth_age_ms=5000, max_commission_age_ms=60000)
        cost = measure(entry['signal_reference'], entry['risk_distance'], policy['gross_target_r'])
        if cost.get('status') == 'UNAVAILABLE':
            return dict(result, cost=cost, status='UNAVAILABLE', reason_codes=cost['quality_codes'])
        actual_entry = cost['entry_vwap']
        actual_risk = sign * (actual_entry - entry['stop_price'])
        actual_reward = sign * (entry['target_price'] - actual_entry)
        if actual_risk <= 0 or actual_reward <= 0:
            raise ValueError('current_book_outside_fixed_stop_target')
        cost = measure(actual_entry, actual_risk, actual_reward / actual_risk)
        if cost.get('status') == 'UNAVAILABLE':
            return dict(result, cost=cost, status='UNAVAILABLE', reason_codes=cost['quality_codes'])
        for label in ('quote', 'depth'):
            obj = {'quote': quote, 'depth': depth, 'commission': commission}[label]
            if obj['observed_at_ms'] < source['latest_close_time']:
                raise ValueError(label + '_predates_current_closed_5m')
        level = entry['frozen_breakout_level']
        if sign * (actual_entry-level) <= 0:
            raise ValueError('current_book_lost_frozen_breakout')
        extension = sign * (actual_entry-level) / actual_risk
        room = (sign * (entry['barrier_price']-actual_entry) / actual_risk
                if entry['barrier_price'] is not None else None)
        reasons = list(entry['reason_codes']) if entry['status'] == 'WAIT_GEOMETRY' else []
        if extension > policy['max_entry_extension_r']:
            reasons.append('current_entry_extension_above_ceiling')
        if room is None or room < policy['min_remaining_target_space_r']:
            reasons.append('current_remaining_target_space_insufficient')
        if cost['estimated_cost_r'] > policy['max_cost_r']:
            reasons.append('current_cost_r_above_ceiling')
        if cost['cost_adjusted_target_r'] < policy['min_net_target_r']:
            reasons.append('current_net_target_r_below_floor')
        if not all(math.isfinite(v) for v in (actual_risk, actual_reward, extension)):
            raise ValueError('current_geometry_nonfinite')
        result.update(cost=cost, current_geometry={
            'entry_vwap': actual_entry, 'stop_price': entry['stop_price'],
            'target_price': entry['target_price'], 'risk_distance': actual_risk,
            'entry_extension_r': extension, 'remaining_target_space_r': room,
            'gross_target_r': actual_reward/actual_risk,
            'close_to_join_ms': as_of_ms-source['latest_close_time']},
            status='WAIT_MARKET_GEOMETRY' if reasons else 'ENTRY_MARKET_WINDOW_OBSERVED',
            reason_codes=sorted(set(reasons)) or ['closed_5m_and_current_market_joined'])
        result['evidence_id'] = hashlib.sha256(json.dumps(result, sort_keys=True,
            allow_nan=False, separators=(',', ':')).encode()).hexdigest()
        return result
    except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
        return dict(result, status='UNAVAILABLE', reason_codes=[str(exc)])

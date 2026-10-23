"""Reproduce source predicates for the complete eight-owner epoch, no tuning."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

from tools.analyze_successor_first_post_clock_stop_20261017 import decode_source
from research_lab.cpc_successor_v1.aggressor_flow_observations_v2 import replay_work_archive

EPOCH_PIN = '0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3'
TOL = D('0.000000000001')


def number(value):
    if isinstance(value, bool): raise ValueError('boolean_price')
    result = D(str(value))
    if not result.is_finite() or result <= 0: raise ValueError('invalid_price')
    return result


def analyze(epoch, sources,*,expected_count=8,input_pin=EPOCH_PIN):
    if type(expected_count)is not int or expected_count<=0 or sources['input_sha256'] != input_pin or len(epoch['owners']) != expected_count or len(sources['owners']) != expected_count:
        raise ValueError('complete_fixed_epoch_required')
    originals = {row['candidate']: row for row in sources['owners']}
    if len(originals) != expected_count or len({r['candidate'] for r in epoch['owners']}) != expected_count:
        raise ValueError('duplicate_source_owner')
    result = []
    for item in epoch['owners']:
        cid = item['candidate']; owner = item['owner']; plan = owner['signal_plan']
        selected = originals[cid]
        if selected['canonical'] != item['canonical']: raise ValueError('canonical_owner_drift')
        event, bars = decode_source(selected['source'])
        replay_work_archive(event['aggressor_flow_evidence'])
        side = plan['side']; sign = D(1 if side == 'long' else -1)
        if side not in ('long', 'short'): raise ValueError('invalid_side')
        window = event['results'][side]
        if not window['as_of_ms'] <= event['recorded_at_ms'] <= owner['submitted_at_ms']:
            raise ValueError('source_before_order_clock')
        if (event['symbol'] != plan['symbol'] or event['close_time'] != plan['close_time']
            or event['aggressor_flow_evidence']['price_evidence_id'] != plan['source_evidence_id']
            or event['entry_policy_sha256'] != plan['entry_policy_sha256']
            or event['membership_sha256'] != plan['membership_sha256']): raise ValueError('original_source_identity')
        decision = window['decision_time']
        if decision != ((plan['close_time'] + 1) // 3600000) * 3600000 - 1:
            # At an hour close, context still belongs to the PREVIOUS hour;
            # use the recorded context and prove the actual permitted clock below.
            if not decision < plan['close_time'] <= decision + 3600000:
                raise ValueError('original_context_clock')
        base = [b for b in bars if b['close_time'] <= decision][-12:]
        post = [b for b in bars if b['close_time'] > decision]
        if len(base) != 12 or not post or base[-1]['close_time'] != decision:
            raise ValueError('complete_original_base')
        level = max(number(b['high']) for b in base) if sign > 0 else min(number(b['low']) for b in base)
        cross = next((i for i, b in enumerate(post) if sign * (number(b['close']) - level) > 0), None)
        if cross is None: raise ValueError('missing_original_cross')
        if any(sign * (number(b['close']) - level) <= 0 for b in post[cross+1:]):
            raise ValueError('entered_invalidated_window')
        signal = post[-1]; route = 'CLOSED_5M_BREAKOUT'
        if signal['close_time'] != plan['close_time']: raise ValueError('latest_original_bar_missing')
        if cross != len(post) - 1:
            route = 'CLOSED_5M_RETEST_RECLAIM'
            if not ((number(signal['low']) <= level if sign > 0 else number(signal['high']) >= level)
                    and sign * (number(signal['close']) - number(signal['open'])) > 0):
                raise ValueError('retest_predicate_missing')
        stop = min(number(b['low']) for b in bars[-3:]) if sign > 0 else max(number(b['high']) for b in bars[-3:])
        entry_reference = number(signal['close']); risk = sign * (entry_reference - stop)
        if risk <= 0: raise ValueError('risk_invalid')
        target = entry_reference + sign * 2 * risk
        for name, expected in [('frozen_breakout_level', level), ('stop_price', stop), ('target_price', target)]:
            if abs(number(plan[name]) - expected) > TOL or abs(number(window[name]) - expected) > TOL:
                raise ValueError('source_financial_geometry:' + name)
        if window['route'] != route or window['signal_close_time'] != plan['close_time']:
            raise ValueError('source_route_clock')
        if window['first_breakout_close_time'] != post[cross]['close_time']:
            raise ValueError('source_first_cross_clock')
        base_range = max(number(b['high']) for b in base) - min(number(b['low']) for b in base)
        if base_range <= 0: raise ValueError('base_range_invalid')
        actual_entry = number(owner['entry_order']['avgPrice'])
        source_reference = number(plan['entry_reference'])
        row = dict(candidate=cid, symbol=plan['symbol'], side=side, outcome=item['canonical']['outcome'],
                   net=item['canonical']['net_pnl_usdt'], evaluation_eligible=item['canonical']['evaluation_eligible'],
                   source_predicates_reproduced=True, route=route, source_clock=plan['close_time'],
                   context_clock=decision, minutes_after_context=(plan['close_time']-decision)//60000,
                   first_cross_clock=post[cross]['close_time'], reference=str(entry_reference),
                   frozen_level=str(level), original_stop=str(stop), original_target=str(target),
                   source_risk_pct=str(risk / entry_reference * 100),
                   actual_risk_pct=str(sign * (actual_entry-stop) / actual_entry * 100),
                   signal_body_in_source_r=str(sign * (entry_reference-number(signal['open'])) / risk),
                   signal_wick_backoff_in_source_r=str((number(signal['high'])-entry_reference if sign > 0 else entry_reference-number(signal['low'])) / risk),
                   displacement_in_prior_base_ranges=str(sign * (entry_reference-level) / base_range),
                   native_stop_geometry_fraction=str(sign * (entry_reference-level) / risk),
                   retained_prefix_directional_pct=str(sign * (entry_reference/number(bars[0]['open'])-1)*100),
                   retained_prefix_is_not_impulse_birth=True,
                   actual_entry_minus_signal_directional_r=str(sign*(actual_entry-entry_reference)/risk),
                   actual_entry_minus_public_reference_directional_bps=str(sign*(actual_entry/source_reference-1)*10000),
                   original_regime=window['regime_context'],
                   native_pattern_is_hour_range_cross_not_verified_move_birth=True,
                   source_geometry_is_not_economic_edge=True)
        result.append(row)
    return dict(rows=result, count=len(result), outcomes=dict(Counter(r['outcome'] for r in result)),
                all_original_predicates_reproduced=True, outcome_selection=False, thresholds_fitted=False,
                no_policy_promotion=True, economic_cure_established=False, exchange_requests=0,
                runtime_changes=0, financial_writes=0)


def main():
    parser = argparse.ArgumentParser()
    for name in ('epoch', 'sources', 'output'): parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    raw = args.epoch.read_bytes()
    if hashlib.sha256(raw).hexdigest() != EPOCH_PIN: raise ValueError('frozen_epoch_pin')
    source_raw = args.sources.read_bytes()
    output = analyze(json.loads(raw), json.loads(source_raw))
    output.update(epoch_sha256=EPOCH_PIN, sources_sha256=hashlib.sha256(source_raw).hexdigest())
    with args.output.open('x') as stream: json.dump(output, stream, sort_keys=True, indent=2)
    print(json.dumps({k:v for k,v in output.items() if k != 'rows'}))


if __name__ == '__main__': main()

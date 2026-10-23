"""Cold rolling-range episode anatomy, NOT a new trade admission strategy.

Anchors persist across UTC hours and do not use the stop denominator. A rolling
12-bar range is not proof of compression or a true market-wave identity.
Correction is a distinct closed-price retreat; resume needs the prior peak.
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path

FIVE = 300_000


def replay(bars, *, side, symbol, signal_close):
    if side not in ('long', 'short'):
        raise ValueError('side_invalid')
    sign = 1 if side == 'long' else -1
    # These are closed historical price episodes, not receipt/readmission proof.
    bars = sorted((b for b in bars if b['close_time'] <= signal_close), key=lambda b: b['close_time'])
    if len(bars) < 13 or bars[-1]['close_time'] != signal_close:
        raise ValueError('signal_or_history_missing')
    if len({b['close_time'] for b in bars}) != len(bars):
        raise ValueError('duplicate_episode_bar')
    if any(b['close_time']-a['close_time'] != FIVE for a, b in zip(bars, bars[1:])):
        raise ValueError('episode_window_not_contiguous')
    active, episodes, invalidations, correction_count = None, [], 0, 0
    last_state = None
    for i in range(12, len(bars)):
        current, previous = bars[i], bars[i-1]
        close, prior_close = float(current['close']), float(previous['close'])
        if active and sign*(close-active['level']) <= 0:
            active['invalidated_at'] = current['close_time']
            episodes.append(dict(active))
            active = None
            invalidations += 1
        if active is None:
            base = bars[i-12:i]
            level = max(float(b['high']) for b in base) if sign > 0 else min(float(b['low']) for b in base)
            if sign*(close-level) <= 0:
                last_state = 'INSIDE_ROLLING_RANGE'
                continue
            identity = [symbol, side, base[0]['close_time'], current['close_time'], str(level)]
            active = dict(episode_id=hashlib.sha256(json.dumps(identity).encode()).hexdigest(),
                level=level, first_break_close=current['close_time'], base_start=base[0]['close_time'],
                peak=float(current['high' if sign > 0 else 'low']), correction_peak=None,
                corrections=0, resumptions=0, context_hour=current['close_time']//3_600_000)
            last_state = 'FIRST_ROLLING_RANGE_BREAK'
            continue
        retreat = sign*(close-prior_close) < 0
        if retreat and active['correction_peak'] is None:
            active['correction_peak'] = active['peak']
            active['corrections'] += 1
            correction_count += 1
        if active['correction_peak'] is not None:
            if sign*(close-active['correction_peak']) > 0:
                last_state = 'CLOSED_RESUME_BEYOND_PRECORRECTION_EXTREME'
                active['correction_peak'] = None
                active['resumptions'] += 1
            else:
                last_state = 'CORRECTION_NOT_YET_RESUMED_BEYOND_EXTREME'
        else:
            last_state = 'CONTINUING_WITHOUT_SEPARATE_CLOSED_CORRECTION'
        price = float(current['high' if sign > 0 else 'low'])
        active['peak'] = max(active['peak'], price) if sign > 0 else min(active['peak'], price)
    return dict(phase_at_signal=last_state, active_episode=active,
        episode_age_minutes=(signal_close-active['first_break_close'])/60000 if active else None,
        crossed_utc_hour=bool(active and active['context_hour'] != signal_close//3_600_000),
        prior_closed_invalidations=invalidations, corrections_observed=correction_count,
        closed_episodes=episodes, causal_lookback_bars=len(bars),
        global_impulse_identity='UNKNOWN_OUTSIDE_OBSERVED_WINDOW',
        interpretation='ROLLING_RANGE_PRICE_EPISODE_NOT_COMPRESSION_OR_ECONOMIC_EDGE')


def analyze(report):
    rows, unavailable = [], []
    for r in report['rows']:
        try:
            if any(at <= r['pattern']['signal_close_time'] for at in r['conflicting_close_times']):
                raise ValueError('causal_price_conflict')
            phase = replay(r['causal_pre_bars'], side=r['side'], symbol=r['symbol'],
                           signal_close=r['pattern']['signal_close_time'])
            rows.append(dict(candidate=r['candidate'], symbol=r['symbol'], side=r['side'],
                outcome=r['outcome'], net=r['net'], original_route=r['pattern']['route'],
                original_first_break=r['pattern']['first_breakout_close_time'], **phase))
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            unavailable.append(dict(candidate=r['candidate'], reason=str(exc)))
    groups = []
    for phase in sorted({r['phase_at_signal'] for r in rows}):
        group = [r for r in rows if r['phase_at_signal'] == phase]
        groups.append(dict(phase=phase, count=len(group), outcomes=dict(Counter(r['outcome'] for r in group)),
            net=str(sum((Decimal(r['net']) for r in group), Decimal(0)))))
    return dict(rows=rows, unavailable=unavailable, groups=groups,
        exchange_requests=0, financial_writes=0, eligible_for_execution=False,
        threshold_search=False, runtime_authority='NONE', execution_authority='NONE')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.output.resolve() == args.source.resolve():
        raise ValueError('new_cold_artifact_required')
    raw = args.source.read_bytes()
    if len(raw) > 32*1024**2:
        raise ValueError('cold_input_bound')
    proof = analyze(json.loads(raw))
    proof.update(source=str(args.source), source_sha256=hashlib.sha256(raw).hexdigest())
    args.output.write_text(json.dumps(proof, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps(dict(report=str(args.output), count=len(proof['rows']),
        unavailable=proof['unavailable'], groups=proof['groups'])))


if __name__ == '__main__':
    main()

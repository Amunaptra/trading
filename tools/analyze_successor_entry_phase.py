"""Cold, causal entry measurements independent of the stop denominator.

No thresholds, entry authority, exchange IO or changes to the running strategy.
Recorded Public OHLC is not a Demo fill path; measurements are descriptive.
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
from statistics import median

FIVE = 300_000


def measure(row):
    pattern = row['pattern']
    end, decision = pattern['signal_close_time'], pattern['decision_time']
    sign = 1 if row['side'] == 'long' else -1
    if row['side'] not in ('long', 'short') or decision > end:
        raise ValueError('identity_or_clock_invalid')
    bars = sorted((b for b in row['causal_pre_bars'] if b['close_time'] <= end),
                  key=lambda b: b['close_time'])
    times = [b['close_time'] for b in bars]
    if len(set(times)) != len(times):
        raise ValueError('duplicate_causal_bar')
    base = [b for b in bars if decision - 11 * FIVE <= b['close_time'] <= decision]
    if len(base) != 12 or base[-1]['close_time'] != decision:
        raise ValueError('incomplete_frozen_base')
    span = [b for b in bars if decision - 11 * FIVE <= b['close_time'] <= end]
    if span[-1]['close_time'] != end or any(
            b['close_time'] - a['close_time'] != FIVE for a, b in zip(span, span[1:])):
        raise ValueError('causal_bar_gap')
    for b in span:
        o, h, l, c = (float(b[k]) for k in ('open', 'high', 'low', 'close'))
        if not all(math.isfinite(v) and v > 0 for v in (o, h, l, c)) or (
                l > min(o, c) or h < max(o, c)):
            raise ValueError('ohlc_invalid')
    level = float(pattern['frozen_breakout_level'])
    expected = max(float(b['high']) for b in base) if sign > 0 else min(float(b['low']) for b in base)
    if not math.isclose(level, expected, rel_tol=1e-10, abs_tol=0):
        raise ValueError('frozen_level_mismatch')
    entry = float(pattern['signal_reference'])
    risk = float(pattern['risk_distance'])
    if not math.isfinite(risk) or risk <= 0 or not math.isclose(
            entry, float(span[-1]['close']), rel_tol=1e-10):
        raise ValueError('signal_geometry_invalid')
    first = float(base[0]['open'])
    width = max(float(b['high']) for b in base) - min(float(b['low']) for b in base)
    closes = [first] + [float(b['close']) for b in base]
    variation = sum(abs(b - a) for a, b in zip(closes, closes[1:]))
    net = closes[-1] - first
    last = span[-1]
    displacement = sign * (entry - level)
    return dict(candidate=row['candidate'], symbol=row['symbol'], side=row['side'],
        outcome=row['outcome'], net=row['net'], route=pattern['route'],
        signal_close=end, decision_time=decision, source_evidence_id=pattern.get('source_evidence_id'),
        declared_extension_r=float(pattern['entry_extension_r']),
        reconstructed_extension_r=displacement/risk,
        distance_past_level_pct=100*displacement/entry,
        distance_past_level_base_range=displacement/width if width else None,
        risk_pct=100*risk/entry, stop_distance_base_range=risk/width if width else None,
        base_directional_return_pct=100*sign*net/first,
        base_path_efficiency=abs(net)/variation if variation else 0,
        base_range_pct=100*width/first,
        origin_to_entry_directional_pct=100*sign*(entry-first)/first,
        signal_directional_body_pct=100*sign*(float(last['close'])-float(last['open']))/float(last['open']),
        first_cross_to_signal_minutes=(end-pattern['first_breakout_close_time'])/60000,
        evidence_role='CAUSAL_PUBLIC_OHLC_NOT_IMPULSE_ID_OR_DEMO_PATH')


def analyze(report):
    rows, unavailable = [], []
    for row in report['rows']:
        try:
            rows.append(measure(row))
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            unavailable.append(dict(candidate=row.get('candidate'), reason=str(exc)))
    stats = []
    metrics = ('declared_extension_r', 'risk_pct', 'stop_distance_base_range',
               'distance_past_level_pct', 'distance_past_level_base_range',
               'base_directional_return_pct', 'base_path_efficiency',
               'origin_to_entry_directional_pct', 'signal_directional_body_pct')
    for side in ('all', 'long', 'short'):
        for outcome in ('stop', 'profit_lock', 'tp1'):
            group = [r for r in rows if r['outcome'] == outcome and (side == 'all' or r['side'] == side)]
            if not group:
                continue
            stats.append(dict(side=side, outcome=outcome, count=len(group),
                net=str(sum((Decimal(r['net']) for r in group), Decimal(0))),
                medians={k: median(r[k] for r in group if r[k] is not None)
                         for k in metrics if any(r[k] is not None for r in group)}))
    return dict(rows=rows, unavailable=unavailable, stats=stats,
        outcomes=dict(Counter(r['outcome'] for r in rows)),
        exchange_requests=0, financial_writes=0, threshold_search=False,
        interpretation='DESCRIPTIVE_CLOSED_TRADE_COHORT_NOT_CAUSAL_EDGE_VALIDATION')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve() or args.output.exists():
        raise ValueError('output_must_be_new_cold_artifact')
    raw = args.source.read_bytes()
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError('source_bound')
    proof = analyze(json.loads(raw))
    proof.update(source=str(args.source), source_sha256=hashlib.sha256(raw).hexdigest())
    args.output.write_text(json.dumps(proof, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps(dict(report=str(args.output), count=len(proof['rows']),
        unavailable=proof['unavailable'], stats=proof['stats'])))


if __name__ == '__main__':
    main()

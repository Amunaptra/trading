"""Cold causal base/trigger anatomy. No threshold fitting or runtime authority.

Compares the engine's exact frozen base with its immediately preceding base,
and trigger price with pre-trigger volatility. No Demo prices enter features.
"""
from __future__ import annotations
import argparse
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
from statistics import median

from tools.analyze_successor_entry_phase import FIVE, measure as phase_measure


METRICS = ('base_range_over_prior_base', 'base_tr_over_prior_tr',
    'signal_range_over_pre12_tr', 'signal_adverse_wick_fraction',
    'signal_favorable_close_location', 'base_directional_return_pct',
    'pre_signal_30m_directional_return_pct', 'signal_stop_distance_over_pre12_tr',
    'signal_retreat_from_favorable_peak_pct')


def true_ranges(bars):
    return [max(float(b['high'])-float(b['low']),
        abs(float(b['high'])-float(a['close'])), abs(float(b['low'])-float(a['close'])))
        for a, b in zip(bars, bars[1:])]


def measure(row):
    basic = phase_measure(row)
    pattern = row['pattern']
    decision, end = pattern['decision_time'], pattern['signal_close_time']
    if any(t <= end for t in row.get('conflicting_close_times', [])):
        raise ValueError('causal_price_conflict')
    bars = sorted((b for b in row['causal_pre_bars'] if b['close_time'] <= end), key=lambda b:b['close_time'])
    history = [b for b in bars if decision-24*FIVE <= b['close_time'] <= end]
    if not history or history[0]['close_time'] != decision-24*FIVE or history[-1]['close_time'] != end:
        raise ValueError('prior_base_history_missing')
    if any(b['close_time']-a['close_time'] != FIVE for a,b in zip(history,history[1:])):
        raise ValueError('prior_base_history_gap')
    for b in history:
        o,h,l,c=(float(b[k]) for k in ('open','high','low','close'))
        if not all(math.isfinite(v) and v>0 for v in (o,h,l,c)) or l>min(o,c) or h<max(o,c):
            raise ValueError('prior_history_ohlc_invalid')
    prior, base = history[:13], history[12:25]
    pre = history[-13:-1]
    before_pre = history[-14:-1]
    if len(before_pre) != 13:
        raise ValueError('pre_signal_volatility_history_missing')
    width = lambda seq:max(float(b['high']) for b in seq)-min(float(b['low']) for b in seq)
    prior_width, base_width = width(prior[1:]), width(base[1:])
    prior_tr, base_tr, pre_tr = (sum(true_ranges(seq))/12 for seq in (prior,base,before_pre))
    if min(prior_width,prior_tr,pre_tr) <= 0:
        raise ValueError('zero_volatility_not_ratio')
    signal = history[-1]
    o,h,l,c = (float(signal[k]) for k in ('open','high','low','close'))
    sign = 1 if row['side']=='long' else -1
    candle_range = h-l
    if candle_range <= 0:
        raise ValueError('zero_signal_range')
    favorable_close = (c-l)/candle_range if sign>0 else (h-c)/candle_range
    adverse_wick = (h-max(o,c))/candle_range if sign>0 else (min(o,c)-l)/candle_range
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],
        outcome=row['outcome'],net=row['net'],route=basic['route'],
        base_range_over_prior_base=base_width/prior_width,
        base_tr_over_prior_tr=base_tr/prior_tr,
        signal_range_over_pre12_tr=candle_range/pre_tr,
        signal_adverse_wick_fraction=adverse_wick,
        signal_favorable_close_location=favorable_close,
        base_directional_return_pct=basic['base_directional_return_pct'],
        pre_signal_30m_directional_return_pct=100*sign*(float(pre[-1]['close'])/float(history[-8]['close'])-1),
        signal_stop_distance_over_pre12_tr=float(pattern['risk_distance'])/pre_tr,
        signal_retreat_from_favorable_peak_pct=100*((h-c)/c if sign>0 else (c-l)/c),
        feature_cutoff_ms=end,
        phase_role='DESCRIPTIVE_CAUSAL_ANATOMY_NOT_ENTRY_QUALIFICATION')


def analyze(report):
    rows, unavailable = [], []
    for row in report['rows']:
        try:
            rows.append(measure(row))
        except (ValueError,KeyError,IndexError,TypeError) as exc:
            unavailable.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    summaries = []
    for side in ('all','long','short'):
        for outcome in ('stop','profit_lock','tp1'):
            group = [r for r in rows if r['outcome']==outcome and (side=='all' or r['side']==side)]
            if group:
                summaries.append(dict(side=side,outcome=outcome,count=len(group),
                    net=str(sum((Decimal(r['net']) for r in group),Decimal(0))),
                    medians={k:median(r[k] for r in group if r[k] is not None) for k in METRICS
                        if any(r[k] is not None for r in group)}))
    return dict(rows=rows,unavailable=unavailable,summaries=summaries,
        exchange_requests=0,financial_writes=0,threshold_search=False,
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.output.resolve()==args.source.resolve():
        raise ValueError('new_cold_artifact_required')
    raw = args.source.read_bytes()
    if len(raw)>32*1024**2:
        raise ValueError('source_bound')
    proof = analyze(json.loads(raw))
    proof.update(source=str(args.source),source_sha256=hashlib.sha256(raw).hexdigest())
    args.output.write_text(json.dumps(proof,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(dict(report=str(args.output),unavailable=proof['unavailable'],summaries=proof['summaries'])))


if __name__=='__main__':
    main()

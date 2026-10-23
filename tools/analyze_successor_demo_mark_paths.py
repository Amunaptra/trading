"""Demo mark path bounds, causal pre-entry direction and explicit OHLC ambiguity.

No inferred fills, no simulated profit-lock removal, no threshold optimization.
"""
from __future__ import annotations
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from statistics import median


def first_geometry_touch(bars, entry_ms, *, side, stop, target):
    sign = 1 if side == 'long' else -1
    for bar in bars:
        if bar['close_time'] < entry_ms:
            continue
        sl = float(bar['low']) <= stop if sign > 0 else float(bar['high']) >= stop
        tp = float(bar['high']) >= target if sign > 0 else float(bar['low']) <= target
        if not (sl or tp):
            continue
        state = ('ENTRY_PARTIAL_BAR_TOUCH_AMBIGUOUS' if bar['open_time'] < entry_ms
                 else 'SAME_BAR_SL_TP_AMBIGUOUS' if sl and tp
                 else 'INITIAL_STOP_FIRST_MARK_BAR' if sl else 'TARGET_FIRST_MARK_BAR')
        return dict(state=state, open_time=bar['open_time'], close_time=bar['close_time'])
    return dict(state='NO_GEOMETRY_TOUCH_WITHIN_OBSERVED_WINDOW')


def emitted_geometry(owner, row):
    if owner['candidate'] != row['candidate'] or owner['symbol'] != row['symbol'] or owner['side'] != row['side']:
        raise ValueError('protection_owner_identity_mismatch')
    stops = [r for r in owner['stop_legs'] if str(r.get('client_algo_id', '')).startswith('v4stop_')]
    targets = [r for r in owner['target_legs'] if str(r.get('clientAlgoId', '')).startswith('v4tp1_')]
    if len(stops) != 1 or len(targets) != 1:
        raise ValueError('original_protection_not_unique')
    if stops[0]['working_type'] != 'MARK_PRICE' or targets[0]['workingType'] != 'MARK_PRICE':
        raise ValueError('protection_not_mark_price')
    return float(stops[0]['stop_price']), float(targets[0]['triggerPrice'])


def measure(row, original, owner=None):
    if row.get('ok') is not True or row.get('complete_grid') is not True:
        raise ValueError('demo_mark_path_incomplete')
    if row['candidate'] != original['candidate'] or row['symbol'] != original['symbol']:
        raise ValueError('candidate_identity_mismatch')
    sign = 1 if row['side'] == 'long' else -1
    entry, stop, target = map(float, (row['actual_entry'], row['original_stop'], row['target']))
    risk = sign*(entry-stop)
    if risk <= 0:
        raise ValueError('risk_geometry_invalid')
    signal = original['pattern']['signal_close_time']
    causal = [b for b in row['bars'] if b['close_time'] <= signal]
    in_trade = [b for b in row['bars'] if b['open_time'] <= row['exit_ms'] and b['close_time'] >= row['entry_ms']]
    interior = [b for b in in_trade if b['open_time'] >= row['entry_ms'] and b['close_time'] <= row['exit_ms']]
    favorable = 'high' if sign > 0 else 'low'
    adverse = 'low' if sign > 0 else 'high'
    result = dict(candidate=row['candidate'], symbol=row['symbol'], side=row['side'], outcome=row['outcome'],
        net=row['net'], interval_ms=row['interval_ms'], entry_ms=row['entry_ms'], exit_ms=row['exit_ms'],
        in_trade_overlapping_bars=len(in_trade), in_trade_interior_bars=len(interior),
        mark_mfe_upper_r=max(sign*(float(b[favorable])-entry)/risk for b in in_trade) if in_trade else None,
        mark_mae_upper_r=max(-sign*(float(b[adverse])-entry)/risk for b in in_trade) if in_trade else None,
        mark_mfe_observed_interior_r=max(sign*(float(b[favorable])-entry)/risk for b in interior) if interior else None,
        bound_role='OVERLAPPING_ENTRY_EXIT_BARS_UPPER_BOUND_NOT_EXACT_TRADE_EXCURSION',
        geometry_touch=first_geometry_touch(row['bars'], row['entry_ms'], side=row['side'], stop=stop, target=target))
    touched_at = result['geometry_touch'].get('open_time')
    result['first_touch_not_after_exit_bar'] = touched_at <= row['exit_ms'] if touched_at is not None else None
    if owner is not None:
        emitted_stop, emitted_target = emitted_geometry(owner, row)
        emitted_risk = sign*(entry-emitted_stop)
        if emitted_risk <= 0:
            raise ValueError('emitted_risk_geometry_invalid')
        result.update(raw_stop=stop, raw_target=target, emitted_stop=emitted_stop,
            emitted_target=emitted_target, emitted_risk_over_raw_risk=emitted_risk/risk,
            risk_denominator='RAW_SIGNAL_PLAN_RISK_NOT_EMITTED_RISK',
            emitted_geometry_touch=first_geometry_touch(row['bars'], row['entry_ms'],
                side=row['side'], stop=emitted_stop, target=emitted_target))
        actual_touch = result['emitted_geometry_touch'].get('open_time')
        result['emitted_first_touch_not_after_exit_bar'] = actual_touch <= row['exit_ms'] if actual_touch is not None else None
    if causal and causal[-1]['close_time'] == signal:
        latest = float(causal[-1]['close'])
        reference = float(original['pattern']['signal_reference'])
        result['signal_demo_mark_public_last_basis_pct'] = 100*(latest-reference)/reference
        result['basis_role'] = 'DEMO_MARK_VS_PUBLIC_LAST_NOT_PUBLIC_DEMO_BOOK_BASIS'
        for minutes in (1, 3, 5):
            old = next((b for b in causal if b['close_time'] == signal-minutes*60_000), None)
            result[f'causal_directional_mark_return_{minutes}m_pct'] = (
                100*sign*(latest/float(old['close'])-1) if old else None)
    return result


def analyze(report, originals, owners=None):
    by_id = {r['candidate']:r for r in originals['rows']}
    owner_by_id = {r['candidate']:r for r in owners['rows']} if owners is not None else None
    if owners is not None and len(owner_by_id) != len(owners['rows']):
        raise ValueError('duplicate_protection_owner')
    rows, unavailable = [], []
    for row in report['rows']:
        try:
            rows.append(measure(row, by_id[row['candidate']], owner_by_id[row['candidate']] if owner_by_id is not None else None))
        except (ValueError, KeyError, TypeError) as exc:
            unavailable.append(dict(candidate=row.get('candidate'), reason=str(exc)))
    summaries = []
    for outcome in ('stop', 'profit_lock', 'tp1'):
        group = [r for r in rows if r['outcome']==outcome]
        metrics = ('mark_mfe_upper_r','mark_mae_upper_r','mark_mfe_observed_interior_r',
                   'causal_directional_mark_return_1m_pct','causal_directional_mark_return_3m_pct',
                   'causal_directional_mark_return_5m_pct')
        summaries.append(dict(outcome=outcome, count=len(group),
            no_favorable_mark_even_upper_bound=sum(r['mark_mfe_upper_r'] is not None and r['mark_mfe_upper_r'] <= 0 for r in group),
            medians={k:median(r[k] for r in group if r.get(k) is not None) for k in metrics
                     if any(r.get(k) is not None for r in group)},
            touch_states=dict(Counter(r['geometry_touch']['state'] for r in group)),
            first_geometry_touch_not_after_exit_bar=sum(r['first_touch_not_after_exit_bar'] is True for r in group),
            emitted_touch_states=dict(Counter(r['emitted_geometry_touch']['state'] for r in group if 'emitted_geometry_touch' in r)),
            emitted_first_touch_not_after_exit_bar=sum(r.get('emitted_first_touch_not_after_exit_bar') is True for r in group)))
    directional_slices = []
    for minutes in (1,3,5):
        key = f'causal_directional_mark_return_{minutes}m_pct'
        for direction in ('WITH_TRADE','AGAINST_TRADE','FLAT','UNKNOWN'):
            group = [r for r in rows if ('UNKNOWN' if r.get(key) is None else
                'WITH_TRADE' if r[key]>0 else 'AGAINST_TRADE' if r[key]<0 else 'FLAT') == direction]
            directional_slices.append(dict(minutes=minutes, direction=direction, count=len(group),
                outcomes=dict(Counter(r['outcome'] for r in group)),
                net=str(sum((Decimal(r['net']) for r in group), Decimal(0)))))
    return dict(rows=rows, unavailable=unavailable, summaries=summaries, directional_slices=directional_slices,
        exchange_requests=0, financial_writes=0, threshold_search=False,
        interpretation='DEMO_MARK_PRICE_PATH_NOT_EXIT_FILL_OR_ECONOMIC_COUNTERFACTUAL')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('original', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--owners', type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError('new_artifact_required')
    raw = args.source.read_bytes()
    if len(raw)>32*1024**2:
        raise ValueError('cold_input_bound')
    proof = analyze(json.loads(raw), json.loads(args.original.read_text(encoding='utf-8')),
        json.loads(args.owners.read_text(encoding='utf-8')) if args.owners else None)
    if args.owners:
        proof.update(owners=str(args.owners), owners_sha256=hashlib.sha256(args.owners.read_bytes()).hexdigest())
    proof.update(source=str(args.source), source_sha256=hashlib.sha256(raw).hexdigest(), original=str(args.original))
    args.output.write_text(json.dumps(proof,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(dict(report=str(args.output), unavailable=proof['unavailable'], summaries=proof['summaries'],
        directional_slices=proof['directional_slices'])))


if __name__ == '__main__':
    main()

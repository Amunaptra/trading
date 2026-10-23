"""Frozen initial protection first-touch anatomy, not executable PnL replay."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path


def first_touch(row, geometry, minutes):
    if row.get('ok') is not True or row.get('complete_grid') is not True:
        raise ValueError('mark_path_incomplete')
    if row.get('market_environment') != 'binance_futures_demo':
        raise ValueError('foreign_market')
    for key in ('candidate', 'symbol', 'side', 'outcome'):
        if row[key] != geometry[key]:
            raise ValueError('owner_join_mismatch')
    if row['side'] not in ('long', 'short'):
        raise ValueError('side_invalid')
    sign = D(1 if row['side'] == 'long' else -1)
    entry, stop, target = (D(geometry[k]) for k in ('filled_entry', 'emitted_stop', 'emitted_target'))
    if entry != D(row['actual_entry']) or sign*(entry-stop) <= 0 or sign*(target-entry) <= 0:
        raise ValueError('geometry_invalid')
    begin, end = row['entry_ms'], row['entry_ms']+minutes*60_000
    step = row['interval_ms']
    bars = sorted(row['bars'], key=lambda b: b['open_time'])
    if not bars or any(b['close_time'] != b['open_time']+step-1 for b in bars):
        raise ValueError('bar_clock_invalid')
    if any(b['open_time']-a['open_time'] != step for a,b in zip(bars,bars[1:])):
        raise ValueError('grid_gap_or_duplicate')
    if not any(b['open_time'] <= begin <= b['close_time'] for b in bars):
        raise ValueError('entry_bar_missing')
    result = dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
        horizon_minutes=minutes, net_actual=row['net'], initial_stop=str(stop), initial_target=str(target),
        state='NO_TOUCH' if bars[-1]['close_time'] >= end else 'RIGHT_CENSORED',
        horizon_complete=bars[-1]['close_time'] >= end, touch_after_actual_exit=None)
    for bar in bars:
        if bar['close_time'] < begin or bar['open_time'] > end:
            continue
        op,high,low,cl = (D(str(bar[k])) for k in ('open','high','low','close'))
        if not all(v.is_finite() and v > 0 for v in (op,high,low,cl)) or low>min(op,cl) or high<max(op,cl):
            raise ValueError('ohlc_invalid')
        sl = low <= stop if sign > 0 else high >= stop
        tp = high >= target if sign > 0 else low <= target
        if not (sl or tp):
            continue
        state = ('ENTRY_PARTIAL_AMBIGUOUS' if bar['open_time'] < begin else
                 'HORIZON_PARTIAL_AMBIGUOUS' if bar['close_time'] > end else
                 'SAME_BAR_BOTH_AMBIGUOUS' if sl and tp else 'STOP_FIRST' if sl else 'TARGET_FIRST')
        result.update(state=state, touch_open_ms=bar['open_time'], touch_close_ms=bar['close_time'],
            touch_after_actual_exit=True if bar['open_time'] > row['exit_ms'] else
                False if bar['close_time'] < row['exit_ms'] else None)
        break
    return result


def analyze(paths, geometries):
    index = {r['candidate']:r for r in geometries['rows']}
    if len(index) != len(geometries['rows']):
        raise ValueError('duplicate_owner')
    rows, unavailable = [], []
    for row in paths['rows']:
        try:
            if row['candidate'] not in index:
                raise ValueError('initial_protection_owner_unavailable')
            measured=[first_touch(row,index[row['candidate']],m) for m in (15,60,120)]
            rows.extend(measured)
        except (KeyError,ValueError) as exc:
            unavailable.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    groups=[]
    for minutes in (15,60,120):
        for outcome in ('stop','profit_lock','tp1'):
            subset=[r for r in rows if r['horizon_minutes']==minutes and r['outcome']==outcome]
            groups.append(dict(minutes=minutes,actual_outcome=outcome,n=len(subset),
                states=dict(Counter(r['state'] for r in subset)),
                target_first_definitely_after_exit=sum(r['state']=='TARGET_FIRST' and r['touch_after_actual_exit'] is True for r in subset)))
    return dict(rows=rows,unavailable=unavailable,groups=groups,exchange_requests=0,financial_writes=0,
        role='DEMO_MARK_INITIAL_PROTECTION_TOUCH_ORDER_NOT_COUNTERFACTUAL_FILLS_OR_NET_PNL',
        policy_change=False,economic_validation=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('paths','geometries','output'):parser.add_argument(key,type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_output_required')
    sources=[p.read_bytes() for p in (args.paths,args.geometries)]
    if any(len(b)>32*1024**2 for b in sources):raise ValueError('cold_bound')
    report=analyze(*(json.loads(b) for b in sources))
    report['source_sha256']=[hashlib.sha256(b).hexdigest() for b in sources]
    args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='rows'}))


if __name__=='__main__':main()

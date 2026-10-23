"""Symmetric barrier diagnostic on original paths; no target optimization or orders."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_initial_exit_path import first_touch


def classify(mark, geometry):
    entry, stop = D(geometry['filled_entry']), D(geometry['emitted_stop'])
    sign = D(1 if geometry['side'] == 'long' else -1)
    distance = sign*(entry-stop)
    if not distance.is_finite() or distance <= 0:
        raise ValueError('positive_emitted_stop_distance_required')
    target = entry+sign*distance
    if target <= 0:
        raise ValueError('symmetric_target_nonpositive')
    symmetric = dict(geometry, emitted_target=str(target))
    def observed(g):
        row = first_touch(mark, g, 120)
        if row['state'] in ('TARGET_FIRST', 'STOP_FIRST'):
            bars = [b for b in mark['bars'] if b['open_time'] == row['touch_open_ms']]
            if len(bars) != 1: raise ValueError('unique_touch_bar_required')
            price = D(str(bars[0]['open']))
            lo, hi = sorted((stop, D(g['emitted_target'])))
            if price <= lo or price >= hi:
                row['state'] = 'OPEN_GAP_TOUCH_NOT_FILL'
        return row
    old, new = observed(geometry), observed(symmetric)
    return dict(candidate=mark['candidate'], symbol=mark['symbol'], side=mark['side'],
        actual_outcome=mark['outcome'], original_state=old['state'], symmetric_state=new['state'],
        frozen_emitted_stop=str(stop), symmetric_target=str(target), actual_entry=str(entry),
        symmetric_distance=str(distance), symmetric_touch_open_ms=new.get('touch_open_ms'),
        symmetric_touch_after_actual_exit=new.get('touch_after_actual_exit'),
        original_target=geometry['emitted_target'])


def analyze(mark, geometry):
    rows = mark['rows']; owners = {r['candidate']:r for r in geometry['rows']}
    if (len(rows) != 100 or len({r['candidate'] for r in rows}) != 100
            or len(owners) != 100 or len(geometry['rows']) != 100
            or set(owners) != {r['candidate'] for r in rows} or geometry['unavailable']):
        raise ValueError('full_exact_100_required')
    measured = [classify(r, owners[r['candidate']]) for r in rows]
    groups = []
    for side in ('all', 'long', 'short'):
        selected = [r for r in measured if side == 'all' or r['side'] == side]
        states = Counter(r['symmetric_state'] for r in selected)
        wins, losses = states['TARGET_FIRST'], states['STOP_FIRST']
        groups.append(dict(side=side, denominator=len(selected), states=dict(states),
            resolved_count=wins+losses, resolved_price_touch_share=str(D(wins)/D(wins+losses)) if wins+losses else None,
            resolved_symmetric_touch_balance=wins-losses,
            transition_counts=dict(Counter(r['original_state']+'->'+r['symmetric_state'] for r in selected))))
    return dict(rows=measured, groups=groups, source_denominator=100,
        horizon_minutes=120, tested_symmetric_reward_to_stop_distance='1', threshold_search=False,
        stop_changed=False, actual_entries_changed=False, actual_exits_changed=False,
        scope='DEMO_MARK_FIRST_PASSAGE_NOT_CONTRACT_EXECUTION_OR_POLICY_PNL',
        economic_validation=False, financial_writes=0, exchange_requests=0,
        policy_promoted=False, unknown_states_not_wins_or_losses=True)


def main():
    parser = argparse.ArgumentParser()
    for name in ('mark','geometry','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists(): raise ValueError('immutable_output_exists')
    raw = [getattr(args,k).read_bytes() for k in ('mark','geometry')]
    if any(len(r)>32*1024**2 for r in raw): raise ValueError('cold_input_bound')
    result = analyze(*(json.loads(r) for r in raw))
    result['source_sha256'] = [hashlib.sha256(r).hexdigest() for r in raw]
    result['implementation_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as f: json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(groups=result['groups'])))


if __name__ == '__main__': main()

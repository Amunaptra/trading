"""Frozen, descriptive risk/cash attribution. Not a parameter search or replay."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

from tools.analyze_successor_post_clock_epoch_20261017 import analyze

ENTRY_FLOOR = 1792337525306  # Existing UI boundary, not selected from outcomes.


def payoff(rows):
    if not rows:
        return {'count': 0, 'net': '0', 'mean_net': None}
    wins = [D(r['net']) for r in rows if D(r['net']) > 0]
    losses = [-D(r['net']) for r in rows if D(r['net']) < 0]
    net = sum((D(r['net']) for r in rows), D(0))
    win_sum, loss_sum = sum(wins, D(0)), sum(losses, D(0))
    avg_win = win_sum / len(wins) if wins else None
    avg_loss = loss_sum / len(losses) if losses else None
    return dict(count=len(rows), wins=len(wins), losses=len(losses),
                flat=len(rows)-len(wins)-len(losses), net=str(net),
                mean_net=str(net/len(rows)), positive_net_sum=str(win_sum),
                negative_net_abs_sum=str(loss_sum),
                average_positive_net=str(avg_win) if avg_win is not None else None,
                average_negative_net_abs=str(avg_loss) if avg_loss is not None else None,
                profit_factor=str(win_sum/loss_sum) if loss_sum else None,
                observed_win_fraction=str(D(len(wins))/len(rows)),
                payoff_break_even_win_fraction=(str(avg_loss/(avg_win+avg_loss))
                    if avg_win is not None and avg_loss is not None else None))


def build(capture):
    selected = []
    pending = []
    for item in capture['owners']:
        order = item['owner'].get('entry_order') or {}
        if order.get('time') is not None and int(order['time']) >= ENTRY_FLOOR:
            (selected if item['state'] == 'CLOSED' else pending).append(item)
    if not selected:
        raise ValueError('no_current_closed_entries')
    audit = analyze(dict(capture, owners=selected), expected_count=len(selected))
    owners = {r['candidate']: r['owner'] for r in selected}
    rows = audit['rows']
    for row in rows:
        owner = owners[row['candidate']]
        order = owner['entry_order']
        qty = D(order['executedQty'])
        entry = D(row['entry'])
        target = D(owner['signal_plan']['target_price'])
        sign = D(1 if row['side'] == 'long' else -1)
        risk = D(row['initial_risk_cash'])
        if risk <= 0 or qty <= 0:
            raise ValueError('positive_actual_quantity_and_stop_risk_required')
        row.update(quantity=str(qty), notional=str(D(order['cumQuote'])),
                   leverage=owner['leverage'], original_target=str(target),
                   target_reference_gross_cash=str(sign*(target-entry)*qty),
                   original_target_to_stop_ratio=str(sign*(target-entry)*qty/risk),
                   realized_net_in_original_risk_units=str(D(row['net'])/risk),
                   fees_in_original_risk_units=str(D(row['fees'])/risk),
                   exit_trigger_reference_cash=str(D(row['gross'])-D(row['exit_fill_minus_owned_trigger_cash'])))
    risk_values = [D(r['initial_risk_cash']) for r in rows]
    fill_delta = sum((D(r['exit_fill_minus_owned_trigger_cash']) for r in rows), D(0))
    trigger = sum((D(r['exit_trigger_reference_cash']) for r in rows), D(0))
    gross = sum((D(r['gross']) for r in rows), D(0))
    fees = sum((D(r['fees']) for r in rows), D(0))
    assert trigger+fill_delta == gross
    assert gross-fees == D(payoff(rows)['net'])
    return dict(schema='successor_risk_exit_math_descriptive_v1',
                captured_at=capture['captured_at'], entry_floor_ms=ENTRY_FLOOR,
                full_capture_states=dict(Counter(r['state'] for r in capture['owners'])),
                current_proven_entry_pending=[dict(candidate=r['candidate'],state=r['state']) for r in pending],
                unresolved_all_epochs=[dict(candidate=r['candidate'],state=r['state'])
                    for r in capture['owners'] if r['state'] in ('ACCOUNT_RESET_UNRESOLVED','OUTCOME_UNKNOWN')],
                owner_population_retained_in_input=True,
                all_current_closed=payoff(rows),
                clean_diagnostic=payoff([r for r in rows if r['evaluation_eligible'] is True]),
                excluded_diagnostic=payoff([r for r in rows if r['evaluation_eligible'] is not True]),
                by_outcome={outcome:payoff([r for r in rows if r['outcome']==outcome])
                    for outcome in sorted({r['outcome'] for r in rows})},
                initial_risk_min=str(min(risk_values)), initial_risk_max=str(max(risk_values)),
                initial_risk_max_to_min=str(max(risk_values)/min(risk_values)),
                trigger_reference_gross=str(trigger),exit_fill_difference=str(fill_delta),
                actual_gross=str(gross),actual_fees=str(fees),rows=rows,
                reference_cash_is_not_executable_counterfactual=True,
                economic_edge_established=False, optimal_parameters_established=False,
                alternate_exit_replay_performed=False, risk_reweighting_performed=False,
                sampled_peaks_are_not_complete_mfe=True,
                no_policy_or_exchange_writes=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--capture',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.capture.stat().st_size > 16*1024**2:
        raise ValueError('bounded_capture_required')
    raw=args.capture.read_bytes()
    result=build(json.loads(raw))
    result['capture_sha256']=hashlib.sha256(raw).hexdigest()
    with args.output.open('x') as f:
        json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','current_proven_entry_pending','unresolved_all_epochs')}))


if __name__=='__main__':
    main()

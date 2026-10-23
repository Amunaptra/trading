"""Exact stored-owner decomposition; no exchange requests or financial writes."""
import argparse
from collections import defaultdict
from contextlib import closing
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sqlite3
from statistics import median
from execution_layer_v4.src.protection_client_ids import protection_client_id


def measure(row, owner):
    plan = owner['signal_plan']
    source = owner['intent']['source_plan']
    if any(plan.get(k) != row.get(k) for k in ('plan_hash', 'symbol', 'side')):
        raise ValueError('signal_identity_mismatch')
    if any(source.get(k) != row.get(k) for k in ('plan_hash', 'symbol', 'side')):
        raise ValueError('source_identity_mismatch')
    entry = owner['entry_order']
    symbol, side = row['symbol'], row['side']
    if entry['symbol'] != symbol or entry['status'] != 'FILLED' or entry['side'] != ('BUY' if side == 'long' else 'SELL'):
        raise ValueError('entry_identity_mismatch')
    sign = D(1 if side == 'long' else -1)
    fill, qty = D(entry['avgPrice']), D(entry['executedQty'])
    stop, target, reference = (D(plan[k]) for k in ('stop_price', 'target_price', 'entry_reference'))
    if D(owner['original_stop_price']) != stop:
        raise ValueError('original_stop_mismatch')
    risk = sign * (fill - stop)
    if risk <= 0 or qty <= 0:
        raise ValueError('initial_risk_invalid')
    history = owner.get('protection_history')
    history_basis = 'protection_history'
    if history is None:
        # Older CLOSED owner schema retained the exact initial verified pair,
        # not a history list. Never infer protection from signal prices.
        history = owner.get('verified_protection')
        history_basis = 'legacy_verified_protection'
    if not isinstance(history, list) or not history:
        raise ValueError('initial_protection_history_missing')
    def initial(prefix):
        expected = protection_client_id(prefix.rstrip('_'), symbol, plan['plan_hash'][:12])
        matches = [r for r in history if r.get('clientAlgoId') == expected]
        if not matches:
            raise ValueError('initial_protection_history_missing')
        for r in matches:
            if r['symbol'] != symbol or r['side'] != ('SELL' if side == 'long' else 'BUY') or D(r['quantity']) != qty:
                raise ValueError('protection_identity_mismatch')
        prices = {D(r['triggerPrice']) for r in matches}
        if len(prices) != 1:
            raise ValueError('initial_protection_conflict')
        return prices.pop()
    emitted_stop, emitted_tp = initial('v4stop_'), initial('v4tp1_')
    exits = owner.get('exit_orders')
    exit_basis = 'exit_orders'
    if exits is None:
        exits = [owner['exit_order']] if isinstance(owner.get('exit_order'), dict) else []
        exit_basis = 'legacy_single_exit_order'
    if not isinstance(exits, list) or not exits:
        raise ValueError('exit_history_missing')
    if len({r['orderId'] for r in exits}) != len(exits):
        raise ValueError('duplicate_exit')
    for r in exits:
        if r['symbol'] != symbol or r['status'] != 'FILLED' or r['side'] != ('SELL' if side == 'long' else 'BUY'):
            raise ValueError('exit_identity_mismatch')
    if sum((D(r['executedQty']) for r in exits), D(0)) != qty:
        raise ValueError('exit_quantity_mismatch')
    exit_price = sum((D(r['avgPrice']) * D(r['executedQty']) for r in exits), D(0)) / qty
    gross_r = sign * (exit_price - fill) / risk
    net_r = D(row['net_pnl_usdt']) / (risk * qty)
    raw_target_r = sign * (target - fill) / risk
    emitted_target_r = sign * (emitted_tp - fill) / risk
    reference_risk = sign * (reference - stop)
    if reference_risk <= 0:
        raise ValueError('reference_risk_invalid')
    result = dict(candidate=row['successor_candidate_id'], symbol=symbol, side=side, outcome=row['outcome'],
        reference_target_r=str(sign*(target-reference)/reference_risk),
        filled_raw_target_r=str(raw_target_r), emitted_target_r=str(emitted_target_r),
        target_rounding_loss_r=str(raw_target_r-emitted_target_r),
        stop_tightening_r=str(sign*(emitted_stop-stop)/risk),
        entry_geometry_change_r=str(raw_target_r-sign*(target-reference)/reference_risk),
        gross_exit_r=str(gross_r), net_exit_r=str(net_r),
        accounting_drag_r=str(gross_r-net_r),
        tp_exit_vs_emitted_r=str(emitted_target_r-gross_r) if row['outcome']=='tp1' else None,
        initial_risk_usdt=str(risk*qty), exit_price=str(exit_price),
        source_entry=str(reference), filled_entry=str(fill), raw_stop=str(stop),
        emitted_stop=str(emitted_stop), raw_target=str(target), emitted_target=str(emitted_tp),
        protection_evidence_basis=history_basis, exit_evidence_basis=exit_basis)
    # The PL order linked to an actual exit, not the last observed trailing level.
    if row['outcome'] == 'profit_lock':
        ids = {r['clientOrderId'] for r in exits}
        matched = [r for r in history if r.get('clientAlgoId') in ids]
        prices = {D(r['triggerPrice']) for r in matched}
        if len(prices) == 1:
            trigger = prices.pop()
            result.update(pl_trigger_r=str(sign*(trigger-fill)/risk),
                pl_exit_vs_trigger_r=str(sign*(trigger-exit_price)/risk))
        else:
            result['pl_trigger_unavailable'] = True
    return result


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        groups['all'].append(r)
        groups[r['outcome']].append(r)
        if r.get('chosen_boundary_confirmed') and r.get('route') == 'CLOSED_5M_BREAKOUT':
            groups['confirmed_firstbreak'].append(r)
            groups['confirmed_firstbreak_'+r['outcome']].append(r)
    output = {}
    for name, group in groups.items():
        stats = {'count': len(group)}
        for key in ('reference_target_r', 'filled_raw_target_r', 'emitted_target_r',
                    'target_rounding_loss_r', 'stop_tightening_r', 'entry_geometry_change_r',
                    'gross_exit_r', 'net_exit_r', 'accounting_drag_r',
                    'tp_exit_vs_emitted_r', 'pl_trigger_r', 'pl_exit_vs_trigger_r'):
            values = [D(r[key]) for r in group if r.get(key) is not None]
            if values:
                stats[key] = dict(n=len(values), mean=str(sum(values,D(0))/len(values)), median=str(median(values)))
        output[name] = stats
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ('inventory', 'features', 'ledger', 'output'):
        parser.add_argument(k, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError('new_output_required')
    raw = args.inventory.read_bytes(); feature_raw = args.features.read_bytes()
    if max(len(raw),len(feature_raw)) > 32*1024**2:
        raise ValueError('cold_bound')
    inventory, features = json.loads(raw), json.loads(feature_raw)
    feature_index = {r['candidate']:r for r in features['rows']}
    rows, unavailable = [], []
    with closing(sqlite3.connect(args.ledger.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        for row in inventory['rows']:
            saved = db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(row['successor_candidate_id'],)).fetchone()
            try:
                if not saved or saved[0] != 'CLOSED':
                    raise ValueError('closed_owner_missing')
                result = measure(row,json.loads(saved[1]))
                feature = feature_index.get(result['candidate'])
                if feature is not None:
                    if feature['symbol']!=result['symbol'] or feature['side']!=result['side'] or feature['outcome']!=result['outcome'] or D(feature['net'])!=D(row['net_pnl_usdt']):
                        raise ValueError('feature_identity_mismatch')
                    result.update(chosen_boundary_confirmed=feature['chosen_boundary_confirmed'],route=feature['route'])
                rows.append(result)
            except (ValueError,KeyError) as exc:
                unavailable.append(dict(candidate=row['successor_candidate_id'],reason=str(exc)))
    report = dict(rows=rows,unavailable=unavailable,groups=summarize(rows),
        inventory_sha256=hashlib.sha256(raw).hexdigest(),features_sha256=hashlib.sha256(feature_raw).hexdigest(),
        evidence_scope='STORED_OWNER_AND_INITIAL_PROTECTION_NOT_EXCHANGE_REAUTHENTICATION',
        financial_writes=0,exchange_requests=0,economic_validation=False,
        accounting_drag_definition='AVGPRICE_DERIVED_GROSS_MINUS_REPORTED_NET_NOT_FEE_ONLY',
        risk_basis='UNROUNDED_ORIGINAL_STOP_MATCHING_PREVIOUS_PAYOFF_REPORT')
    with args.output.open('x',encoding='utf-8') as stream:
        json.dump(report,stream,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k!='rows'}))


if __name__ == '__main__':
    main()

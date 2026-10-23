"""Cold reconciliation of stored admission allowances versus recorded fees.

Neither allowance is an expectancy forecast or a promised realized cost.
Public estimates include book-walk plus fees; funding is reported separately.
No exchange requests, runtime imports, fitting or authority changes.
"""
import argparse
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

from tools.analyze_successor_latest_cash_execution import inspect


def number(value):
    value = D(str(value))
    if not value.is_finite():
        raise ValueError('nonfinite_cost')
    return value


def reconcile(review, snapshot):
    if review['actual_new_count'] != len(review['rows']):
        raise ValueError('incomplete_review')
    original = {r['successor_candidate_id']: r for r in snapshot['new_rows']}
    seen, rows = set(), []
    for recorded in review['rows']:
        cid = recorded['candidate']
        if cid in seen:
            raise ValueError('duplicate_candidate')
        seen.add(cid)
        owner = snapshot['new_owners'][cid]
        # Rebuild the entire existing cash/plan/bracket proof, not just symbols.
        if inspect(original[cid], owner) != recorded:
            raise ValueError('cash_review_owner_mismatch')
        plan = owner['intent']['successor_signal_plan']
        qty = number(owner['entry_order']['executedQty'])
        reserve = number(owner['cost_allowance_usdt'])
        fee = number(recorded['commission'])
        cost_r = number(plan['estimated_public_cost_r'])
        risk = abs(number(plan['entry_reference']) - number(plan['stop_price'])) * qty
        if min(reserve, fee, cost_r) < 0 or risk <= 0:
            raise ValueError('invalid_cost_or_signal_risk')
        public = cost_r * risk
        rows.append(dict(candidate=cid, symbol=recorded['symbol'], side=recorded['side'],
            outcome=recorded['outcome'], gross=recorded['gross'], net=recorded['net'],
            recorded_commission=str(fee), stored_demo_allowance=str(reserve),
            public_total_cost_estimate_at_filled_quantity=str(public),
            commission_exceeds_stored_allowance=fee > reserve,
            commission_exceeds_public_total_estimate=fee > public,
            funding_asof_cash=recorded['funding_asof_cash']))
    groups = {}
    for side in ('ALL', 'long', 'short'):
        members = [r for r in rows if side == 'ALL' or r['side'] == side]
        sums = {key: str(sum((number(r[key]) for r in members), D(0))) for key in
                ('gross', 'net', 'recorded_commission', 'stored_demo_allowance',
                 'public_total_cost_estimate_at_filled_quantity')}
        groups[side] = dict(count=len(members), **sums,
            commission_exceeds_stored_allowance=sum(r['commission_exceeds_stored_allowance'] for r in members),
            commission_exceeds_public_total_estimate=sum(r['commission_exceeds_public_total_estimate'] for r in members),
            zero_recorded_commission=sum(number(r['recorded_commission']) == 0 for r in members),
            funding_known_count=sum(r['funding_asof_cash'] is not None for r in members),
            funding_asof_cash=str(sum((number(r['funding_asof_cash']) for r in members
                                      if r['funding_asof_cash'] is not None), D(0))))
    return dict(rows=rows, groups=groups, captured_at=snapshot['captured_at'],
        stored_allowance_allocation_hash_independently_rebuilt=False,
        fees_canonical_not_new_signed_settlement_audit=True,
        total_forecast_contains_book_cost_not_fee_only=True,
        public_estimate_quantity_rescaled_not_original_selected_notional=True,
        actual_total_slippage_cost_reconciled=False, funding_is_separate_asof_not_final=True,
        economic_advantage_proved=False, exchange_requests=0, financial_writes=0,
        runtime_authority='NONE')


def main():
    parser = argparse.ArgumentParser()
    for name in ('review', 'snapshot', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    raw = {name: getattr(args, name).read_bytes() for name in ('review', 'snapshot')}
    review, snapshot = (json.loads(raw[name]) for name in ('review', 'snapshot'))
    if review['input_sha256']['current'] != hashlib.sha256(raw['snapshot']).hexdigest():
        raise ValueError('snapshot_parent_hash')
    result = reconcile(review, snapshot)
    result['input_sha256'] = {k: hashlib.sha256(v).hexdigest() for k, v in raw.items()}
    result['implementation_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x', encoding='utf-8') as out:
        json.dump(result, out, sort_keys=True, indent=2)
    print(json.dumps(result['groups']))


if __name__ == '__main__':
    main()

"""One frozen canonical clock, 204 fixed owners, no sizing counterfactual."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

from tools.attribute_successor_risk_weights import measure, decompose

PINS = {
    'successor_native_owner_snapshot_20261011_v1.json':
        '3a1d056f8143d9d22de052bca172a2b40d7bf911370939a748928cc4544e87eb',
    'successor_native_owner_lineage_20261011_v1.json':
        '4e09fbf05e604f4e65e90ff2c56c4582288c510ca12f4ff9252e3f986e429bf5',
    'successor_context_followup_closures_20261011_v1.json':
        '7555af43c6b31e9bf5f265e8d0096221b0cf38e44540c2aa48003c5bfa6e09f5',
    'successor_context_followup_canonical_20261011_v1.json':
        'd2f0d5096b9cbeed9b6f0b33ba95765f94aeeead60b64945829107008d23d592',
}


def assemble(canonical, baseline, original_owners, extra):
    if canonical['parity']['ok'] is not True:
        raise ValueError('canonical_parity_required')
    ids = {r['candidate'] for r in baseline['rows'] if r['original170_member']}
    extras = {r['successor_candidate_id'] for r in extra['rows']}
    if len(ids) != 170 or len(extras) != 34 or ids.intersection(extras):
        raise ValueError('fixed_population_mismatch')
    owners = {r['candidate']: r['payload'] for r in original_owners['rows']
              if r['candidate'] in ids}
    if len(owners) != 170:
        raise ValueError('original_owner_missing')
    owners.update(extra['owners'])
    selected = {}
    for row in canonical['closed_trades']:
        cid = row.get('successor_candidate_id')
        if cid not in ids | extras:
            continue
        if cid in selected:
            raise ValueError('duplicate_canonical_candidate')
        if row.get('evaluation_eligible') is not True or row['status'] != 'closed':
            raise ValueError('not_clean_closed')
        selected[cid] = row
    if set(selected) != ids | extras:
        raise ValueError('canonical_member_missing')
    rows = []
    for cid in sorted(selected):
        row, owner = selected[cid], owners[cid]
        plan, fill = owner['intent']['source_plan'], owner['entry_order']
        if (plan['candidate_id'] != cid or plan['plan_hash'] != row['plan_hash']
                or plan['symbol'] != row['symbol'] or plan['side'] != row['side']
                or fill['symbol'] != row['symbol']
                or fill['status'] not in ('FILLED', 'EXPIRED', 'CANCELED')
                or owner['intent'].get('fill_verified') is not True
                or D(fill['executedQty']) <= 0
                or fill['side'] != ('BUY' if row['side'] == 'long' else 'SELL')
                or D(fill['executedQty']) != D(row['qty'])
                or D(fill['avgPrice']) != D(row['entry_price'])):
            raise ValueError('owner_fill_identity_mismatch:' + cid)
        measured = measure(dict(row, cohort='original170' if cid in ids else 'additional34'),
            plan['initial_stop'], source='PINNED_OWNER_INITIAL_STOP_AND_CANONICAL_RECORDED_FILL')
        risk = D(measured['initial_risk'])
        gross, commission, net = (D(row[k]) for k in
            ('realized_pnl_usdt', 'commission_usdt', 'net_pnl_usdt'))
        residual = net - gross + commission
        measured.update(gross=str(gross), commission=str(commission),
            gross_r=str(gross/risk), commission_r=str(commission/risk),
            other_net_adjustment=str(residual), opened_at=row['opened_at'],
            closed_at=row['closed_at'], plan_hash=row['plan_hash'])
        measured['entry_order_terminal_status'] = fill['status']
        funding = row.get('funding_reconciliation', {})
        measured['funding_asof_only'] = funding
        measured['policy_sha256'] = owner['intent']['successor_signal_plan']['entry_policy_sha256']
        rows.append(measured)
    groups = []
    for cohort in ('original170', 'additional34', 'all204'):
        for side in ('all', 'long', 'short'):
            chosen = [r for r in rows if (cohort == 'all204' or r['cohort'] == cohort)
                      and (side == 'all' or r['side'] == side)]
            group = dict(cohort=cohort, side=side, **decompose(chosen))
            group.update(sum_gross_r=str(sum((D(r['gross_r']) for r in chosen), D(0))),
                sum_commission_r=str(sum((D(r['commission_r']) for r in chosen), D(0))),
                gross_cash_total=str(sum((D(r['gross']) for r in chosen), D(0))),
                commission_cash_total=str(sum((D(r['commission']) for r in chosen), D(0))),
                other_adjustment_total=str(sum((D(r['other_net_adjustment']) for r in chosen), D(0))))
            groups.append(group)
    return dict(rows=rows, groups=groups,
        canonical_updated_at=canonical['updated_at'], canonical_parity=canonical['parity'],
        policy_counts=dict(Counter(r['policy_sha256'] for r in rows)),
        runtime_authority='NONE', financial_writes=0, exchange_requests=0,
        economic_validation=False, population='FIXED_170_PLUS_34_NOT_ALL_CURRENT_ENGINE_TRADES',
        funding_role='SEPARATE_ASOF_NOT_FINAL_SETTLEMENT_OR_CANONICAL_NET_REPLACEMENT',
        scope='OBSERVED_RISK_WEIGHTING_IDENTITY_NOT_EQUAL_RISK_PORTFOLIO_OR_POLICY_EDGE')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sources = {}
    for name, pin in PINS.items():
        data = (args.source_dir/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != pin:
            raise ValueError('source_checksum:' + name)
        sources[name] = json.loads(data)
    result = assemble(sources['successor_context_followup_canonical_20261011_v1.json'],
        sources['successor_native_owner_lineage_20261011_v1.json'],
        sources['successor_native_owner_snapshot_20261011_v1.json'],
        sources['successor_context_followup_closures_20261011_v1.json'])
    result['source_hashes'] = PINS
    result['implementation_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x', encoding='utf-8', newline='\n') as output:
        json.dump(result, output, sort_keys=True, indent=2)
    print(json.dumps(dict(groups=[{k:g[k] for k in ('cohort', 'side', 'n', 'actual_net',
        'sum_observed_net_r', 'sum_gross_r', 'sum_commission_r', 'risk_return_covariance_term')}
        for g in result['groups']], policy_counts=result['policy_counts'])))


if __name__ == '__main__':
    main()

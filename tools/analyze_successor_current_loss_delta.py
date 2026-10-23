"""Validate a frozen closure delta without changing execution policy."""
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.successor_entry_cash_identity import verify as entry_cash_identity

NATIVE = 'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'


def analyze(snapshot, baseline):
    if snapshot['canonical_parity']['ok'] is not True:
        raise ValueError('canonical_parity')
    if snapshot['baseline_changes']:
        raise ValueError('baseline_changed')
    if snapshot['native_sha256'] != NATIVE:
        raise ValueError('native_drift')
    prior = baseline['rows']
    ids = {r['candidate'] for r in prior}
    if len(ids) != len(prior) or len(prior) != snapshot['baseline_count']:
        raise ValueError('baseline_membership')
    rows = snapshot['new_rows']
    new_ids = {r['successor_candidate_id'] for r in rows}
    if len(new_ids) != len(rows) or ids & new_ids:
        raise ValueError('delta_membership')
    if len(rows) != snapshot['new_count'] or len(prior)+len(rows) != snapshot['all_eligible_successor_count']:
        raise ValueError('cohort_count')
    if set(snapshot['new_owners']) != new_ids:
        raise ValueError('owner_membership')
    result = []
    for row in sorted(rows, key=lambda r: r['successor_candidate_id']):
        cid = row['successor_candidate_id']
        owner = snapshot['new_owners'][cid]
        intent = owner['intent']
        source = intent['source_plan']
        signal = intent['successor_signal_plan']
        fill = owner['entry_order']
        if intent.get('fill_verified') is not True:
            raise ValueError('unverified_fill')
        for key, value in [('candidate_id', cid), ('plan_hash', row['plan_hash']),
                           ('symbol', row['symbol']), ('side', row['side'])]:
            if source[key] != value or signal[key] != value:
                raise ValueError('owner_identity')
        qty, entry = D(str(row['qty'])), D(str(row['entry_price']))
        cash_proof=entry_cash_identity(row,fill)
        stop = D(str(owner['original_stop_price']))
        if qty <= 0 or entry <= 0 or stop <= 0:
            raise ValueError('invalid_geometry')
        if (row['side'] == 'long' and stop >= entry) or (row['side'] == 'short' and stop <= entry):
            raise ValueError('stop_side')
        if row['side'] not in ('long', 'short'):
            raise ValueError('invalid_side')
        risk = abs(entry-stop)*qty
        gross, fees, net = (D(str(row[k])) for k in ('realized_pnl_usdt', 'commission_usdt', 'net_pnl_usdt'))
        if gross-fees != net:
            raise ValueError('unexplained_net_adjustment')
        result.append(dict(candidate=cid, symbol=row['symbol'], side=row['side'],
            outcome=row['outcome'], opened_at=row['opened_at'], closed_at=row['closed_at'],
            gross=str(gross), commission=str(fees), net=str(net), initial_risk=str(risk),
            net_r=str(net/risk), policy_sha256=signal['entry_policy_sha256'],
            source_evidence_id=signal['source_evidence_id'],entry_cash_identity=cash_proof))
    delta_net = sum((D(r['net']) for r in result), D(0))
    if delta_net != D(snapshot['new_net']):
        raise ValueError('delta_net')
    baseline_net = sum((D(r['net']) for r in prior), D(0))
    return dict(baseline_count=len(prior), new_count=len(result), total_count=len(prior)+len(result),
        baseline_net=str(baseline_net), new_net=str(delta_net), total_net=str(baseline_net+delta_net),
        new_rows=result, native_sha256=NATIVE, runtime_authority='NONE',
        current_exchange_protection_verified=False, economic_cure='OPEN')


def main():
    stage = Path('/tmp/successor_impulse_origin_20261010')
    names = ('successor_current_loss_delta_20261011T2010_v2.json',
             'successor_same_asof_risk_204_20261011_v2.json')
    raw = [(stage/name).read_bytes() for name in names]
    result = analyze(*(json.loads(b) for b in raw))
    result['input_pins'] = {n: hashlib.sha256(b).hexdigest() for n, b in zip(names, raw)}
    result['implementation_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    target = stage/'successor_current_loss_delta_review_20261011_v1.json'
    with target.open('x', encoding='utf-8') as out:
        json.dump(result, out, sort_keys=True, indent=2)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()

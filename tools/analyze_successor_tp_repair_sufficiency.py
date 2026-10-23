"""Cold hindsight upper scenario; not an implementable policy or fill simulation."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path


def analyze(geometry, audit):
    rows = geometry['rows']
    n, missing = len(rows), len(geometry['unavailable'])
    if (n, missing) not in ((95, 5), (100, 0)):
        raise ValueError('original_100_cohort_required')
    keys = [r['candidate'] for r in rows]
    if len(set(keys)) != n:
        raise ValueError('duplicate_candidate')
    expected = Counter(stop=49, profit_lock=31, tp1=15) if n == 95 else Counter(stop=52, profit_lock=32, tp1=16)
    if Counter(r['outcome'] for r in rows) != expected:
        raise ValueError('declared_outcomes_required')
    linked = audit['rows']
    if len(linked) != 6 or len({r['candidate'] for r in linked}) != 6:
        raise ValueError('six_authenticated_cases_required')
    by_id = {r['candidate']: r for r in rows}
    for r in linked:
        original = by_id.get(r['candidate'])
        if (not original or original['outcome'] != 'tp1'
                or original['symbol'] != r['symbol'] or original['side'] != r['side']
                or r['state'] != 'EXACT_DEMO_LINKED_EXIT'
                or not r['check']['actual_algo_exit_link_proven']):
            raise ValueError('exact_authenticated_identity_required')
    measured = []
    for r in rows:
        risk, gross, net, target = (D(r[k]) for k in
            ('initial_risk_usdt', 'gross_exit_r', 'net_exit_r', 'emitted_target_r'))
        if not all(x.is_finite() for x in (risk, gross, net, target)) or risk <= 0:
            raise ValueError('finite_positive_risk_required')
        # Optimistic: improve only already-TP winners, never reduce a favorable
        # fill; preserve actual stops/PL and accounting drag. Deliberate hindsight.
        uplift = max(D(0), target-gross)*risk if r['outcome'] == 'tp1' else D(0)
        measured.append(dict(candidate=r['candidate'], symbol=r['symbol'], side=r['side'],
            outcome=r['outcome'], actual_net_usdt=str(net*risk),
            optimistic_tp_only_uplift_usdt=str(uplift),
            optimistic_net_usdt=str(net*risk+uplift)))
    groups = []
    for side in ('all', 'long', 'short'):
        selected = [r for r in measured if side == 'all' or r['side'] == side]
        groups.append(dict(side=side, count=len(selected), **{
            k: str(sum((D(r[k]) for r in selected), D(0))) for k in
            ('actual_net_usdt', 'optimistic_tp_only_uplift_usdt', 'optimistic_net_usdt')}))
    return dict(rows=measured, groups=groups, source_denominator=100,
        known_owner_count=n, unknown_owner_count=missing,
        scope='HINDSIGHT_TP_ONLY_OPTIMISTIC_SCENARIO_NOT_POLICY_OR_FILL_SIMULATION',
        unknown_owners=geometry['unavailable'], accounting_drag='ACTUAL_UNCHANGED_NOT_HYPOTHETICAL_FEES',
        economic_validation=False, financial_writes=0, exchange_requests=0,
        conclusion='TP_ONLY_REPAIR_INSUFFICIENT_FOR_KNOWN_COHORT' if
        D(groups[0]['optimistic_net_usdt']) < 0 else 'INSUFFICIENT_TO_INFER_REAL_POLICY_EDGE')


def main():
    p = argparse.ArgumentParser()
    for name in ('geometry', 'audit', 'output'):
        p.add_argument('--'+name, type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        raise ValueError('immutable_output_exists')
    raw = {k: getattr(args, k).read_bytes() for k in ('geometry', 'audit')}
    report = analyze(*(json.loads(raw[k]) for k in ('geometry', 'audit')))
    report['input_sha256'] = {k: hashlib.sha256(v).hexdigest() for k, v in raw.items()}
    report['implementation_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2, allow_nan=False)
    print(json.dumps(dict(groups=report['groups'], conclusion=report['conclusion'])))


if __name__ == '__main__':
    main()

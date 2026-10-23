"""Cold exact-owner funding attribution. No network or canonical-ledger writes."""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from execution_layer_v4.src.successor_funding_projection import (
    amount, index_receipt, project, timestamp,
)

FROZEN_INPUT_SHA256 = {
    'snapshot': 'd33b51ae7bf2976a26a5459883125b459f68d4ba803725e0b95d5b8ba02fd15f',
    'funding': '28f9d152755b72eede73049cdf992bf8fe6574dfd2c7221dd5a497ad8edeec97',
    'selection': 'bf1b1a7bd690fbf473caf3459ab820a26afe54d525cdfe67835a74cce47979c6',
}


def summarize(rows):
    verified = [r for r in rows if r['funding_status'] == 'RECONCILED_AS_OF']
    return dict(
        count=len(rows), verified_count=len(verified), unknown_count=len(rows)-len(verified),
        outcomes=dict(Counter(r['outcome'] for r in rows)),
        canonical_gross=str(sum((amount(r['gross']) for r in rows), Decimal(0))),
        canonical_commission=str(sum((amount(r['commission']) for r in rows), Decimal(0))),
        canonical_net_excluding_funding=str(sum((amount(r['canonical_net']) for r in rows), Decimal(0))),
        verified_subset_canonical_net=str(sum((amount(r['canonical_net']) for r in verified), Decimal(0))),
        verified_subset_funding_cash=str(sum((amount(r['funding_cash']) for r in verified), Decimal(0))),
        verified_subset_net_including_funding=str(sum((amount(r['net_with_funding']) for r in verified), Decimal(0))),
        whole_cohort_net_including_funding=(str(sum((amount(r['net_with_funding']) for r in verified), Decimal(0)))
                                           if len(verified) == len(rows) else None),
        final_settlement=False,
    )


def analyze(rows, receipt, *, observation_asof_ms):
    """Validate at the explicitly frozen receipt clock, not the current wall clock.

    Reuse production's exact ID/symbol/plan/quantity/time join; missing or rejected
    joins stay UNKNOWN. Existing display projections are discarded only in the
    private copy so an old projection cannot masquerade as a successful new join.
    """
    index, receipt_asof = index_receipt(receipt, observation_asof_ms)
    if receipt_asof != observation_asof_ms:
        raise ValueError('exact_frozen_receipt_clock_required')
    if not isinstance(rows, list) or not rows or len(rows) > 10000:
        raise ValueError('nonempty_bounded_cohort_required')
    ids = [r.get('successor_candidate_id') for r in rows]
    if any(not isinstance(cid, str) or not cid for cid in ids) or len(set(ids)) != len(ids):
        raise ValueError('unique_canonical_candidate_required')
    output = []
    for original in rows:
        if original.get('status') != 'closed' or original.get('evaluation_eligible') is not True:
            raise ValueError('eligible_closed_cohort_required')
        if (timestamp(original.get('closed_at')) is None
                or timestamp(original['closed_at']) > receipt_asof):
            raise ValueError('closed_after_receipt_or_bad_clock')
        net = amount(original['net_pnl_usdt'])
        if amount(original['realized_pnl_usdt']) - amount(original['commission_usdt']) != net:
            raise ValueError('canonical_cash_equation_mismatch')
        row = {k: v for k, v in original.items() if k != 'funding_reconciliation'}
        projected = project(row, index, receipt_asof)
        funding = projected.get('funding_reconciliation')
        output.append(dict(
            candidate=original['successor_candidate_id'], symbol=original['symbol'],
            side=original['side'], outcome=original['outcome'], canonical_net=str(net),
            gross=str(amount(original['realized_pnl_usdt'])),
            commission=str(amount(original['commission_usdt'])),
            funding_status='RECONCILED_AS_OF' if funding else 'UNKNOWN_EXACT_OWNER_JOIN',
            funding_cash=funding['funding_cash_flow_usdt'] if funding else None,
            net_with_funding=funding['net_including_funding_asof_usdt'] if funding else None,
            transaction_ids=funding['transaction_ids'] if funding else None,
            entry_time_join_basis=funding['entry_time_join_basis'] if funding else None,
        ))
    return dict(
        schema_version='SuccessorFrozenFundingLossAttributionV1',
        observation_asof_ms=observation_asof_ms,
        freshness_claim='HISTORICAL_AS_OF_ONLY_NOT_CURRENT_OR_FINAL_SETTLEMENT',
        summary=summarize(output),
        by_side={side: summarize([r for r in output if r['side'] == side]) for side in ('long', 'short')},
        by_outcome={name: summarize([r for r in output if r['outcome'] == name])
                    for name in sorted({r['outcome'] for r in output})},
        rows=output, canonical_rows_changed=False, exchange_requests=0,
        financial_writes=0, runtime_changes=0, economic_cure='NOT_ESTABLISHED',
    )


def main():
    parser = argparse.ArgumentParser()
    for name in ('snapshot', 'funding', 'selection', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    raw = {}
    for name in ('snapshot', 'funding', 'selection'):
        path = getattr(args, name)
        if path.stat().st_size > 16*1024*1024:
            raise ValueError('input_bound')
        raw[name] = path.read_bytes()
        if hashlib.sha256(raw[name]).hexdigest() != FROZEN_INPUT_SHA256[name]:
            raise ValueError('frozen_input_pin_mismatch:'+name)
    snapshot, receipt, selection = (json.loads(raw[k]) for k in ('snapshot', 'funding', 'selection'))
    if snapshot['canonical_parity']['ok'] is not True or snapshot['baseline_changes']:
        raise ValueError('canonical_snapshot_integrity')
    cohort = snapshot['new_rows']
    if (len(cohort) != snapshot['new_count'] or len(cohort) != 357
            or snapshot['baseline_count'] != 204 or snapshot['all_eligible_successor_count'] != 561):
        raise ValueError('snapshot_delta_count')
    chosen = [r['candidate'] for r in selection['rows']]
    if len(chosen) != 14 or len(set(chosen)) != 14 or selection['count'] != 14:
        raise ValueError('original_whole14_selection_required')
    selected = [r for r in cohort if r['successor_candidate_id'] in set(chosen)]
    if len(selected) != 14:
        raise ValueError('selected_member_missing')
    asof = receipt['window_end_ms']
    result = dict(
        whole14=analyze(selected, receipt, observation_asof_ms=asof),
        subsequent357=analyze(cohort, receipt, observation_asof_ms=asof),
        population_scope='FROZEN14_AND_357_DELTA_NOT_ALL561_OR_ALL_ACCOUNT_OWNERS',
        input_sha256={k: hashlib.sha256(v).hexdigest() for k, v in raw.items()},
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        projection_sha256=hashlib.sha256(Path(project.__code__.co_filename).read_bytes()).hexdigest(),
    )
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
    print(json.dumps({k: result[k]['summary'] for k in ('whole14', 'subsequent357')}, sort_keys=True))


if __name__ == '__main__':
    main()

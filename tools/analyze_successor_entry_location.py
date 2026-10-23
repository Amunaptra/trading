"""Frozen natural signal location; descriptive, not admission or stop planning."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from statistics import median


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def location(owner, reference, signal_close):
    if owner is None:
        return dict(status='NO_OBSERVED_OWNER', consumed_fraction=None,
                    beyond_boundary_fraction=None)
    if owner['side'] not in ('long', 'short'):
        raise ValueError('invalid_side')
    if any(owner[t]['confirmed_at'] > signal_close for t in ('origin', 'boundary')):
        raise ValueError('future_owner_confirmation')
    if owner['first_cross'] > signal_close:
        raise ValueError('future_owner_birth')
    sign = D(1 if owner['side'] == 'long' else -1)
    price, origin, boundary = (D(str(v)) for v in
                              (reference, owner['origin']['price'], owner['boundary']['price']))
    if not all(v.is_finite() and v > 0 for v in (price, origin, boundary)):
        raise ValueError('invalid_price')
    span = sign * (boundary - origin)
    if span <= 0:
        raise ValueError('invalid_directional_span')
    consumed = sign * (price - origin) / span
    failed = owner.get('failed_at')
    if failed is not None and failed > signal_close:
        raise ValueError('future_owner_failure')
    return dict(status='FAILED_OWNER' if failed is not None else 'ACTIVE_OWNER',
                owner_id=owner['identity'], consumed_fraction=str(consumed),
                beyond_boundary_fraction=str(consumed - 1),
                directional_span=str(span), reference=str(price))


def analyze(hierarchy, sources):
    index = {}; dataset = {}
    for number, source in enumerate(sources, 1):
        for row in source['rows']:
            if row['candidate'] in index:
                raise ValueError('duplicate_candidate')
            index[row['candidate']] = row
            dataset[row['candidate']] = 'FROZEN_SOURCE_'+str(number)
    measured = [r for c in hierarchy['cohorts'] for r in c['rows']]
    unknown = [r for c in hierarchy['cohorts'] for r in c['unknown']]
    ids = [r['candidate'] for r in [*measured, *unknown]]
    if len(set(ids)) != len(ids) or set(ids) != set(index):
        raise ValueError('cohort_population_mismatch')
    rows = []
    for row in measured:
        original = index[row['candidate']]
        for key in ('symbol', 'side', 'outcome', 'net', 'cohort'):
            if row.get(key) != original.get(key):
                raise ValueError('cohort_metadata_conflict')
        p = original['pattern']; evidence = row['hierarchy']
        if evidence['parent']['observed_at'] != p['signal_close_time']:
            raise ValueError('hierarchy_signal_clock_mismatch')
        owners = dict(parent=evidence['parent']['leg'], child=evidence['child'])
        if any(o and o['side'] != row['side'] for o in owners.values()):
            raise ValueError('owner_side_conflict')
        metrics = {k: location(v, p['signal_reference'], p['signal_close_time'])
                   for k, v in owners.items()}
        rows.append(dict(candidate=row['candidate'], symbol=row['symbol'],
                         side=row['side'], outcome=row['outcome'], cohort=row.get('cohort'),
                         source_dataset=dataset[row['candidate']],
                         signal_close=p['signal_close_time'], signal_reference=p['signal_reference'],
                         price_location=metrics))
    groups = []
    for kind in ('parent', 'child'):
        keys = {(r['source_dataset'], r['cohort'] or 'source_cohort', r['side'], r['outcome'],
                 r['price_location'][kind]['status']) for r in rows}
        for key in sorted(keys):
            chosen = [r for r in rows if (r['source_dataset'], r['cohort'] or 'source_cohort', r['side'],
                      r['outcome'], r['price_location'][kind]['status']) == key]
            values = [D(r['price_location'][kind]['consumed_fraction']) for r in chosen
                      if r['price_location'][kind]['consumed_fraction'] is not None]
            groups.append(dict(owner_kind=kind, source_dataset=key[0], cohort=key[1], side=key[2], outcome=key[3],
                               status=key[4], n=len(chosen), measured=len(values),
                               median_consumed_fraction=str(median(values)) if values else None,
                               median_beyond_boundary_fraction=str(median(values)-1) if values else None))
    return dict(denominator=len(index), measured=len(rows), unknown=unknown, rows=rows,
                groups=groups, outcomes=dict(Counter(r['outcome'] for r in rows)),
                threshold_search=False, economic_validation=False, financial_writes=0,
                exchange_requests=0, runtime_authority='NONE', execution_authority='NONE',
                scope='SIGNAL_PRICE_LOCATION_NOT_FILLS_NOT_REMAINING_UPSIDE_OR_CAUSAL_EFFECT')


def main():
    p = argparse.ArgumentParser()
    for name in ('hierarchy', 'contract', 'output'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--sources', type=Path, nargs='+', required=True)
    a = p.parse_args()
    if any(path.stat().st_size > 32*1024**2 for path in [a.hierarchy, *a.sources]):
        raise ValueError('cold_input_bound')
    h = json.loads(a.hierarchy.read_bytes())
    if [sha(path) for path in a.sources] != h['natural_source_sha256']:
        raise ValueError('source_hash_mismatch')
    result = analyze(h, [json.loads(path.read_bytes()) for path in a.sources])
    result['source_hashes'] = dict(hierarchy=sha(a.hierarchy), contract=sha(a.contract),
                                 sources=[sha(path) for path in a.sources], runner=sha(Path(__file__)))
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2, allow_nan=False)
    print(json.dumps({k: v for k, v in result.items() if k not in ('rows', 'groups')}))


if __name__ == '__main__':
    main()

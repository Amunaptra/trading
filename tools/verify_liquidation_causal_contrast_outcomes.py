"""Independent CSV/float arithmetic cross-check; imports no evaluator helpers."""
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile

STAGE = Path('/tmp/liquidation_causal_contrast_20261016')


def main():
    path = STAGE / 'liquidation_causal_contrast_outcomes_20261016_v1.json'
    result = json.loads(path.read_bytes())
    facts = json.loads((STAGE / 'liquidation_causal_contrast_facts_20261016_v1.json').read_bytes())
    tails = {(r['symbol'], r['bin_start_ms']): r for r in facts['rows'] if r['status'] == 'OBSERVED_TAIL'}
    opens = {}
    for name, expected in result['price_file_sha256'].items():
        archive_path = Path(name)
        assert hashlib.sha256(archive_path.read_bytes()).hexdigest() == expected
        symbol = archive_path.parent.name
        with zipfile.ZipFile(archive_path) as archive:
            with archive.open(archive.namelist()[0]) as stream:
                for r in csv.DictReader(io.TextIOWrapper(stream)):
                    opens[symbol, int(r['open_time'])] = float(r['open'])
    settlements = {}
    for name, expected in result['funding_file_sha256'].items():
        payload = Path(name).read_bytes()
        assert hashlib.sha256(payload).hexdigest() == expected
        for line in payload.splitlines():
            r = json.loads(line)['record']; raw = r['raw_payload']
            if raw.get('rateType', 'Regular') == 'Regular':
                key = r['symbol'], int(raw['fundingTime'])
                pair = float(raw['fundingRate']), float(raw['markPrice'])
                assert key not in settlements or settlements[key] == pair
                settlements[key] = pair
    verified = censored = 0; seen = set()
    for row in result['rows']:
        key = row['symbol'], row['bin_start_ms'], row['horizon_hours']
        assert key not in seen; seen.add(key)
        f = tails[key[:2]]
        start = f['bin_start_ms'] + 40 * 60000
        end = start + row['horizon_hours'] * 3600000
        assert start == row['reference_ms'] and end == row['outcome_ms']
        assert row['group'] == f['oi_group'] + '/' + f['flow_state']
        if end >= facts['assessment_end_ms']:
            assert row['status'] == 'CENSORED'; censored += 1; continue
        assert row['status'] == 'PRICE_OBSERVED'
        entry = opens[row['symbol'], start]; exit_price = opens[row['symbol'], end]
        gross_cash = exit_price - entry
        assert abs(gross_cash / entry * 10000 - row['gross_bp']) < 1e-8
        funding_cash = sum(-rate * mark for (sym, t), (rate, mark) in settlements.items()
                           if sym == row['symbol'] and start < t <= end)
        assert abs(funding_cash / entry * 10000 - row['observed_funding_bp']) < 1e-8
        assert row['fully_net_bp'] is None
        for bp in (5, 10, 20):
            cost_cash = entry * bp / 10000 + exit_price * bp / 10000
            expected = (gross_cash - cost_cash) / entry * 10000
            assert abs(expected - row[f'price_minus_friction_{bp}bp']) < 1e-8
            assert abs(expected + funding_cash / entry * 10000 - row[f'observed_cash_adjusted_{bp}bp_NOT_FULLY_NET']) < 1e-8
        verified += 1
    assert len(seen) == len(tails) * 2
    for label, group in result['groups'].items():
        h, kind = label.split('/', 1)
        subset = [r for r in result['rows'] if r['horizon_hours'] == int(h[:-1]) and r['group'] == kind]
        for field, reported in group['fields'].items():
            values = [r[field] for r in subset if r.get(field) is not None]
            assert len(values) == reported['n']
            if values:
                assert abs(sum(values) / len(values) - reported['mean']) < 1e-8
                assert sum(v > 0 for v in values) == reported['positive']
    out = dict(outcome_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
               implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               verified_price_context_horizons=verified, censored_context_horizons=censored,
               all_contexts_and_three_friction_scenarios_verified=True,
               independent_csv_and_float_arithmetic=True, funding_completeness_proven=False)
    with (STAGE / 'liquidation_causal_contrast_independent_check_20261016_v1.json').open('x') as stream:
        json.dump(out, stream, indent=2)
    print(json.dumps(out))


if __name__ == '__main__':
    main()

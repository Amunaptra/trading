"""Bounded, hash-verified summary; observations are not portfolio trades."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(root):
    manifest = json.loads((root / 'manifest.json').read_bytes())
    if manifest['errors'] or not manifest['all_declared_symbols_completed']:
        raise ValueError('incomplete_declared_run')
    groups = defaultdict(Counter)
    first_count = raw_count = 0
    proofs = []
    for item in manifest['results']:
        path = root / (item['symbol'] + '.json')
        if path.stat().st_size > 64 * 1024**2 or digest(path) != item['sha256']:
            raise ValueError('result_size_or_hash_mismatch')
        result = json.loads(path.read_bytes())
        if len(result['rows']) != item['structural_candidates']:
            raise ValueError('candidate_count_mismatch')
        seen = set()
        for row in sorted(result['rows'], key=lambda x: x['signal_close_time']):
            identity = (row['symbol'], row['side'], row['decision_time'])
            first = identity not in seen
            seen.add(identity)
            raw_count += 1
            first_count += int(first)
            month = datetime.fromtimestamp(row['signal_close_time']/1000, timezone.utc).strftime('%Y-%m')
            for population in ('all_observations', 'first_eligible_per_hour_side') if first else ('all_observations',):
                for horizon, state in row['paths'].items():
                    for scope, label in (('overall', 'ALL'), ('month', month), ('symbol', row['symbol'])):
                        groups[(population, scope, label, row['side'], row['route'], int(horizon))][state] += 1
        proofs.append(dict(symbol=item['symbol'], result_sha256=item['sha256'],
            archives=len(result['archive_proof']), projection_samples=result['native_inventory_projection_parity_samples'],
            warmup_closed_hours=result['warmup_closed_hours'], first_measured_decision=result['first_measured_decision']))
    return dict(manifest_sha256=digest(root/'manifest.json'), source_manifest=manifest,
        raw_observations=raw_count, first_eligible_hour_side_observations=first_count, proofs=proofs,
        groups=[dict(population=k[0], scope=k[1], label=k[2], side=k[3], route=k[4], minutes=k[5], counts=dict(v))
                for k,v in sorted(groups.items())], economic_validation=False, portfolio_simulated=False,
        caveat='First observations still overlap across hours; 2R touch is not net PnL, fills or profit lock.',
        implementation_sha256=digest(Path(__file__)))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    result = summarize(a.root)
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
    print(json.dumps(dict(raw=result['raw_observations'], first=result['first_eligible_hour_side_observations'], sha256=digest(a.output))))


if __name__ == '__main__':
    main()

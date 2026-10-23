"""Replay only seven newly closed source decisions, preserving both winners."""
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_post_clock_sources_20261017 import analyze

BASE = Path('data_lake/research/successor_post_clock_delta_20261018_v1')
results = []
for day in ('2026-10-17', '2026-10-18'):
    raw = (BASE / ('heartbeat_delta_' + day + '.json')).read_bytes()
    capture = json.loads(raw)
    sources = json.loads((BASE / ('heartbeat_sources_' + day + '.json')).read_bytes())
    results.append(analyze(capture, sources, expected_count=len(capture['owners']),
                           input_pin=hashlib.sha256(raw).hexdigest()))
output = {'days': results, 'all_original_predicates_reproduced': all(r['all_original_predicates_reproduced'] for r in results),
          'new_closed_count': sum(r['count'] for r in results), 'exchange_requests': 0,
          'runtime_changes': 0, 'financial_writes': 0, 'economic_cure_established': False}
with (BASE / 'heartbeat_source_analysis_20261018T0245_v1.json').open('x') as f:
    json.dump(output, f, sort_keys=True, indent=2)
for day in results:
    for row in day['rows']:
        print(json.dumps({k:row[k] for k in ('symbol','side','outcome','route','source_predicates_reproduced',
            'actual_entry_minus_public_reference_directional_bps','minutes_after_context')}))

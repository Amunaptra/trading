"""Read-only startup membership and host-budget diagnosis."""
import json
from pathlib import Path
import time
from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
from research_lab.cpc_successor_v1.run_entry_feed_v2 import select_pilot

root = Path('/srv/ai-server/trading')
member = json.loads((root/'research_lab/config/cpc_successor_coverage_membership_capacity64.json').read_text())
with SharedPublicStore(root, readonly=True) as store:
    universe = store.state_get('public_universe')
_, limit = select_pilot(universe, 12, int(time.time()*1000))
print(json.dumps({'stored_weight_limit': member['host_weight_limit'], 'current_weight_limit': limit,
    'selected_missing_from_current_public': sorted(set(member['symbols'])-set(universe['symbols'])),
    'public_count': len(universe['symbols']), 'public_age_ms': int(time.time()*1000)-universe['received_at_ms'],
    'missing_raw_market_rows': [{k: row.get(k) for k in
        ('symbol', 'status', 'contractType', 'quoteAsset', 'onboardDate', 'deliveryDate')}
        for row in universe.get('raw_payload', {}).get('symbols', [])
        if row.get('symbol') in set(member['symbols'])-set(universe['symbols'])]}))

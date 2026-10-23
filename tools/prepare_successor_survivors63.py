"""Print a sealed proposal; never select replacement symbols or write live state."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import time


def proposal(parent, at):
    from research_lab.cpc_successor_v1.coverage_survivor63_contract import SELECTION, REMOVED, validate_survivor63
    value = deepcopy(parent)
    value.pop('membership_sha256')
    value['symbols'].remove(REMOVED)
    value['retained_symbols'].remove(REMOVED)
    value.update(selection=SELECTION, parent_membership_sha256=parent['membership_sha256'],
        removed_symbols=[REMOVED], exclusion_reason='PUBLIC_MARKET_SETTLING',
        selected_at_ms=at, membership_revision='SURVIVORS63_20261005',
        selection_evidence={'approved_exclusion_only': True, 'no_new_symbols': True})
    value['membership_sha256'] = hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
    validate_survivor63(value, parent)
    return value


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path.cwd())
    args = parser.parse_args()
    parent = json.loads((args.root/'research_lab/config/cpc_successor_coverage_membership_capacity64.json').read_text())
    print(json.dumps(proposal(parent, int(time.time()*1000)), indent=2))

"""Record owner drift without changing the original rollback evidence or approval."""
from datetime import datetime, timezone
from pathlib import Path
import json
from tools.deploy_successor_full_universe import ROOT, owners, sha, load, atomic

def main():
    backup = ROOT/'backups/successor_full_universe_20261005T221523Z'
    before = load(backup/'before.json')
    current = owners()
    original = before['owners']
    delta = {name: {'original': original.get(name), 'current': current.get(name)}
             for name in sorted(set(original)|set(current))
             if original.get(name) != current.get(name)}
    installed = load(backup/'installed.json')
    proof = dict(observed_at_utc=datetime.now(timezone.utc).isoformat(),
        original_backup=str(backup), original_before_sha256=sha(backup/'before.json'),
        original_owners=original, current_owners=current, owner_delta=delta,
        owners_unchanged=not delta, delta_cause='UNKNOWN_NOT_ATTRIBUTED',
        installed_hashes_match=all(sha(ROOT/name)==seal for name,seal in installed.items()),
        entries_enabled=load(ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json').get('orders_enabled'),
        original_baseline_modified=False, exchange_writes=0, other_project_actions=0,
        enable_authorized_by_this_observation=False)
    report=ROOT/'research_lab/reports'/('successor_full_owner_delta_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    if report.exists(): raise ValueError('new_report_required')
    atomic(report,proof)
    print(json.dumps(dict(report=str(report), owner_delta=delta,
        installed_hashes_match=proof['installed_hashes_match'], entries_enabled=proof['entries_enabled'])))

if __name__=='__main__':main()

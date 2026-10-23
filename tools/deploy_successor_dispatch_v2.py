"""Guarded additive installation; no container restarts or App recreation."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import tarfile

from tools.deploy_successor_operator_limits_v2_20261004 import owners,ROOT
from tools.deploy_successor_signal_handoff_v2_20261004 import sha

FILES=['execution_layer_v4/src/successor_reservations_v2.py',
    'execution_layer_v4/src/successor_v4_intent_v2.py','execution_layer_v4/src/successor_dispatch_v2.py',
    'execution_layer_v4/src/successor_demo_transport_v2.py','execution_layer_v4/successor_demo_gateway_v2.py',
    'execution_layer_v4/successor_demo_consumer_v2.py','execution_layer_v4/tests/test_successor_dispatch_v2.py',
    'tools/probe_successor_pooled_demo_v2.py','tools/deploy_successor_dispatch_v2.py',
    'tools/test_successor_demo_roundtrip_v2.py']
SEALED=['execution_layer_v4/config/settings.json','research_lab/config/cpc_successor_entry_window_v2.json',
    'research_lab/config/cpc_successor_coverage_membership_v2_1.json',
    'research_lab/config/cpc_successor_operator_limits_v2.json','execution_layer_v4/protect_position_once.py',
    'execution_layer_v4/profit_lock_mirror_once.py','execution_layer_v4/lifecycle_reconcile_once.py',
    'research_lab/cpc_successor_v1/run_coverage_feed_v2.py','execution_layer_v4/run_manage_once.sh']


def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['backup','install']);p.add_argument('--stage',type=Path);p.add_argument('--backup',type=Path);p.add_argument('--activation-backup',type=Path);a=p.parse_args()
    if a.mode=='backup':
        backup=ROOT/'backups'/('successor_dispatch_v2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));backup.mkdir(exist_ok=False)
        before=dict(owners=owners(),targets={n:sha(ROOT/n) for n in FILES},sealed={n:sha(ROOT/n) for n in SEALED})
        (backup/'before.json').write_text(json.dumps(before,indent=2))
        with tarfile.open(backup/'before.tar','w') as archive:
            for n in FILES:
                if (ROOT/n).is_file():archive.add(ROOT/n,arcname=n)
        print(json.dumps(dict(backup=str(backup))));return
    if not a.backup or a.backup.resolve().parent!=(ROOT/'backups').resolve():raise ValueError('exact_dispatch_backup_required')
    before=json.loads((a.backup/'before.json').read_text())
    allowed_manager=before['sealed']['execution_layer_v4/run_manage_once.sh']
    if a.activation_backup:
        if a.activation_backup.resolve().parent!=(ROOT/'backups').resolve():raise ValueError('exact_activation_backup_required')
        activation_before=json.loads((a.activation_backup/'before.json').read_text())
        activation_installed=json.loads((a.activation_backup/'installed.json').read_text())
        if activation_before['targets']['execution_layer_v4/run_manage_once.sh']!=allowed_manager:raise ValueError('manager_activation_lineage_conflict')
        allowed_manager=activation_installed['execution_layer_v4/run_manage_once.sh']
    expected=dict(before['sealed'],**{'execution_layer_v4/run_manage_once.sh':allowed_manager})
    if owners()!=before['owners'] or any(sha(ROOT/n)!=h for n,h in expected.items()):raise ValueError('protected_owner_or_source_drift')
    installed_path=a.backup/'installed.json'
    installed=json.loads(installed_path.read_text()) if installed_path.exists() else {}
    for n in FILES:
        if sha(ROOT/n)!=installed.get(n,before['targets'].get(n)) or not (a.stage/n).is_file():raise ValueError('concurrent_target_edit:'+n)
    for n in FILES:
        target=ROOT/n;target.parent.mkdir(parents=True,exist_ok=True)
        pending=target.with_suffix(target.suffix+'.dispatch-stage');shutil.copyfile(a.stage/n,pending);pending.replace(target)
        installed[n]=sha(target)
    installed_path.write_text(json.dumps(installed,indent=2));print(json.dumps(dict(installed=installed,sealed_unchanged=True,owners_unchanged=True)))


if __name__=='__main__':main()

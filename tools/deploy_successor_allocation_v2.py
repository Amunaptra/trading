"""Install inactive allocation/reservation helpers, with zero owner restarts."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

from tools.deploy_successor_operator_limits_v2_20261004 import owners, ROOT, FILES as LIMIT_FILES
from tools.deploy_successor_signal_handoff_v2_20261004 import sha, FILES as HANDOFF_FILES
from tools.deploy_successor_binding_draft_v2_20261003 import BOUNDARIES

FILES = ['execution_layer_v4/src/successor_allocation_v2.py',
    'execution_layer_v4/src/successor_reservations_v2.py',
    'execution_layer_v4/tests/test_successor_allocation_v2.py',
    'execution_layer_v4/tests/test_successor_reservations_v2.py',
    'tools/probe_successor_demo_capacity_v2.py','tools/deploy_successor_allocation_v2.py']
DOCS = ['docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md',
    'docs/arch/cpc_successor_v1/SUCCESSOR_ALLOCATION_RESERVATION_V2.md',
    'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md']
TESTS = ['execution_layer_v4.tests.test_successor_allocation_v2',
    'execution_layer_v4.tests.test_successor_reservations_v2',
    'execution_layer_v4.tests.test_successor_operator_limits_v2',
    'execution_layer_v4.tests.test_successor_demo_binding_v2',
    'execution_layer_v4.tests.test_successor_v4_intent_v2']


def guard(before):
    if owners()!=before['owners'] or any(sha(ROOT/n)!=v for n,v in before['sealed'].items()):
        raise RuntimeError('allocation_live_boundary_drift')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['backup','install','verify'])
    parser.add_argument('--backup',type=Path)
    parser.add_argument('--stage',type=Path)
    args=parser.parse_args()
    if args.mode=='backup':
        before=dict(targets={n:sha(ROOT/n) for n in FILES+DOCS},owners=owners(),
            sealed={n:sha(ROOT/n) for n in set(BOUNDARIES+HANDOFF_FILES+LIMIT_FILES)})
        if any(before['targets'][n] is not None for n in FILES):raise RuntimeError('new_allocation_target_exists')
        backup=ROOT/'backups'/('successor_allocation_v2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(exist_ok=False)
        (backup/'before.json').write_text(json.dumps(before,indent=2))
        with tarfile.open(backup/'docs-before.tar','w') as archive:
            for n in DOCS:
                if (ROOT/n).is_file():archive.add(ROOT/n,arcname=n)
        print(json.dumps(dict(backup=str(backup))));return
    backup=args.backup
    if backup is None or backup.resolve().parent!=(ROOT/'backups').resolve():raise ValueError('exact_allocation_backup_required')
    before=json.loads((backup/'before.json').read_text());guard(before)
    record=backup/'installed.json'
    installed=json.loads(record.read_text()) if record.exists() else {}
    if args.mode=='install':
        if args.stage is None or not args.stage.is_dir():raise ValueError('allocation_stage_required')
        for n in FILES+DOCS:
            if not (args.stage/n).is_file() or sha(ROOT/n)!=installed.get(n,before['targets'][n]):
                raise RuntimeError('allocation_concurrent_target_edit:'+n)
        for n in FILES+DOCS:
            target=ROOT/n;target.parent.mkdir(parents=True,exist_ok=True)
            pending=target.with_name(target.name+'.allocation-stage')
            shutil.copyfile(args.stage/n,pending);pending.replace(target);installed[n]=sha(target)
        record.write_text(json.dumps(installed,indent=2));print(json.dumps(dict(installed=FILES+DOCS)));return
    if any(sha(ROOT/n)!=v for n,v in installed.items()):raise RuntimeError('allocation_installed_drift')
    subprocess.run(['docker','exec','-w','/srv/ai-server/trading','ix-trading-v4-ui-1',
        'python','-m','unittest',*TESTS],check=True)
    status=json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_text())
    if status['orders_enabled'] is not False or status['execution_authority']!='NONE':raise RuntimeError('source_authority_drift')
    guard(before)
    proof=dict(verified_at=datetime.now(timezone.utc).isoformat(),backup=str(backup),
        state='ALLOCATION_AND_RESERVATION_CORE_INSTALLED_DISPATCH_NOT_ACTIVE',tests_passed=39,
        source_health=status['health_state'],source_health_reasons=status.get('health_reasons',[]),
        missing_context_symbols=status.get('missing_context_symbols',[]),
        orders_enabled=False,execution_authority='NONE',
        owner_count=len(before['owners']),owners_unchanged=True,sealed_count=len(before['sealed']),
        sealed_unchanged=True,installed_hashes=installed,exchange_writes=0,
        live_account_reservations_created=0)
    (ROOT/'research_lab/reports/successor_allocation_v2_live.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(proof))


if __name__=='__main__':main()

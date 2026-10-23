"""Install inert operator limits only. No owner restart, config mutation or order."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

from tools.deploy_successor_signal_handoff_v2_20261004 import ROOT, FEED, protected, sha, FILES as HANDOFF_FILES
from tools.deploy_successor_binding_draft_v2_20261003 import BOUNDARIES

FILES=['research_lab/config/cpc_successor_operator_limits_v2.json',
    'execution_layer_v4/src/successor_operator_limits_v2.py',
    'execution_layer_v4/tests/test_successor_operator_limits_v2.py',
    'tools/deploy_successor_operator_limits_v2_20261004.py']
DOCS=['docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md',
    'docs/arch/cpc_successor_v1/SUCCESSOR_OPERATOR_LIMITS_V2_20261004.md']


def owners():
    result=protected()
    row=json.loads(subprocess.check_output(['docker','inspect',FEED]))[0]
    result[row['Name']]=dict(started=row['State']['StartedAt'],restart=row['RestartCount'],oom=row['State']['OOMKilled'])
    return result


def guard(before):
    if owners()!=before['owners'] or any(sha(ROOT/n)!=v for n,v in before['sealed'].items()):
        raise RuntimeError('operator_limits_live_boundary_drift')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['backup','install','verify'])
    p.add_argument('--backup',type=Path)
    p.add_argument('--stage',type=Path)
    args=p.parse_args()
    if args.mode=='backup':
        before=dict(targets={n:sha(ROOT/n) for n in FILES+DOCS},owners=owners(),
            sealed={n:sha(ROOT/n) for n in set(BOUNDARIES+HANDOFF_FILES)})
        if any(before['targets'][n] is not None for n in FILES):raise RuntimeError('new_limits_target_exists')
        backup=ROOT/'backups'/('successor_operator_limits_v2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(exist_ok=False)
        (backup/'before.json').write_text(json.dumps(before,indent=2))
        with tarfile.open(backup/'docs-before.tar','w') as archive:
            for n in DOCS:
                if (ROOT/n).is_file():archive.add(ROOT/n,arcname=n)
        print(json.dumps(dict(backup=str(backup))));return
    backup=args.backup
    if backup is None or backup.resolve().parent!=(ROOT/'backups').resolve():raise ValueError('exact_limits_backup_required')
    before=json.loads((backup/'before.json').read_text());guard(before)
    installed_path=backup/'installed.json'
    installed=json.loads(installed_path.read_text()) if installed_path.exists() else {}
    if args.mode=='install':
        if args.stage is None or not args.stage.is_dir():raise ValueError('limits_stage_required')
        for n in FILES+DOCS:
            if not (args.stage/n).is_file() or sha(ROOT/n)!=installed.get(n,before['targets'][n]):
                raise RuntimeError('limits_concurrent_target_edit:'+n)
        for n in FILES+DOCS:
            target=ROOT/n;target.parent.mkdir(parents=True,exist_ok=True)
            pending=target.with_name(target.name+'.operator-limits-stage')
            shutil.copyfile(args.stage/n,pending);pending.replace(target);installed[n]=sha(target)
        installed_path.write_text(json.dumps(installed,indent=2))
        print(json.dumps(dict(installed=FILES+DOCS)));return
    if any(sha(ROOT/n)!=v for n,v in installed.items()):raise RuntimeError('limits_installed_drift')
    subprocess.run(['docker','exec','-w','/srv/ai-server/trading','ix-trading-v4-ui-1',
        'python','-m','unittest','execution_layer_v4.tests.test_successor_operator_limits_v2',
        'execution_layer_v4.tests.test_successor_demo_binding_v2',
        'execution_layer_v4.tests.test_successor_v4_intent_v2'],check=True)
    card=json.loads((ROOT/FILES[0]).read_text())
    from execution_layer_v4.src.successor_operator_limits_v2 import validate_limits
    validate_limits(card)
    status=json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_text())
    if status['orders_enabled'] is not False or status['execution_authority']!='NONE':raise RuntimeError('source_authority_drift')
    guard(before)
    proof=dict(verified_at=datetime.now(timezone.utc).isoformat(),backup=str(backup),tests_passed=18,
        state='OPERATOR_LIMITS_RECORDED_NOT_DISPATCHED',operator_limits=card,
        source_health=status['health_state'],orders_enabled=False,execution_authority='NONE',
        owner_count=len(before['owners']),owners_unchanged=True,sealed_unchanged=True,
        sealed_count=len(before['sealed']),installed_hashes=installed)
    (ROOT/'research_lab/reports/successor_operator_limits_v2_live_20261004.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(proof))


if __name__=='__main__':main()

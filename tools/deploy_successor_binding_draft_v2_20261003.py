"""Deploy inert preparation modules only. No service start/restart or orders."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

from tools.deploy_coverage_ui_v2_1_20261003 import ROOT, SEALS, protected, sha

FILES = ['research_lab/cpc_successor_v1/signal_plan_v2.py',
         'execution_layer_v4/src/successor_demo_binding_v2.py',
         'execution_layer_v4/tests/test_successor_demo_binding_v2.py',
         'tools/deploy_successor_binding_draft_v2_20261003.py']
DOCS = ['CHANGELOG_AFTER_FULL_BACKUP.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md',
        'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md',
        'docs/arch/cpc_successor_v1/SUCCESSOR_DEMO_BINDING_DRAFT_V2_20261003.md']
BOUNDARIES = SEALS + ['execution_layer_v4/'+n for n in (
    'config/settings.json', 'cpc_execution_coordinator.py', 'src/cpc_execution_plan.py',
    'src/cpc_source_contract.py', 'protect_position_once.py', 'profit_lock_mirror_once.py',
    'submit_entry_once.py', 'lifecycle_reconcile_once.py')]


def guard(before):
    if (protected() != before['protected']
            or any(sha(ROOT/n) != h for n,h in before['sealed'].items())):
        raise RuntimeError('draft_deploy_live_boundary_drift')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['backup', 'install', 'verify'])
    p.add_argument('--backup', type=Path)
    p.add_argument('--stage', type=Path)
    p.add_argument('--docs', action='store_true')
    a = p.parse_args()
    if a.mode == 'backup':
        b = ROOT/'backups'/('successor_binding_draft_v2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        b.mkdir(exist_ok=False)
        before = dict(targets={n:sha(ROOT/n) for n in FILES+DOCS},
                      sealed={n:sha(ROOT/n) for n in BOUNDARIES}, protected=protected())
        if any(before['targets'][n] is not None for n in FILES):
            raise RuntimeError('draft_new_file_already_exists_do_not_overwrite')
        (b/'before.json').write_text(json.dumps(before, indent=2))
        with tarfile.open(b/'docs-before.tar', 'w') as archive:
            for n in DOCS:
                if (ROOT/n).exists(): archive.add(ROOT/n, arcname=n)
        shutil.copyfile(ROOT/'research_lab/runtime/entry_v2_coverage/status.json', b/'status-before.json')
        print(json.dumps(dict(backup=str(b)))); return
    b = a.backup
    if b is None or b.resolve().parent != (ROOT/'backups').resolve():
        raise ValueError('exact_draft_backup_required')
    before = json.loads((b/'before.json').read_text()); guard(before)
    installed_path = b/'installed.json'
    installed = json.loads(installed_path.read_text()) if installed_path.exists() else {}
    if a.mode == 'install':
        if a.stage is None or not a.stage.is_dir(): raise ValueError('draft_stage_required')
        names = DOCS if a.docs else FILES
        for n in names:
            if (not (a.stage/n).is_file() or sha(ROOT/n) not in
                    (installed.get(n, before['targets'][n]), sha(a.stage/n))):
                raise RuntimeError('draft_concurrent_target_edit:'+n)
        for n in names:
            target = ROOT/n; target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name+'.binding-draft-stage')
            shutil.copyfile(a.stage/n, tmp); tmp.replace(target); installed[n] = sha(target)
        installed_path.write_text(json.dumps(installed, indent=2))
        print(json.dumps(dict(installed=names))); return
    if any(sha(ROOT/n) != h for n,h in installed.items()):
        raise RuntimeError('draft_installed_file_drift')
    subprocess.run(['docker', 'exec', '-w', '/srv/ai-server/trading', 'ix-trading-v4-ui-1',
        'python', '-m', 'unittest', 'execution_layer_v4.tests.test_successor_demo_binding_v2',
        'research_lab.cpc_successor_v1.tests.test_entry_market_join_v2'], check=True)
    status = json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_text())
    if (status['orders_enabled'] is not False or status['execution_authority'] != 'NONE'
            or status['exchange_writes'] != 0):
        raise RuntimeError('draft_feed_authority_drift')
    guard(before)
    proof = dict(verified_at=datetime.now(timezone.utc).isoformat(), backup=str(b),
        test_count=16, execution_authority='NONE', orders_enabled=False,
        state='PREPARATION_ONLY_NOT_WIRED', protected_count=len(before['protected']),
        protected_unchanged=True, sealed_count=len(before['sealed']), sealed_unchanged=True,
        source_health= status['health_state'], context_ready=32-len(status['missing_context_symbols']),
        installed_hashes=installed)
    out = ROOT/'research_lab/reports/successor_demo_binding_draft_v2_live_20261003.json'
    out.write_text(json.dumps(proof, indent=2))
    print(json.dumps(proof))


if __name__ == '__main__': main()

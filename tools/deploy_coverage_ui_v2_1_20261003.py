"""UI-only guarded deployment. Never touches App config, feed, or exchange."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import urllib.request

from tools.deploy_coverage_feed_v2_20261002 import ROOT, SEALED, PROTECTED, sha

UI = 'ix-trading-v4-ui-1'
FILES = ['execution_layer_v4/ui/app.py', 'execution_layer_v4/ui/static/app.js',
         'execution_layer_v4/ui/templates/index.html',
         'execution_layer_v4/tests/test_ui_coverage_overview.py',
         'tools/test_coverage_ui_v2_1.js', 'tools/deploy_coverage_ui_v2_1_20261003.py']
DOCS = ['CHANGELOG_AFTER_FULL_BACKUP.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md',
        'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md',
        'docs/arch/cpc_successor_v1/COVERAGE_UI_V2_1_20261003.md']
SEALS = SEALED + ['research_lab/config/cpc_successor_coverage_membership_v2.json',
                 'research_lab/config/cpc_successor_coverage_membership_v2_1.json']


def protected():
    rows = json.loads(subprocess.check_output(['docker', 'inspect', *PROTECTED,
        'ix-trading-entry-v2-feed-1']))
    return {x['Name'].lstrip('/'): dict(started=x['State']['StartedAt'],
        restart=x['RestartCount'], oom=x['State']['OOMKilled']) for x in rows}


def guard(before):
    if protected() != before['protected'] or any(sha(ROOT/n) != h for n,h in before['sealed'].items()):
        raise RuntimeError('UI_deploy_protected_or_source_policy_drift')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['backup', 'install', 'restart', 'verify', 'rollback'])
    p.add_argument('--backup', type=Path)
    p.add_argument('--stage', type=Path)
    p.add_argument('--docs', action='store_true')
    a = p.parse_args()
    if a.mode == 'backup':
        b = ROOT/'backups'/('coverage_ui_v2_1_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        b.mkdir(exist_ok=False)
        before = dict(targets={n:sha(ROOT/n) for n in FILES+DOCS},
                      sealed={n:sha(ROOT/n) for n in SEALS}, protected=protected())
        (b/'before.json').write_text(json.dumps(before, indent=2))
        with tarfile.open(b/'files-before.tar', 'w') as archive:
            for n in FILES+DOCS:
                if (ROOT/n).is_file(): archive.add(ROOT/n, arcname=n)
        shutil.copyfile(ROOT/'research_lab/runtime/entry_v2_coverage/status.json', b/'status-before.json')
        print(json.dumps(dict(backup=str(b), protected_count=len(before['protected'])))); return
    b = a.backup
    if b is None or b.resolve().parent != (ROOT/'backups').resolve():
        raise ValueError('UI_deploy_exact_backup_required')
    before = json.loads((b/'before.json').read_text())
    guard(before)
    installed_path = b/'installed.json'
    installed = json.loads(installed_path.read_text()) if installed_path.exists() else {}
    if a.mode == 'install':
        if a.stage is None or not a.stage.is_dir(): raise ValueError('UI_stage_required')
        names = DOCS if a.docs else FILES
        for n in names:
            if not (a.stage/n).is_file() or sha(ROOT/n) not in (installed.get(n, before['targets'][n]), sha(a.stage/n)):
                raise RuntimeError('UI_concurrent_target_edit:'+n)
        for n in names:
            target = ROOT/n
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name+'.coverage-ui-stage')
            shutil.copyfile(a.stage/n, temporary)
            temporary.replace(target)
            installed[n] = sha(target)
        installed_path.write_text(json.dumps(installed, indent=2))
        print(json.dumps(dict(installed=names))); return
    if a.mode == 'rollback':
        # Restore only this deployment's existing UI files, never unrelated changes.
        with tarfile.open(b/'files-before.tar') as archive:
            for n in FILES[:3]:
                if sha(ROOT/n) != installed.get(n): raise RuntimeError('UI_rollback_concurrent_edit:'+n)
                member = archive.extractfile(n)
                if member is None: raise ValueError('UI_backup_file_missing')
                (ROOT/n).write_bytes(member.read())
        subprocess.run(['docker', 'restart', UI], check=True)
        print(json.dumps(dict(rolled_back=FILES[:3]))); return
    if any(sha(ROOT/n) != h for n,h in installed.items()):
        raise RuntimeError('UI_installed_file_drift')
    if a.mode == 'restart':
        subprocess.run(['docker', 'restart', UI], check=True)
        guard(before)
        print(json.dumps(dict(restarted_only=UI))); return
    with urllib.request.urlopen('http://127.0.0.1:8094/api/cpc/coverage/overview', timeout=8) as response:
        raw = response.read(256*1024+1)
        if len(raw) > 256*1024 or response.headers.get('Cache-Control') != 'no-store':
            raise ValueError('UI_response_size_or_cache_invalid')
        d = json.loads(raw)
    if (not d['source_available'] or d['symbol_count'] != 32 or len(d['rows']) != 64
            or d['runtime_authority'] != 'NONE' or d['execution_authority'] != 'NONE'
            or d['eligible_for_execution'] is not False or d['orders_enabled'] is not False):
        raise RuntimeError('UI_live_projection_invalid')
    proof = dict(verified_at=datetime.now(timezone.utc).isoformat(), backup=str(b),
        response_bytes=len(raw), projection=d, protected_unchanged=True,
        sealed_unchanged=True, protected_count=len(before['protected']), sealed_count=len(before['sealed']),
        installed_hashes=installed)
    output = ROOT/'research_lab/reports/cpc_successor_coverage_ui_v2_1_live_20261003.json'
    output.write_text(json.dumps(proof, indent=2))
    print(json.dumps(dict(report=str(output), health=d['health_state'], age=d['source_age_seconds'],
        rows=len(d['rows']), market_rows=len(d['market_rows']), counters=d['counters'],
        protected_unchanged=True, sealed_unchanged=True)))


if __name__ == '__main__': main()

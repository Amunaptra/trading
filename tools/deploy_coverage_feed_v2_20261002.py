"""ONLY trading-entry-v2 scope switch. Preserve existing private RO ownership.

Run with sudo on .197. Backup config never printed; rollback uses exact same
App and original compose. No exchange transport, orders or Collector changes.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

ROOT = Path('/mnt/SlotEng/Project/trading')
CONTAINER_ROOT = '/srv/ai-server/trading'
APP = 'trading-entry-v2'
PROTECTED = ['ix-trading-collector-1', 'ix-trading-shared-public-capture-1',
    'ix-trading-v4-manager-1', 'ix-trading-v4-sync-1',
    'ix-trading-successor-capture-1', 'ix-trading-successor-sweep-1']
MANIFEST = 'research_lab/config/cpc_successor_coverage_membership_v2.json'
TEMPLATE = 'deploy/truenas/cpc_successor_coverage_feed_v2_app.json'
FILES = [MANIFEST, TEMPLATE, 'tools/deploy_coverage_feed_v2_20261002.py',
    'tools/verify_coverage_feed_v2_20261002.py', 'tools/test_coverage_deploy_v2_20261002.py']
DOCS = ['CHANGELOG_AFTER_FULL_BACKUP.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md',
    'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md',
    'docs/arch/cpc_successor_v1/COVERAGE_LIVE_DEPLOY_V2_20261002.md']
SEALED = ['research_lab/cpc_successor_v1/'+name for name in (
    'run_coverage_feed_v2.py', 'coverage_resources_v2.py', 'coverage_cohort_v2.py',
    'segmented_audit_v2.py', 'run_entry_feed_v2.py', 'entry_context_v2.py',
    'entry_admission_v2.py', 'entry_window_v2.py', 'entry_market_capture_v2.py',
    'entry_market_join_v2.py', 'entry_market_scheduler_v2.py')] + [
    'research_lab/config/'+name for name in ('cpc_successor_entry_feed_pilot_v2.json',
    'cpc_successor_entry_window_v2.json', 'cpc_successor_market_scheduler_v2.json',
    'cpc_successor_coverage_resources_v2.json', 'cpc_successor_coverage_feed_v2.json')]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def call(method, *args):
    return json.loads(subprocess.check_output(['midclt', 'call', method, *args], text=True))


def protected():
    rows = json.loads(subprocess.check_output(['docker', 'inspect', *PROTECTED]))
    return {x['Name'].lstrip('/'): dict(started=x['State']['StartedAt'],
        restart=x['RestartCount'], oom=x['State']['OOMKilled']) for x in rows}


def derive_compose(previous):
    if set(previous.get('services', {})) != {'feed'}:
        raise ValueError('coverage_app_service_scope_invalid')
    cfg = deepcopy(previous)
    feed = cfg['services']['feed']
    if feed.get('command') != ['python3', '-m', 'research_lab.cpc_successor_v1.run_entry_feed_v2', '--root', CONTAINER_ROOT]:
        raise ValueError('coverage_existing_owner_not_pilot12')
    if (feed.get('mem_limit') != '512m' or feed.get('cpus') != 1
            or feed.get('pids_limit') != 64 or feed.get('read_only') is not True):
        raise ValueError('coverage_existing_resource_drift')
    old_writes = {str(ROOT/'research_lab/runtime/entry_v2_pilot')+':'+CONTAINER_ROOT+'/research_lab/runtime/entry_v2_pilot:rw',
        str(ROOT/'data_lake/cpc_successor/entry_v2_pilot')+':'+CONTAINER_ROOT+'/data_lake/cpc_successor/entry_v2_pilot:rw'}
    # On Windows test ROOT string uses backslashes; canonical deploy is POSIX.
    old_writes = {v.replace('\\', '/') for v in old_writes}
    actual = {v for v in feed['volumes'] if v.endswith(':rw')}
    if actual != old_writes:
        raise ValueError('coverage_existing_writable_scope_invalid')
    feed['volumes'] = [v.replace('/entry_v2_pilot:', '/entry_v2_coverage:')
        if v in old_writes else v for v in feed['volumes']]
    for name in ('cpc_successor_coverage_resources_v2.json', 'cpc_successor_coverage_feed_v2.json',
                 'cpc_successor_coverage_membership_v2.json'):
        relative = 'research_lab/config/'+name
        feed['volumes'].append(str(ROOT/relative).replace('\\', '/')+':'+CONTAINER_ROOT+'/'+relative+':ro')
    feed['command'] = ['python3', '-m', 'research_lab.cpc_successor_v1.run_coverage_feed_v2',
        '--root', CONTAINER_ROOT, '--membership', CONTAINER_ROOT+'/'+MANIFEST, '--run-coverage']
    feed['stop_grace_period'] = '25s'
    feed['healthcheck'] = dict(test=['CMD', 'python3', '-c',
        "import json,time; p=json.load(open('/srv/ai-server/trading/research_lab/runtime/entry_v2_coverage/status.json')); "
        "assert p['schema_version']=='CPCSuccessorCoverageStatusV2' and p['orders_enabled'] is False "
        "and p['execution_authority']=='NONE' and p['health_state']!='STOPPED' "
        "and 0<=time.time()*1000-p['generated_at_ms']<20000"],
        interval='10s', timeout='3s', start_period='30s', retries=3)
    if len({v.split(':')[1] for v in feed['volumes']}) != len(feed['volumes']):
        raise ValueError('coverage_duplicate_mount_target')
    return cfg


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['backup', 'install', 'activate', 'rollback', 'verify'])
    parser.add_argument('--backup', type=Path)
    parser.add_argument('--stage', type=Path)
    parser.add_argument('--docs', action='store_true')
    args = parser.parse_args()
    if args.mode == 'backup':
        b = ROOT/'backups'/('coverage_live_v2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        b.mkdir(exist_ok=False)
        before = dict(targets={p: sha(ROOT/p) for p in FILES+DOCS},
            sealed={p: sha(ROOT/p) for p in SEALED}, protected=protected())
        cfg = call('app.config', APP)
        derive_compose(cfg)  # Verify exact old-owner/resource/mount scope first.
        path = b/'app-config-before.json'
        path.write_text(json.dumps(cfg, indent=2))
        path.chmod(0o600)
        before['app_config_sha256'] = sha(path)
        (b/'before.json').write_text(json.dumps(before, indent=2))
        with tarfile.open(b/'files-before.tar', 'w') as archive:
            for p in FILES+DOCS:
                if (ROOT/p).exists():
                    archive.add(ROOT/p, arcname=p)
        shutil.copyfile(ROOT/'research_lab/runtime/entry_v2_pilot/status.json', b/'pilot-status-before.json')
        print(json.dumps(dict(backup=str(b.relative_to(ROOT)), app=APP, protected=before['protected'])))
        return
    b = args.backup
    if b is None or b.resolve().parent != (ROOT/'backups').resolve():
        raise ValueError('coverage_exact_backup_required')
    before = json.loads((b/'before.json').read_text())
    if protected() != before['protected']:
        raise RuntimeError('coverage_protected_service_drift')
    for p, value in before['sealed'].items():
        if sha(ROOT/p) != value:
            raise RuntimeError('coverage_sealed_dependency_drift:'+p)
    old = json.loads((b/'app-config-before.json').read_text())
    if sha(b/'app-config-before.json') != before['app_config_sha256']:
        raise RuntimeError('coverage_rollback_config_corrupt')
    if args.mode == 'install':
        if args.stage is None or not args.stage.is_dir():
            raise ValueError('coverage_stage_required')
        names = DOCS if args.docs else FILES
        installed_path = b/'installed.json'
        installed = json.loads(installed_path.read_text()) if installed_path.exists() else {}
        for p in names:
            if not (args.stage/p).is_file() or sha(ROOT/p) not in (installed.get(p, before['targets'][p]), sha(args.stage/p)):
                raise RuntimeError('coverage_stage_missing_or_concurrent_edit:'+p)
        for p in names:
            (ROOT/p).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(args.stage/p, ROOT/p)
            installed[p] = sha(ROOT/p)
        installed_path.write_text(json.dumps(installed, indent=2))
        print(json.dumps(dict(installed=names)))
    elif args.mode in ('activate', 'rollback'):
        current = call('app.config', APP)
        new = derive_compose(old)
        if args.mode == 'activate':
            if current != old:
                raise RuntimeError('coverage_app_concurrent_config_change')
            s = json.loads((ROOT/'research_lab/runtime/entry_v2_pilot/status.json').read_text())
            if s.get('orders_enabled') is not False or s['market_scheduler']['pending'] or s['market_scheduler']['inflight']:
                raise RuntimeError('coverage_existing_read_owner_not_idle')
            for relative in ('research_lab/runtime/entry_v2_coverage', 'data_lake/cpc_successor/entry_v2_coverage'):
                path = ROOT/relative
                if path.exists() and any(path.iterdir()):
                    raise RuntimeError('coverage_new_namespace_not_clean')
                path.mkdir(parents=True, exist_ok=True)
            cfg = new
        else:
            if current != new:
                raise RuntimeError('coverage_rollback_app_concurrent_change')
            cfg = old
        job = call('app.update', APP, json.dumps({'custom_compose_config': cfg}))
        (b/(args.mode+'-job.json')).write_text(json.dumps(job))
        print(json.dumps(dict(app=APP, mode=args.mode, job=job)))
    else:
        print(json.dumps(dict(protected_unchanged=True, sealed_unchanged=True)))


if __name__ == '__main__':
    main()

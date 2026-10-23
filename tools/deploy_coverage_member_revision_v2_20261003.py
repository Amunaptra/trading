"""Approved DOS->DOT membership revision only; no entry/market capability edits."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

from tools.deploy_coverage_feed_v2_20261002 import ROOT, APP, SEALED, call, protected, sha

OLD = 'research_lab/config/cpc_successor_coverage_membership_v2.json'
NEW = 'research_lab/config/cpc_successor_coverage_membership_v2_1.json'
FILES = [NEW, 'tools/deploy_coverage_member_revision_v2_20261003.py',
         'tools/test_coverage_member_revision_v2_20261003.py']
DOCS = ['CHANGELOG_AFTER_FULL_BACKUP.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md',
        'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md',
        'docs/arch/cpc_successor_v1/COVERAGE_MEMBER_REVISION_V2_1_20261003.md']
CONTAINER_ROOT = '/srv/ai-server/trading'


def validate_sealed_manifest(m, at_ms):
    body = {k:v for k,v in m.items() if k != 'membership_sha256'}
    digest = hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest()
    if (m.get('membership_sha256') != digest
            or m.get('schema_version') != 'CPCSuccessorCoverageMembershipV2'
            or any(m.get(k) != 'NONE' for k in ('runtime_authority','execution_authority'))
            or any(m.get(k) is not False for k in ('orders_enabled','eligible_for_execution'))
            or m.get('selection') != 'RETAIN_DEPLOYED12_PLUS20_PUBLIC_LEXICAL_QUANTILES'
            or m.get('symbols') != sorted(set(m.get('symbols',[])))
            or len(m.get('symbols',[])) != 32
            or len(set(m.get('retained_symbols',[]))) != 12
            or len(set(m.get('added_symbols',[]))) != 20
            or set(m['symbols']) != set(m['retained_symbols']) | set(m['added_symbols'])
            or not 0 < m['source_received_at_ms'] <= m['selected_at_ms'] <= at_ms):
        raise ValueError('member_revision_seal_identity_or_authority_invalid')


def check_revision(old, new, at_ms):
    # Host operations helper intentionally needs only Python stdlib. The actual
    # worker contract is validated separately inside the existing runtime image.
    validate_sealed_manifest(old, at_ms)
    validate_sealed_manifest(new, at_ms)
    if (new.get('parent_membership_sha256') != old['membership_sha256']
            or new.get('membership_revision') != 'V2.1_DOS_TO_DOT_20261003'
            or new['retained_symbols'] != old['retained_symbols']
            or set(old['symbols'])-set(new['symbols']) != {'DOSUSDT'}
            or set(new['symbols'])-set(old['symbols']) != {'DOTUSDT'}
            or 'DOSUSDT' not in old['added_symbols']
            or new['host_weight_limit'] != old['host_weight_limit']
            or new.get('replacement_evidence', {}).get('context_ready') is not True
            or new['replacement_evidence'].get('required_valid_closed_1h_bars') != 1600):
        raise ValueError('coverage_single_approved_member_revision_invalid')
    # Authority and original selection family remain validated by the worker;
    # explicit revision provenance records the approved deterministic exception.


def revise_compose(old):
    new = deepcopy(old)
    if set(old.get('services', {})) != {'feed'}:
        raise ValueError('member_revision_app_scope_invalid')
    f = new['services']['feed']
    expected = ['python3', '-m', 'research_lab.cpc_successor_v1.run_coverage_feed_v2',
                '--root', CONTAINER_ROOT, '--membership', CONTAINER_ROOT+'/'+OLD, '--run-coverage']
    if (f.get('command') != expected or f.get('mem_limit') != '512m'
            or f.get('cpus') != 1 or f.get('pids_limit') != 64 or f.get('read_only') is not True):
        raise ValueError('member_revision_existing_owner_or_resources_invalid')
    previous = str(ROOT/OLD).replace('\\', '/')+':'+CONTAINER_ROOT+'/'+OLD+':ro'
    if f['volumes'].count(previous) != 1:
        raise ValueError('member_revision_original_mount_invalid')
    replacement = str(ROOT/NEW).replace('\\', '/')+':'+CONTAINER_ROOT+'/'+NEW+':ro'
    f['volumes'][f['volumes'].index(previous)] = replacement
    f['command'][6] = CONTAINER_ROOT+'/'+NEW
    if len({v.split(':')[1] for v in f['volumes']}) != len(f['volumes']):
        raise ValueError('member_revision_duplicate_mount')
    return new


def main():
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['backup', 'install', 'activate', 'rollback', 'verify'])
    p.add_argument('--backup', type=Path)
    p.add_argument('--stage', type=Path)
    p.add_argument('--docs', action='store_true')
    a = p.parse_args()
    if a.mode == 'backup':
        cfg = call('app.config', APP)
        revise_compose(cfg)
        b = ROOT/'backups'/('coverage_member_v2_1_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        b.mkdir(exist_ok=False)
        config = b/'app-config-before.json'
        config.write_text(json.dumps(cfg, indent=2)); config.chmod(0o600)
        before = dict(targets={n: sha(ROOT/n) for n in FILES+DOCS},
                      sealed={n: sha(ROOT/n) for n in SEALED+[OLD]}, protected=protected(),
                      app_config_sha256=sha(config))
        (b/'before.json').write_text(json.dumps(before, indent=2))
        with tarfile.open(b/'files-before.tar', 'w') as tar:
            for n in FILES+DOCS:
                if (ROOT/n).exists(): tar.add(ROOT/n, arcname=n)
        shutil.copyfile(ROOT/'research_lab/runtime/entry_v2_coverage/status.json', b/'status-before.json')
        print(json.dumps({'backup':str(b)})); return
    b = a.backup
    if b is None or b.resolve().parent != (ROOT/'backups').resolve():
        raise ValueError('member_revision_exact_backup_required')
    before = json.loads((b/'before.json').read_text())
    if protected() != before['protected'] or any(sha(ROOT/n) != h for n,h in before['sealed'].items()):
        raise RuntimeError('member_revision_protected_or_sealed_drift')
    old = json.loads((b/'app-config-before.json').read_text())
    if sha(b/'app-config-before.json') != before['app_config_sha256']:
        raise RuntimeError('member_revision_backup_config_corrupt')
    if a.mode == 'install':
        if a.stage is None or not a.stage.is_dir(): raise ValueError('member_revision_stage_required')
        names = DOCS if a.docs else FILES
        installed_file = b/'installed.json'
        installed = json.loads(installed_file.read_text()) if installed_file.exists() else {}
        for n in names:
            if not (a.stage/n).is_file() or sha(ROOT/n) not in (installed.get(n, before['targets'][n]), sha(a.stage/n)):
                raise RuntimeError('member_revision_concurrent_target_edit:'+n)
        if not a.docs:
            check_revision(json.loads((ROOT/OLD).read_text()), json.loads((a.stage/NEW).read_text()),
                           int(datetime.now(timezone.utc).timestamp()*1000))
        for n in names:
            (ROOT/n).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(a.stage/n, ROOT/n); installed[n] = sha(ROOT/n)
        installed_file.write_text(json.dumps(installed,indent=2))
        print(json.dumps({'installed':names})); return
    if a.mode in ('activate','rollback'):
        new = revise_compose(old)
        current = call('app.config', APP)
        expected = old if a.mode == 'activate' else new
        if current != expected: raise RuntimeError('member_revision_concurrent_app_edit')
        s = json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_text())
        if (s['orders_enabled'] is not False or s['execution_authority'] != 'NONE'
                or s['market_scheduler']['inflight'] or s['market_scheduler']['pending']):
            raise RuntimeError('member_revision_owner_not_idle_none')
        if a.mode == 'activate':
            check_revision(json.loads((ROOT/OLD).read_text()), json.loads((ROOT/NEW).read_text()),
                           int(datetime.now(timezone.utc).timestamp()*1000))
        job = call('app.update', APP, json.dumps({'custom_compose_config':new if a.mode=='activate' else old}))
        (b/(a.mode+'-job.json')).write_text(json.dumps(job))
        print(json.dumps({'app':APP,'mode':a.mode,'job':job})); return
    print(json.dumps({'protected_unchanged':True,'sealed_unchanged':True}))


if __name__ == '__main__': main()

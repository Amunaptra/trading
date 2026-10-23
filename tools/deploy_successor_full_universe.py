"""Paused, backed-up FULL scope cutover; only source App and exact child refresh.

Run on canonical TrueNAS host. Source Compose is private backup data, never
printed. Rollback preserves reservations, account, audit and closure history.
No operation starts itself or authorizes exchange writes.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path('/mnt/SlotEng/Project/trading')
CROOT = '/srv/ai-server/trading'
APP = 'trading-entry-v2'
FEED = 'ix-trading-entry-v2-feed-1'
MANAGER = 'ix-trading-v4-manager-1'
POLICY = 'execution_layer_v4/config/successor_demo_activation_v2.json'
OLD = 'research_lab/config/cpc_successor_coverage_membership_survivors63.json'
OLDRES = 'research_lab/config/cpc_successor_coverage_resources_survivors63.json'
OLDMARKET = 'research_lab/config/cpc_successor_market_scheduler_capacity64.json'
NEW = 'research_lab/config/cpc_successor_coverage_membership_full_universe.json'
NEWRES = 'research_lab/config/cpc_successor_coverage_resources_full_universe.json'
NEWMARKET = 'research_lab/config/cpc_successor_market_scheduler_full_universe.json'
DEFAULT_FILES = [NEW, NEWRES, NEWMARKET,
    'research_lab/cpc_successor_v1/full_universe_contract_v2.py',
    'research_lab/cpc_successor_v1/coverage_resources_v2.py',
    'research_lab/cpc_successor_v1/run_coverage_feed_v2.py',
    'research_lab/cpc_successor_v1/entry_market_scheduler_v2.py',
    'research_lab/cpc_successor_v1/signal_plan_v2.py',
    'research_lab/cpc_successor_v1/signal_outbox_v2.py',
    'research_lab/cpc_successor_v1/entry_admission_v2.py',
    'research_lab/cpc_successor_v1/segmented_audit_v2.py',
    'research_lab/cpc_successor_v1/entry_context_v2.py',
    'research_lab/cpc_successor_v1/causal_structure.py',
    'research_lab/cpc_successor_v1/tests/test_full_universe_core.py',
    'execution_layer_v4/tests/test_successor_full_consumer_v2.py',
    'execution_layer_v4/tests/test_successor_full_prefetch_v2.py',
    'execution_layer_v4/tests/test_successor_demo_quotes_v2.py',
    'execution_layer_v4/tests/test_ui_coverage_overview.py',
    'execution_layer_v4/successor_demo_consumer_v2.py',
    'execution_layer_v4/src/successor_demo_quotes_v2.py',
    'execution_layer_v4/src/successor_attempts_v2.py',
    'execution_layer_v4/ui/app.py', 'execution_layer_v4/ui/templates/index.html',
    'execution_layer_v4/ui/static/app.js',
    'tools/prepare_successor_full_universe.py', 'tools/deploy_successor_full_universe.py',
    'tools/verify_successor_full_universe.py', 'tools/test_successor_full_universe_demo.py',
    'tools/test_successor_full_universe_ops.py']
SEALED = ['execution_layer_v4/config/settings.json',
    'research_lab/config/cpc_successor_operator_limits_v2.json',
    'research_lab/config/cpc_successor_entry_window_v2.json',
    'research_lab/config/cpc_successor_coverage_feed_v2.json',
    'research_lab/cpc_successor_v1/entry_window_v2.py',
    'research_lab/cpc_successor_v1/entry_market_join_v2.py',
    'execution_layer_v4/src/successor_dispatch_v2.py',
    'execution_layer_v4/src/successor_allocation_v2.py',
    'execution_layer_v4/src/successor_reservations_v2.py',
    'execution_layer_v4/protect_position_once.py',
    'execution_layer_v4/profit_lock_mirror_once.py',
    'execution_layer_v4/lifecycle_reconcile_once.py']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_name(path.name+'.full-universe-pending')
    with pending.open('w', encoding='utf-8') as stream:
        os.chmod(pending, path.stat().st_mode & 0o777 if path.exists() else 0o600)
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    pending.replace(path)


def call(method, *args):
    from truenas_api_client import Client
    try:
        with Client() as client:
            return client.call(method, *args)
    except Exception as exc:
        raise RuntimeError(method+':'+type(exc).__name__) from None


def owners():
    ids = subprocess.check_output(['docker', 'ps', '-aq'], text=True).split()
    if not ids:
        raise ValueError('container_inventory_unavailable')
    rows = json.loads(subprocess.check_output(['docker', 'inspect', *ids], text=True))
    return {r['Name'].lstrip('/'):dict(start=r['State']['StartedAt'], restart=r['RestartCount'],
        status=r['State']['Status'], oom=r['State']['OOMKilled']) for r in rows
        if not r['Name'].startswith('/ix-trading-entry-v2-')}


def compose(old):
    new = deepcopy(old)
    if set(new.get('services', {})) != {'feed'}:
        raise ValueError('exact_entry_app_service_required')
    feed = new['services']['feed']
    if (feed.get('restart'), feed.get('mem_limit'), feed.get('cpus'), feed.get('read_only')) != ('unless-stopped', '1g', 2, True):
        raise ValueError('original_survivors63_app_resource_or_safety_drift')
    if 'research_lab.cpc_successor_v1.run_coverage_feed_v2' not in feed.get('command', []):
        raise ValueError('source_owner_drift')
    for previous, replacement in ((OLD, NEW), (OLDRES, NEWRES), (OLDMARKET, NEWMARKET)):
        argument = CROOT+'/'+previous
        if feed['command'].count(argument) != 1:
            raise ValueError('command_path_not_unique:'+previous)
        feed['command'][feed['command'].index(argument)] = CROOT+'/'+replacement
        mount = str(ROOT/previous)+':'+argument+':ro'
        if feed['volumes'].count(mount) != 1:
            raise ValueError('mount_path_not_unique:'+previous)
        feed['volumes'][feed['volumes'].index(mount)] = str(ROOT/replacement)+':'+CROOT+'/'+replacement+':ro'
    feed['mem_limit'], feed['cpus'] = '2g', 4
    if len({v.split(':')[1] for v in feed['volumes']}) != len(feed['volumes']):
        raise ValueError('duplicate_mount')
    return new


def child(mode, backup):
    return subprocess.check_output(['docker', 'exec', '-w', CROOT, MANAGER,
        'env', 'PYTHONPATH='+CROOT, 'python3', '/tmp/deploy_successor_full_universe.py',
        mode, '--container', '--backup', str(backup).replace(str(ROOT), CROOT)], text=True)


def container_action(mode, backup):
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.successor_demo_consumer_v2 import unsafe_reservation
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    with maintenance_lock():
        policy = load(ROOT/POLICY)
        original = load(backup/'activation.json')
        if mode == 'pause':
            if policy != original:
                raise ValueError('activation_changed_before_pause')
            atomic(ROOT/POLICY, dict(original, orders_enabled=False))
        elif mode == 'refresh':
            if policy.get('orders_enabled') is not False:
                raise ValueError('entries_must_be_paused')
            import signal
            expected = ['python3', '-m', 'execution_layer_v4.successor_demo_consumer_v2', '--root', str(ROOT)]
            found = []
            for proc in Path('/proc').iterdir():
                if not proc.name.isdigit():
                    continue
                try:
                    parts = (proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
                except (OSError, UnicodeError):
                    continue
                if parts == expected:
                    found.append(int(proc.name))
            if not 1 <= len(found) <= 3:
                raise ValueError('bounded_exact_consumer_required')
            for pid in found:
                os.kill(pid, signal.SIGTERM)
            print(json.dumps(dict(refreshed_exact_child=found, manager_restarted=False)))
            return
        elif mode == 'enable':
            from tools.verify_successor_full_universe import verify
            from execution_layer_v4.src.successor_dispatch_v2 import validate_activation
            member = load(ROOT/NEW)
            expected = dict(original, membership_path=NEW, membership_sha256=member['membership_sha256'], orders_enabled=False)
            if policy != expected:
                raise ValueError('activation_scope_drift')
            accepted = verify(ROOT)
            if not accepted['accepted']:
                raise ValueError('full_universe_acceptance_not_ready:'+','.join(k for k,v in accepted['checks'].items() if not v))
            ledger_path = ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
            if not ledger_path.is_file():
                raise ValueError('existing_reservation_ledger_required_no_creation')
            ledger = SuccessorReservations(ledger_path)
            if any(unsafe_reservation(row) for row in ledger.active()):
                raise ValueError('unsafe_reservation_blocks_enable')
            expected['orders_enabled'] = original['orders_enabled']
            limits = load(ROOT/'research_lab/config/cpc_successor_operator_limits_v2.json')
            entry = load(ROOT/'research_lab/config/cpc_successor_entry_window_v2.json')
            entry_hash = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()
            validate_activation(expected, limits, member['membership_sha256'], entry_hash)
            atomic(ROOT/POLICY, expected)
        else:
            raise ValueError('unsupported_container_operation')
    print(json.dumps(dict(mode=mode, orders_enabled=load(ROOT/POLICY)['orders_enabled'])))


def validate_file_list(names):
    if len(set(names)) != len(names) or not names:
        raise ValueError('invalid_deploy_file_list')
    prefixes = ('research_lab/cpc_successor_v1/', 'research_lab/config/', 'execution_layer_v4/', 'tools/')
    for name in names:
        if (not isinstance(name, str) or '\\' in name or name.startswith('/')
                or '..' in Path(name).parts or not name.startswith(prefixes)
                or '/runtime/' in name or name == POLICY or name in SEALED
                or Path(name).suffix not in ('.py', '.json', '.html', '.js')):
            raise ValueError('unsafe_deploy_target:'+str(name))
    if not {NEW, NEWRES, NEWMARKET}.issubset(names):
        raise ValueError('all_scope_artifacts_required')
    return names


def install_file(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    pending = target.with_name(target.name+'.full-universe-code')
    shutil.copyfile(source, pending)
    os.chmod(pending, target.stat().st_mode & 0o777 if target.exists() else 0o644)
    pending.replace(target)


def main():
    global ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('backup', 'pause', 'stop', 'install', 'refresh', 'test', 'activate', 'start', 'enable', 'verify', 'rollback'))
    parser.add_argument('--backup', type=Path)
    parser.add_argument('--stage', type=Path)
    parser.add_argument('--files', nargs='+')
    parser.add_argument('--test-modules', nargs='+')
    parser.add_argument('--container', action='store_true')
    args = parser.parse_args()
    if args.container:
        ROOT = Path(CROOT)
        container_action(args.mode, args.backup)
        return
    sys.path.insert(0, str(ROOT))
    if args.mode == 'backup':
        cfg = call('app.config', APP)
        compose(cfg)
        files = validate_file_list(args.files or DEFAULT_FILES)
        backup = ROOT/'backups'/('successor_full_universe_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(mode=0o700)
        atomic(backup/'compose.json', cfg)
        atomic(backup/'activation.json', load(ROOT/POLICY))
        before = dict(files=files, targets={n:sha(ROOT/n) for n in files},
                      sealed={n:sha(ROOT/n) for n in SEALED}, owners=owners(), compose_hash=sha(backup/'compose.json'))
        for name, seal in before['targets'].items():
            if seal is not None:
                target = backup/name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT/name, target)
        atomic(backup/'before.json', before)
        print(json.dumps(dict(backup=str(backup), files_count=len(files), ledger_restore_forbidden=True)))
        return
    backup = args.backup
    if not backup or backup.resolve().parent != (ROOT/'backups').resolve():
        raise ValueError('exact_full_universe_backup_required')
    before, old = load(backup/'before.json'), load(backup/'compose.json')
    if sha(backup/'compose.json') != before['compose_hash'] or any(sha(ROOT/n) != seal for n,seal in before['sealed'].items()):
        raise ValueError('backup_strategy_risk_or_protection_drift')
    if owners() != before['owners']:
        raise ValueError('non_source_container_owner_drift')
    if args.mode in ('pause', 'refresh'):
        print(child(args.mode, backup))
        return
    if args.mode == 'stop':
        if load(ROOT/POLICY).get('orders_enabled') is not False:
            raise ValueError('entries_must_be_paused')
        print(json.dumps(dict(stop_job=call('app.stop', APP))))
        return
    if args.mode == 'install':
        if call('app.get_instance', APP)['state'] != 'STOPPED':
            raise ValueError('stop_only_source_app_before_install')
        if load(ROOT/POLICY) != dict(load(backup/'activation.json'), orders_enabled=False):
            raise ValueError('paused_original_activation_required')
        if not args.stage or not args.stage.is_dir():
            raise ValueError('explicit_stage_required')
        for name in before['files']:
            if sha(ROOT/name) != before['targets'][name] or not (args.stage/name).is_file():
                raise ValueError('target_or_stage_drift:'+name)
        # Parse/validate proposed contract with the staged implementation.
        import importlib.util
        spec = importlib.util.spec_from_file_location('research_lab.cpc_successor_v1.full_staged_contract', args.stage/'research_lab/cpc_successor_v1/full_universe_contract_v2.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        member = load(args.stage/NEW)
        module.validate_full_universe(member)
        for name in before['files']:
            install_file(args.stage/name, ROOT/name)
        atomic(ROOT/POLICY, dict(load(backup/'activation.json'), orders_enabled=False,
               membership_path=NEW, membership_sha256=member['membership_sha256']))
        atomic(backup/'installed.json', {name:sha(ROOT/name) for name in before['files']})
        # Do not publish old or synthetic plans into the new generation.
        outbox = ROOT/'research_lab/runtime/entry_v2_coverage/signal_plans.json'
        if outbox.exists():
            shutil.copy2(outbox, backup/'signal_plans.before.json')
        from research_lab.cpc_successor_v1.signal_plan_v2 import digest
        entry_hash = hashlib.sha256(json.dumps(load(ROOT/'research_lab/config/cpc_successor_entry_window_v2.json'), sort_keys=True).encode()).hexdigest()
        empty = dict(schema_version='CPCSuccessorSignalOutboxV2', published_at_ms=int(time.time()*1000),
            runtime_authority='NONE', execution_authority='NONE', orders_enabled=False, eligible_for_execution=False,
            membership_sha256=member['membership_sha256'], entry_policy_sha256=entry_hash, plans=[],
            consumer_state='V4_DISPATCH_NOT_ACTIVE', deadline_mode='ORIGINAL_CLOSE_PLUS_15S')
        empty['snapshot_hash'] = digest(empty)
        atomic(outbox, empty)
        print(json.dumps(dict(installed_files=len(before['files']), entries_paused=True, ledger_preserved=True)))
        return
    if args.mode == 'rollback':
        if call('app.get_instance', APP)['state'] != 'STOPPED' or load(ROOT/POLICY).get('orders_enabled') is not False:
            raise ValueError('pause_entries_and_stop_only_source_before_rollback')
        cfg = call('app.config', APP)
        if cfg not in (old, compose(old)):
            raise ValueError('concurrent_compose_change')
        for name, seal in before['targets'].items():
            if seal is not None:
                if sha(backup/name) != seal:
                    raise ValueError('rollback_preimage_corrupted:'+name)
        for name, seal in before['targets'].items():
            if seal is not None:
                install_file(backup/name, ROOT/name)
        atomic(ROOT/POLICY, dict(load(backup/'activation.json'), orders_enabled=False))
        print(json.dumps(dict(rollback_job=call('app.update', APP, {'custom_compose_config':old}),
                              entries_paused=True, ledger_preserved=True, new_artifacts_retained_inactive=True)))
        return
    installed = load(backup/'installed.json')
    if any(sha(ROOT/name) != seal for name,seal in installed.items()):
        raise ValueError('installed_code_drift')
    if args.mode == 'test':
        if not args.test_modules:
            raise ValueError('explicit_regression_modules_required')
        result = subprocess.run(['docker', 'exec', '-w', CROOT, MANAGER, 'python3', '-m', 'unittest', *args.test_modules],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        (backup/'linux-tests.txt').write_text(result.stdout)
        print(result.stdout)
        if result.returncode:
            raise ValueError('full_universe_linux_regression_failed')
        atomic(backup/'tests.json', dict(passed=True, hashes=installed, modules=args.test_modules))
        return
    if args.mode in ('activate', 'start', 'enable'):
        tested = load(backup/'tests.json')
        if tested.get('passed') is not True or tested.get('hashes') != installed:
            raise ValueError('tested_exact_installed_code_required')
        if args.mode == 'activate':
            if call('app.config', APP) != old:
                raise ValueError('concurrent_app_edit')
            job = call('app.update', APP, {'custom_compose_config':compose(old)})
        elif args.mode == 'start':
            if call('app.config', APP) != compose(old):
                raise ValueError('full_compose_required')
            job = call('app.start', APP)
        else:
            if call('app.config', APP) != compose(old) or call('app.get_instance', APP)['state'] != 'RUNNING':
                raise ValueError('running_full_app_required')
            print(child('enable', backup))
            return
        atomic(backup/(args.mode+'-job.json'), dict(job=job))
        print(json.dumps(dict(mode=args.mode, job=job, entries_paused=True)))
        return
    if args.mode == 'verify':
        from tools.verify_successor_full_universe import verify
        proof = verify(ROOT, require_active=True)
        proof.update(backup=str(backup), owners_unchanged=True, sealed_unchanged=True)
        atomic(backup/'verified.json', proof)
        print(json.dumps(proof))
        if not proof['accepted']:
            raise ValueError('full_universe_live_verification_failed')


if __name__ == '__main__':
    main()

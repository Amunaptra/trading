"""Scoped TrueNAS feed restart-policy repair; never alters trading authority."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path('/mnt/SlotEng/Project/trading')
APP = 'trading-entry-v2'
FEED = 'ix-trading-entry-v2-feed-1'


def call(method, *args):
    from truenas_api_client import Client
    try:
        with Client() as client:
            return client.call(method, *args)
    except Exception as exc:
        raise RuntimeError(method + ':' + type(exc).__name__) from None


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def write(path, value, mode=0o600):
    pending = path.with_name(path.name + '.startup-pending')
    with pending.open('w') as stream:
        os.chmod(pending, mode)
        json.dump(value, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    pending.replace(path)


def containers():
    ids = subprocess.check_output(['docker', 'ps', '-aq'], text=True).split()
    rows = json.loads(subprocess.check_output(['docker', 'inspect', *ids], text=True))
    return {r['Name'].lstrip('/'): {
        'started': r['State']['StartedAt'], 'status': r['State']['Status'],
        'restart_count': r['RestartCount'], 'oom': r['State']['OOMKilled'],
        'restart_policy': r['HostConfig']['RestartPolicy']['Name'],
        'memory_limit': r['HostConfig']['Memory'],
        'health': r['State'].get('Health', {}).get('Status')
    } for r in rows}


def sealed():
    paths = []
    for folder in ('research_lab/cpc_successor_v1', 'research_lab/config',
                   'execution_layer_v4/src', 'execution_layer_v4/config'):
        paths += [p for p in (ROOT / folder).rglob('*')
                  if p.is_file() and p.suffix in ('.py', '.json')]
    paths += [ROOT / 'execution_layer_v4/successor_demo_consumer_v2.py']
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(set(paths))}


def source():
    def read(relative):
        try:
            return json.loads((ROOT / relative).read_text())
        except (OSError, ValueError):
            return {}
    row = read('research_lab/runtime/entry_v2_coverage/status.json')
    consumer = read('execution_layer_v4/runtime/successor_demo_consumer_v2.json')
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    return {'now_ms': now, 'age_ms': now - row.get('generated_at_ms', 0),
            'status': {k: row.get(k) for k in ('generated_at_ms', 'started_at_ms',
                'health_state', 'health_reasons', 'connected', 'subscription_acknowledged',
                'membership_sha256', 'counters', 'missing_context_symbols',
                'missing_current_closed_symbols', 'rest_error', 'last_ws_error')},
            'symbol_count': len(row.get('symbols', [])),
            'consumer': {k: consumer.get(k) for k in
                ('generated_at_ms', 'state', 'orders_enabled', 'symbol_count',
                 'source_handoff_state', 'quote_feed', 'active_reservations')}}


def target(old):
    if set(old.get('services', {})) != {'feed'}:
        raise ValueError('unexpected_app_scope')
    feed = old['services']['feed']
    command = feed.get('command', [])
    if ('research_lab.cpc_successor_v1.run_coverage_feed_v2' not in command
            or (feed.get('mem_limit'), feed.get('cpus')) != ('1g', 2)
            or feed.get('restart') not in ('on-failure', 'on-failure:3', 'unless-stopped')):
        raise ValueError('unexpected_feed_configuration')
    new = deepcopy(old)
    new['services']['feed']['restart'] = 'unless-stopped'
    return new


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('inspect', 'repair', 'status', 'start', 'verify', 'blocked', 'rollback'))
    parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    cfg = call('app.config', APP)
    if args.mode == 'inspect':
        methods = call('core.get_methods', 'app')
        print(json.dumps({'app_state': call('app.get_instance', APP)['state'],
            'feed': containers().get(FEED), 'compose_hash': digest(cfg),
            'restart': cfg['services']['feed'].get('restart'),
            'methods': {k: {a: methods[k].get(a) for a in ('job', 'description', 'accepts')}
                        for k in ('app.start', 'app.update')},
            'source': source()}))
        return
    if args.mode == 'repair':
        new = target(cfg)
        if cfg == new:
            raise ValueError('already_fixed_use_existing_backup')
        before_owners = containers()
        if before_owners[FEED]['status'] != 'exited':
            raise ValueError('feed_state_changed_reinspect')
        backup = ROOT / 'backups' / ('successor_feed_startup_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(mode=0o700)
        write(backup / 'app-config-before.json', cfg)
        write(backup / 'before.json', {'owners': before_owners, 'sealed': sealed(),
            'compose_hash': digest(cfg), 'target_hash': digest(new), 'source': source()})
        if call('app.config', APP) != cfg:
            raise ValueError('concurrent_app_edit')
        job = call('app.update', APP, {'custom_compose_config': new})
        write(backup / 'update-job.json', {'job': job})
        print(json.dumps({'backup': str(backup), 'job': job, 'changed': 'services.feed.restart only'}))
        return
    backup = args.backup
    if not backup or backup.resolve().parent != (ROOT / 'backups').resolve():
        raise ValueError('exact_backup_required')
    old = json.loads((backup / 'app-config-before.json').read_text())
    before = json.loads((backup / 'before.json').read_text())
    if digest(old) != before['compose_hash'] or sealed() != before['sealed']:
        raise ValueError('backup_or_strategy_risk_code_drift')
    expected = target(old)
    if cfg not in (old, expected):
        raise ValueError('unexpected_app_config_drift')
    if args.mode == 'rollback':
        job = call('app.update', APP, {'custom_compose_config': old})
        print(json.dumps({'rollback_job': job, 'ledger_and_authority_unchanged': True}))
        return
    if args.mode == 'start':
        if cfg != expected:
            raise ValueError('restart_policy_not_applied')
        state = call('app.get_instance', APP)['state']
        if state != 'STOPPED':
            print(json.dumps({'state': state, 'start_not_required': True})); return
        job = call('app.start', APP)
        write(backup / 'start-job.json', {'job': job})
        print(json.dumps({'start_job': job})); return
    jobs = []
    for name in ('update-job.json', 'start-job.json'):
        if (backup / name).exists():
            job = json.loads((backup / name).read_text())['job']
            rows = call('core.get_jobs', [['id', '=', job]])
            jobs += [{k: r.get(k) for k in ('id', 'state', 'progress')} for r in rows]
    current = containers()
    drift = [name for name, value in before['owners'].items()
             if name != FEED and current.get(name) != value]
    result = {'at': datetime.now(timezone.utc).isoformat(), 'backup': str(backup),
        'jobs': jobs, 'app_state': call('app.get_instance', APP)['state'],
        'compose_exact': cfg == expected, 'feed': current.get(FEED),
        'other_owner_drift': drift, 'sealed_unchanged': True, 'source': source()}
    if args.mode == 'blocked':
        if cfg != expected or drift or result['app_state'] != 'STOPPED':
            raise ValueError('blocked_state_not_confirmed')
        result['startup_restored'] = False
        result['blocker'] = 'selected_public_symbol_1000000BOBUSDT_SETTLING'
        result['restart_loop_stopped'] = True
        result['cold_boot_tested'] = False
        write(backup / 'blocked.json', result)
        write(ROOT / 'research_lab/reports/successor_feed_startup_blocked_20261005.json', result, 0o644)
    if args.mode == 'verify':
        if (cfg != expected or drift or result['app_state'] != 'RUNNING'
                or result['feed']['status'] != 'running'
                or result['feed']['restart_policy'] != 'unless-stopped'
                or not 0 <= result['source']['age_ms'] <= 20000):
            raise ValueError('startup_verification_not_ready')
        write(backup / 'verified.json', result)
        write(ROOT / 'research_lab/reports/successor_feed_startup_verified_20261005.json', result, 0o644)
    print(json.dumps(result))


if __name__ == '__main__':
    main()

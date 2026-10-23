"""Scoped, staged CPC data rollout. No exchange or V4 risk modifications."""
import argparse
import copy
import hashlib
import json
import pathlib
import shutil
import subprocess
import time

ROOT = pathlib.Path('/mnt/SlotEng/Project/trading')
STAGE = pathlib.Path('/var/tmp/cpc-data-20260910/stage')
BACKUP = pathlib.Path('/var/tmp/cpc-data-20260910/backup')
PACKAGE = pathlib.Path('research_lab/alpha_program_v1')
MODULES = [
    'shared_public_capture.py', 'shared_public_protocol.py', 'shared_public_store.py',
    'cpc_source_adapter.py', 'cpc_derivative_features.py', 'cpc_demo_decision.py',
    'cpc_feature_snapshot.py', 'cpc_snapshot_service.py',
    'liquidation_stabilization_forward_capture.py',
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install():
    BACKUP.mkdir(parents=True, exist_ok=False)
    evidence = []
    for name in MODULES:
        source = STAGE / PACKAGE / name
        target = ROOT / PACKAGE / name
        assert source.is_file() and target.parent.resolve().is_relative_to(ROOT)
        existed = target.exists()
        if existed:
            shutil.copy2(target, BACKUP / name)
        # Existing ACLs survive in-place writes; new files inherit Project ACL.
        shutil.copyfile(source, target)
        assert digest(source) == digest(target)
        evidence.append({'name': name, 'existed': existed, 'sha256': digest(target)})
    (BACKUP/'manifest.json').write_text(json.dumps(evidence, indent=2))
    print(json.dumps(evidence), flush=True)


def configure(mode):
    from truenas_api_client import Client
    with Client() as api:
        current = api.call('app.config', 'trading')
        archive = BACKUP/f'compose.before-{mode}.json'
        if archive.exists():
            archive = BACKUP/f'compose.before-{mode}-{time.time_ns()}.json'
        archive.write_text(json.dumps(current, indent=2))
        archive.chmod(0o600)
        updated = copy.deepcopy(current)
        services = updated['services']
        if mode == 'public':
            # Idempotent re-apply: replace only these two scoped services.
            common = {'image': 'trading-runtime:20260902', 'pull_policy': 'never',
                      'user': '1000:1000', 'working_dir': '/srv/ai-server/trading',
                      'volumes': [str(ROOT)+':/srv/ai-server/trading'],
                      'environment': {'HOME': '/srv/ai-server/trading',
                                      'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONUNBUFFERED': '1',
                                      'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'},
                      'restart': 'unless-stopped', 'mem_limit': '768m', 'cpus': 1.0,
                      'logging': {'driver': 'json-file', 'options': {'max-size': '10m', 'max-file': '3'}}}
            capture = copy.deepcopy(common)
            # Binance REST egress is already proven for the host-networked
            # collector. Use the same path; bridge DNS/egress can be delayed
            # during TrueNAS app recreation and must not gate Trading startup.
            capture['network_mode'] = 'host'
            capture['command'] = ['python', '-m', 'research_lab.alpha_program_v1.shared_public_capture',
                                  '--request-interval-seconds', '1',
                                  '--close-repair-interval-seconds', '0.1', '--request-budget', '240',
                                  '--close-repair-workers', '8']
            capture['healthcheck'] = {
                'test': ['CMD', 'python', '-m', 'research_lab.alpha_program_v1.shared_public_capture', '--healthcheck'],
                'interval': '30s', 'timeout': '8s', 'retries': 4, 'start_period': '120s'}
            services['shared-public-capture'] = capture
            snapshot = copy.deepcopy(common)
            snapshot['depends_on'] = {'shared-public-capture': {'condition': 'service_healthy'}}
            snapshot['command'] = ['python', '-m', 'research_lab.alpha_program_v1.cpc_snapshot_service',
                                   '--root', '/srv/ai-server/trading', '--interval-seconds', '60']
            # Local legacy source was verified public; older records predate
            # the explicit environment field. Reader still verifies provenance.
            snapshot['command'] += ['--legacy-public-oi-endpoint',
                                    'https://fapi.binance.com/futures/data/openInterestHist']
            services['cpc-snapshot'] = snapshot
        elif mode == 'oi':
            membership = json.loads((ROOT/'research_lab/runtime/shared_public_universe.json').read_text())
            assert membership['market_environment'] == 'binance_usdm_public'
            assert len(membership['symbols']) >= 50
            cmd = services['liquidation-collector']['command']
            assert '--oi-symbols-file' not in cmd
            services['liquidation-collector']['command'] = cmd + [
                '--oi-symbols-file', '/srv/ai-server/trading/research_lab/runtime/shared_public_universe.json']
        else:
            raise ValueError(mode)
        changed = [k for k in services if services[k] != current['services'].get(k)]
        allowed = {'shared-public-capture', 'cpc-snapshot'} if mode == 'public' else {'liquidation-collector'}
        assert set(changed).issubset(allowed), 'Unexpected service changes'
        if not changed:
            print('NO_CHANGE')
            return
        (BACKUP/f'compose.after-{mode}.json').write_text(json.dumps(updated, indent=2))
        (BACKUP/f'compose.after-{mode}.json').chmod(0o600)
        print(json.dumps({'changed_services': changed}), flush=True)
        raise RuntimeError('Prepared only: TrueNAS app.update recreates all Trading services. '
                           'Use the scoped OI config activation helper for OI rollout.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['install', 'public', 'oi'])
    mode = parser.parse_args().mode
    if mode == 'install':
        install()
    else:
        configure(mode)


if __name__ == '__main__':
    main()

"""Prepare and activate the operator-authorized Trading TrueNAS migration."""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path('/mnt/SlotEng/Project/trading')
WORK = ROOT / '.migration/20260910-cutover'
IMAGE_ID = 'sha256:6663a2bcd9cc7f0eab7cca7e994cf9d9515537b5e965f4c3a2efbf0c66b4bfff'

def run(*args):
    return subprocess.check_output(args, text=True).strip()

def api(method, *args):
    from truenas_api_client import Client
    with Client() as client:
        return client.call(method, *args)

def prepare():
    assert run('docker', 'image', 'inspect', 'trading-runtime:20260902', '--format', '{{.Id}}') == IMAGE_ID
    config = json.loads(run('docker', 'compose', '--profile', '*', '-f', str(ROOT / 'deploy/truenas/compose.yaml'), 'config', '--format', 'json'))
    assert len(config['services']) == 12
    for name, service in config['services'].items():
        service.pop('build', None)
        service.pop('container_name', None)
        service.pop('profiles', None)
        service['pull_policy'] = 'never'
        for volume in service.get('volumes', []):
            assert volume.get('type') == 'bind' and volume['source'] == '/mnt/SENG/trading', name
            volume['source'] = str(ROOT)
    config.pop('name', None)
    WORK.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = WORK / 'compose.active.json'
    if path.exists():
        assert json.loads(path.read_text()) == config, 'Prepared config differs'
    else:
        with path.open('x') as stream:
            path.chmod(0o600)
            json.dump(config, stream, indent=2)
    subprocess.run(['docker', 'compose', '-f', str(path), 'config', '--quiet'], check=True)
    print(json.dumps({'prepared': True, 'services': sorted(config['services']), 'path': str(path)}))

def activate():
    assert (WORK / 'source_frozen_and_delta_verified').is_file(), 'Source freeze verification required'
    assert not api('app.query', [['id', '=', 'trading']]), 'Target app already exists'
    config = json.loads((WORK / 'compose.active.json').read_text())
    job = api('app.create', {'app_name': 'trading', 'custom_app': True, 'custom_compose_config': config})
    (WORK / 'create-job.json').write_text(json.dumps({'job': job}))
    print(json.dumps({'job': job}))

if __name__ == '__main__':
    {'prepare': prepare, 'activate': activate}[sys.argv[1]]()

"""Prepare inert, network-isolated migration validation; never start services."""
import json
import pathlib
import subprocess

ROOT = pathlib.Path('/mnt/SlotEng/Project/trading')
OLD = '/mnt/SENG/trading'

def main():
    raw = subprocess.check_output([
        'docker', 'compose', '--profile', '*', '-f',
        str(ROOT / 'deploy/truenas/compose.yaml'), 'config', '--format', 'json',
    ])
    config = json.loads(raw)
    services = config['services']
    for name, service in services.items():
        service.pop('build', None)
        service.pop('container_name', None)
        service.pop('ports', None)
        service.pop('healthcheck', None)
        service.pop('depends_on', None)
        service.pop('networks', None)
        service['network_mode'] = 'none'
        service['restart'] = 'no'
        service['read_only'] = True
        service['profiles'] = ['migration-offline']
        service['entrypoint'] = ['python', '-c']
        service['command'] = ["import pathlib; assert pathlib.Path('/srv/ai-server/trading').is_dir(); print('OFFLINE_MOUNT_OK')"]
        for volume in service.get('volumes', []):
            if volume.get('type') != 'bind' or volume.get('source') != OLD:
                raise RuntimeError('Unexpected persistent mount in ' + name)
            volume['source'] = str(ROOT)
            volume['read_only'] = True
    config['name'] = 'trading-migration-offline'
    destination = ROOT / '.migration' / '20260910'
    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = destination / 'compose.offline.json'
    path.touch(mode=0o600, exist_ok=False)
    path.write_text(json.dumps(config, indent=2))
    subprocess.run(['docker', 'compose', '-f', str(path), '--profile', '*', 'config', '--quiet'], check=True)
    print(json.dumps({'services': sorted(services), 'validated': True, 'started': False, 'path': str(path)}))

if __name__ == '__main__':
    main()

"""Prepare an inert Merit Slot staging compose; do not create or start it."""
import json
import pathlib
import subprocess

ROOT = pathlib.Path('/mnt/SlotEng/Project/merit-slot-tech')
WORK = ROOT / '.migration/20260910'
IMAGE = 'merit-slot-tech:local'

def run(*args):
    return subprocess.check_output(args, text=True).strip()

def main():
    image_id = run('docker', 'image', 'inspect', IMAGE, '--format', '{{.Id}}')
    data = {
        'services': {
            'merit-slot-tech': {
                'image': IMAGE,
                'pull_policy': 'never',
                'command': ['node', '--env-file=/run/secrets/merit-slot-tech.env', 'server/dist/index.js'],
                'environment': {'LIBRARY_ROOT': '/app/server/library', 'NODE_ENV': 'production', 'PORT': '3000', 'REQUIRE_STRONG_SECRETS': 'true'},
                'ports': ['3000:3000'],
                'restart': 'unless-stopped',
                'healthcheck': {'interval': '30s', 'retries': 3, 'start_period': '30s', 'timeout': '10s', 'test': ['CMD', 'node', '-e', "fetch('http://localhost:3000/api/health').then(r => r.ok ? process.exit(0) : process.exit(1)).catch(() => process.exit(1))"]},
                'volumes': [
                    {'type': 'bind', 'source': str(ROOT / 'app/.env.production'), 'target': '/run/secrets/merit-slot-tech.env', 'read_only': True},
                    {'type': 'bind', 'source': str(ROOT / 'data'), 'target': '/app/server/data'},
                    {'type': 'bind', 'source': str(ROOT / 'uploads'), 'target': '/app/server/uploads'},
                    {'type': 'bind', 'source': str(ROOT / 'library'), 'target': '/app/server/library'},
                ],
            }
        }
    }
    WORK.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = WORK / 'compose.staging.json'
    path.write_text(json.dumps(data, indent=2))
    path.chmod(0o600)
    print(json.dumps({'image_id': image_id, 'compose': str(path), 'service': 'merit-slot-tech', 'created': False, 'started': False}))

if __name__ == '__main__':
    main()

"""Scoped TrueNAS successor rollout. Never updates or restarts app 'trading'."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

ROOT = Path('/mnt/SlotEng/Project/trading')
STAMP = '20261001T165639Z'
BACKUP = ROOT / 'backups' / ('successor_selection_controls_' + STAMP)
FILES = [
    'research_lab/cpc_successor_v1/orchestrator.py',
    'research_lab/cpc_successor_v1/run_structure_sweep.py',
    'research_lab/cpc_successor_v1/run_forward_capture.py',
    'research_lab/cpc_successor_v1/materializer.py',
    'research_lab/config/cpc_successor_forward_capture_v1.json',
    'execution_layer_v4/ui/app.py', 'execution_layer_v4/ui/static/app.js',
    'execution_layer_v4/ui/templates/index.html',
    'execution_layer_v4/tests/test_ui_successor_overview.py',
    'research_lab/cpc_successor_v1/tests/test_orchestrator.py',
    'research_lab/cpc_successor_v1/tests/test_forward_capture.py',
    'research_lab/cpc_successor_v1/tests/test_materializer.py',
    'deploy/truenas/cpc_successor_phase8b_app.json',
    'docs/ops/CURRENT_PROJECT_HANDOFF.md', 'CHANGELOG_AFTER_FULL_BACKUP.md',
    'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md',
]
NEW_FILES = ['research_lab/cpc_successor_v1/tests/test_selection_audit.py',
             'docs/arch/cpc_successor_v1/ADR-002-measurement-admission-controls.md']


def call(method, *args):
    return json.loads(subprocess.check_output(['midclt', 'call', method, *args], text=True))


def state():
    return subprocess.check_output(['docker', 'inspect', 'ix-trading-collector-1',
        'ix-trading-shared-public-capture-1', 'ix-trading-v4-manager-1', 'ix-trading-v4-sync-1',
        'ix-trading-successor-sweep-1', 'ix-trading-successor-capture-1',
        '--format', '{{.Name}} {{.State.StartedAt}} {{.RestartCount}}'], text=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['backup', 'install', 'activate'])
    parser.add_argument('--stage', type=Path)
    args = parser.parse_args()
    if args.mode == 'backup':
        BACKUP.mkdir(parents=True, exist_ok=False)
        with tarfile.open(BACKUP / 'source.tar', 'w') as archive:
            for name in FILES:
                archive.add(ROOT/name, arcname=name)
        (BACKUP/'app-config.json').write_text(json.dumps(call('app.config', 'trading-successor'), indent=2))
        (BACKUP/'containers-before.txt').write_text(state())
        (BACKUP/'before-hashes.json').write_text(json.dumps({name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                                                          for name in FILES}, indent=2))
        (BACKUP/'new-files.json').write_text(json.dumps(NEW_FILES))
        print(BACKUP)
    elif args.mode == 'install':
        prior = json.loads((BACKUP/'before-hashes.json').read_text())
        if args.stage is None or not args.stage.is_dir():
            raise RuntimeError('stage_missing')
        for name, expected in prior.items():
            current = hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
            staged = hashlib.sha256((args.stage/name).read_bytes()).hexdigest()
            if current != expected and current != staged:
                raise RuntimeError('concurrent_live_edit:' + name)
        for name in FILES + NEW_FILES:
            if not (args.stage/name).is_file():
                raise RuntimeError('staged_file_missing:' + name)
        for name in FILES + NEW_FILES:
            target = ROOT/name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(args.stage/name, target)
        print('INSTALLED; activation separate after tests')
    else:
        cfg = call('app.config', 'trading-successor')
        mount = str(ROOT/'data_lake/cpc_successor/selection_audit') + ':/' + 'srv/ai-server/trading/data_lake/cpc_successor/selection_audit:rw'
        (ROOT/'data_lake/cpc_successor/selection_audit').mkdir(parents=True, exist_ok=True)
        volumes = cfg['services']['sweep']['volumes']
        if mount not in volumes:
            volumes.append(mount)
        print('SUCCESSOR_APP_UPDATE_JOB', call('app.update', 'trading-successor',
              json.dumps({'custom_compose_config': cfg})))


if __name__ == '__main__':
    main()

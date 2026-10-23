"""Install approved shared OI scope and restart only its existing writer."""
import hashlib
import json
import pathlib
import shutil
import subprocess
import time

ROOT = pathlib.Path('/mnt/SlotEng/Project/trading')
STAGE = pathlib.Path('/var/tmp/cpc-oi-20260911/stage')
BACKUP = pathlib.Path('/var/tmp/cpc-oi-20260911/backup')
FILES = ['research_lab/alpha_program_v1/liquidation_stabilization_forward_capture.py',
         'research_lab/config/shared_oi_capture.json']


def main():
    universe = json.loads((ROOT/'research_lab/runtime/shared_public_universe.json').read_text())
    assert universe['market_environment'] == 'binance_usdm_public'
    assert len(universe['symbols']) >= 50
    assert 0 <= time.time()*1000-universe['received_at_ms'] <= 86400000
    BACKUP.mkdir(parents=True, exist_ok=False)
    before = subprocess.check_output(['docker', 'ps', '--filter',
              'label=com.docker.compose.project=ix-trading', '--format', '{{.ID}} {{.Names}}'], text=True)
    (BACKUP/'containers.before.txt').write_text(before)
    manifest = []
    for name in FILES:
        source, target = STAGE/name, ROOT/name
        assert source.is_file()
        existed = target.exists()
        if existed:
            saved = BACKUP/name
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, saved)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        sha = hashlib.sha256(source.read_bytes()).hexdigest()
        assert hashlib.sha256(target.read_bytes()).hexdigest() == sha
        manifest.append({'path': name, 'existed': existed, 'sha256': sha})
    (BACKUP/'manifest.json').write_text(json.dumps(manifest, indent=2))
    subprocess.run(['docker', 'exec', 'ix-trading-liquidation-collector-1', 'python', '-c',
        "import ast,pathlib; ast.parse(pathlib.Path('research_lab/alpha_program_v1/liquidation_stabilization_forward_capture.py').read_text()); print('SYNTAX_OK')"], check=True)
    subprocess.run(['docker', 'restart', 'ix-trading-liquidation-collector-1'], check=True)
    print(json.dumps({'backup': str(BACKUP), 'files': manifest}), flush=True)


if __name__ == '__main__':
    main()

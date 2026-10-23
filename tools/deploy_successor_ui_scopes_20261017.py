"""Narrow UI-only installation with preimage guards and graceful worker reload."""
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_ui_scopes_20261017')
UI = 'ix-trading-v4-ui-1'
PREIMAGES = {
    'execution_layer_v4/ui/app.py': '09236e31447b2597a540eb6fba280250d9c3694374788406bc65bc33910c6cff',
}


def main():
    spec = importlib.util.spec_from_file_location('guard', '/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard = importlib.util.module_from_spec(spec); spec.loader.exec_module(guard)
    guard.guards()
    policy = ROOT / 'execution_layer_v4/config/successor_evaluation_v2.json'
    assert guard.sha(policy) == '59fcad046b9c532b18f7c7243acf45e96b0f8b87ae2bcc090e1389f5c987778d'
    assert (STAGE / 'staged_verification.json').is_file(), 'staged_tests_required'
    proof = json.loads((STAGE / 'staged_verification.json').read_text())
    assert proof['tests_passed'] == 28 and proof['cold_scope_passed'] is True and proof['epoch_parity'] is True
    for name, digest in PREIMAGES.items():
        assert guard.sha(ROOT / name) == digest, 'concurrent_ui_edit:' + name
        assert guard.sha(STAGE / name) == proof['files'][name], 'unverified_stage:' + name
    command = subprocess.check_output(['sudo', 'docker', 'exec', UI, 'python', '-c',
        "from pathlib import Path;print(Path('/proc/1/cmdline').read_bytes().replace(bytes([0]),b' ').decode())"], text=True)
    assert 'gunicorn' in command and 'app:app' in command and '8094' in command
    containers = json.loads(subprocess.check_output(['sudo', 'docker', 'inspect', UI, 'ix-trading-v4-manager-1'], text=True))
    started = {c['Name']: c['State']['StartedAt'] for c in containers}
    backup = ROOT / ('backups/successor_ui_scopes_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(parents=True, exist_ok=False)
    for name in PREIMAGES:
        dest = backup / name; dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, dest)
    (backup / 'before.json').write_text(json.dumps(dict(files=PREIMAGES, containers_started_at=started), indent=2))
    for name in PREIMAGES:
        path = ROOT / name
        assert guard.sha(path) == PREIMAGES[name]
        pending = path.with_name(path.name + '.ui-scopes-stage')
        shutil.copy2(STAGE / name, pending)
        pending.replace(path)
    guard.guards()
    assert guard.sha(policy) == '59fcad046b9c532b18f7c7243acf45e96b0f8b87ae2bcc090e1389f5c987778d'
    subprocess.run(['sudo', 'docker', 'exec', UI, 'python', '-m', 'py_compile', '/srv/ai-server/trading/execution_layer_v4/ui/app.py'], check=True)
    subprocess.run(['sudo', 'docker', 'exec', UI, 'python', '-c',
                    'import os,signal;os.kill(1,signal.SIGHUP)'], check=True)
    after = json.loads(subprocess.check_output(['sudo', 'docker', 'inspect', UI, 'ix-trading-v4-manager-1'], text=True))
    assert {c['Name']: c['State']['StartedAt'] for c in after} == started
    receipt = dict(backup=str(backup), files={name: guard.sha(ROOT / name) for name in PREIMAGES},
                   financial_guards_unchanged=True, ui_graceful_hup_only=True, no_container_restart=True,
                   live_http_verification_pending=True)
    (backup / 'installed.json').write_text(json.dumps(receipt, indent=2))
    (STAGE / 'installed.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()

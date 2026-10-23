"""Publish only four dispatch documents with hashes and a recoverable backup.

Run from a staging directory; never restart services or alter execution files.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import tarfile

FILES = (
    'CHANGELOG_AFTER_FULL_BACKUP.md',
    'docs/ops/CURRENT_PROJECT_HANDOFF.md',
    'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md',
    'docs/arch/cpc_successor_v1/SUCCESSOR_DEMO_DISPATCH_V2.md',
)
ROOTS = ('/mnt/SlotEng/Project/trading', '/srv/ai-server/trading')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True, choices=ROOTS)
    parser.add_argument('--stage', required=True, type=Path)
    args = parser.parse_args()
    root = Path(args.root)
    stage = args.stage.resolve()
    if not root.is_dir() or not str(stage).startswith('/tmp/'):
        raise ValueError('invalid_document_publication_target')
    for name in FILES:
        if not (stage/name).is_file():
            raise ValueError('missing_staged_document:'+name)
    before = {name: sha(root/name) for name in FILES}
    after = {name: sha(stage/name) for name in FILES}
    backup = root/'backups'/('successor_dispatch_docs_v2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(exist_ok=False)
    (backup/'before.json').write_text(json.dumps(before, indent=2))
    with tarfile.open(backup/'before.tar', 'w') as archive:
        for name in FILES:
            if (root/name).is_file():
                archive.add(root/name, arcname=name)
    for name in FILES:
        if sha(root/name) != before[name]:
            raise ValueError('concurrent_document_edit:'+name)
    for name in FILES:
        target = root/name
        target.parent.mkdir(parents=True, exist_ok=True)
        pending = target.with_name(target.name+'.dispatch-docs-stage')
        shutil.copyfile(stage/name, pending)
        if target.exists():
            shutil.copystat(target, pending)
        pending.replace(target)
    if any(sha(root/name) != after[name] for name in FILES):
        raise ValueError('document_publication_mismatch')
    (backup/'installed.json').write_text(json.dumps(after, indent=2))
    print(json.dumps(dict(root=str(root), backup=str(backup), hashes=after)))


if __name__ == '__main__':
    main()

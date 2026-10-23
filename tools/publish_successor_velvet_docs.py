"""Publish incident docs only, preserving current remote preimages."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil

FILES=('CHANGELOG_AFTER_FULL_BACKUP.md','docs/ops/CURRENT_PROJECT_HANDOFF.md',
       'docs/arch/cpc_successor_v1/SUCCESSOR_VELVET_INCIDENT_20261005.md',
       'docs/arch/cpc_successor_v1/SUCCESSOR_BR_INCIDENT_20261005.md',
       'docs/arch/cpc_successor_v1/SUCCESSOR_PROTECTION_FAILURE_SAFETY_20261005.md')

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',required=True,
        choices=('/mnt/SlotEng/Project/trading','/srv/ai-server/trading'))
    parser.add_argument('--stage',required=True,type=Path);args=parser.parse_args()
    root=Path(args.root);stage=args.stage.resolve()
    if not root.is_dir() or not str(stage).startswith('/tmp/') or any(not(stage/n).is_file() for n in FILES):
        raise ValueError('document_publication_scope_invalid')
    before={n:sha(root/n) for n in FILES}
    backup=root/'backups'/('successor_velvet_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    for n in FILES:
        if(root/n).is_file():
            target=backup/n;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/n,target)
    for n in FILES:
        if sha(root/n)!=before[n]:raise ValueError('concurrent_document_edit')
        target=root/n;target.parent.mkdir(parents=True,exist_ok=True)
        pending=target.with_suffix('.incident-doc-stage');shutil.copyfile(stage/n,pending);pending.replace(target)
    after={n:sha(root/n) for n in FILES}
    if after!={n:sha(stage/n) for n in FILES}:raise ValueError('document_hash_mismatch')
    print(json.dumps(dict(backup=str(backup),hashes=after)))

if __name__=='__main__':main()

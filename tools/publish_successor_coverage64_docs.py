"""Publish only four capacity64 docs, with recoverable preimages; no restart."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile

FILES=('CHANGELOG_AFTER_FULL_BACKUP.md','docs/ops/CURRENT_PROJECT_HANDOFF.md',
       'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md',
       'docs/arch/cpc_successor_v1/SUCCESSOR_COVERAGE64_20261005.md')

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,
        choices=('/mnt/SlotEng/Project/trading','/srv/ai-server/trading'))
    p.add_argument('--stage',required=True,type=Path);a=p.parse_args()
    root=Path(a.root);stage=a.stage.resolve()
    if not root.is_dir() or not str(stage).startswith('/tmp/'):
        raise ValueError('document_publication_scope_invalid')
    if any(not(stage/n).is_file() for n in FILES):raise ValueError('staged_documents_missing')
    before={n:sha(root/n) for n in FILES};after={n:sha(stage/n) for n in FILES}
    backup=root/'backups'/('successor_coverage64_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(exist_ok=False)
    (backup/'before.json').write_text(json.dumps(before,indent=2))
    with tarfile.open(backup/'before.tar','w') as archive:
        for n in FILES:
            if (root/n).is_file():archive.add(root/n,arcname=n)
    for n in FILES:
        if sha(root/n)!=before[n]:raise ValueError('concurrent_document_edit:'+n)
        t=root/n;t.parent.mkdir(parents=True,exist_ok=True);pending=t.with_suffix('.capacity64-doc-stage')
        shutil.copyfile(stage/n,pending)
        os.chmod(pending,t.stat().st_mode&0o777 if t.exists() else 0o644)
        pending.replace(t)
    if any(sha(root/n)!=after[n] for n in FILES):raise ValueError('document_hash_mismatch')
    (backup/'installed.json').write_text(json.dumps(after,indent=2))
    print(json.dumps(dict(root=str(root),backup=str(backup),hashes=after)))

if __name__=='__main__':main()

"""Publish scoped documentation; preserve unrelated live handoff/changelog edits."""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_quote_docs')
FILES=('CHANGELOG_AFTER_FULL_BACKUP.md','docs/ops/CURRENT_PROJECT_HANDOFF.md',
       'docs/arch/cpc_successor_v1/SUCCESSOR_DEMO_QUOTE_LATENCY_FIX_20261005.md')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def main():
    backup=ROOT/'backups'/('successor_quote_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    hashes={n:sha(ROOT/n) for n in FILES}
    proposed={}
    for name in FILES:
        staged=(STAGE/name).read_text(encoding='utf-8-sig')
        target=ROOT/name
        if target.exists():
            copy=backup/name;copy.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,copy)
        if name.endswith('20261005.md'):
            if target.exists() and target.read_text(encoding='utf-8-sig')!=staged:
                raise ValueError('unexpected_existing_architecture_note')
            proposed[name]=staged
        else:
            begin=staged.index('\n## ')+1
            end=staged.index('\n## ',begin+1)
            section=staged[begin:end].strip()+'\n\n'
            current=target.read_text(encoding='utf-8-sig')
            if section.splitlines()[0] in current:raise ValueError('already_published_no_overwrite')
            split=current.index('\n')+1
            proposed[name]=current[:split]+'\n'+section+current[split:].lstrip('\n')
    for name in FILES:
        if sha(ROOT/name)!=hashes[name]:raise ValueError('concurrent_document_edit')
        target=ROOT/name;target.parent.mkdir(parents=True,exist_ok=True)
        pending=target.with_suffix('.quote-doc-stage')
        pending.write_text(proposed[name],encoding='utf-8')
        os.chmod(pending,target.stat().st_mode&0o777 if target.exists() else 0o644)
        pending.replace(target)
    print(json.dumps(dict(backup=str(backup),published=list(FILES),unrelated_live_sections_preserved=True)))


if __name__=='__main__':main()

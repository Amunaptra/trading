"""Publish only full-universe sections; back up and retain unrelated live edits."""
from datetime import datetime, timezone
import argparse
import os
from pathlib import Path
import shutil
from tools.deploy_successor_full_universe import ROOT, sha, atomic

STAGE=Path('/tmp/successor_full_docs')
FILES=('CHANGELOG_AFTER_FULL_BACKUP.md','docs/ops/CURRENT_PROJECT_HANDOFF.md',
       'docs/arch/cpc_successor_v1/SUCCESSOR_FULL_UNIVERSE_20261006.md')

def first_section(text):
    begin=text.index('\n## ')+1
    end=text.find('\n## ',begin+1)
    return text[begin:end if end>=0 else len(text)].strip()+'\n\n'

def merge_section(current, section):
    heading=section.splitlines()[0]
    if heading in current:
        begin=current.index(heading)
        if begin and current[begin-1]!='\n': raise ValueError('heading_not_at_line_start')
        end=current.find('\n## ',begin+len(heading))
        return current[:begin]+section+(current[end+1:] if end>=0 else '')
    split=current.index('\n')+1
    return current[:split]+'\n'+section+current[split:].lstrip('\n')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--ops-only',action='store_true',help='Merge handoff/changelog only; never overwrite architecture content')
    args=parser.parse_args()
    files=FILES[:2] if args.ops_only else FILES
    backup=ROOT/'backups'/('successor_full_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    hashes={name:sha(ROOT/name) for name in files}
    proposed={}
    for name in files:
        target=ROOT/name
        staged=(STAGE/name).read_text(encoding='utf-8-sig')
        if target.exists():
            saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,saved)
        if '/arch/' in name:
            proposed[name]=staged
        else:
            proposed[name]=merge_section(target.read_text(encoding='utf-8-sig'),first_section(staged))
    for name in files:
        if sha(ROOT/name)!=hashes[name]: raise ValueError('concurrent_document_edit:'+name)
    for name in files:
        target=ROOT/name;target.parent.mkdir(parents=True,exist_ok=True)
        pending=target.with_name(target.name+'.full-doc-pending')
        pending.write_text(proposed[name],encoding='utf-8')
        os.chmod(pending,target.stat().st_mode&0o777 if target.exists() else 0o644)
        pending.replace(target)
    atomic(backup/'publication.json',dict(original_hashes=hashes,
        published_hashes={name:sha(ROOT/name) for name in files},unrelated_sections_preserved=True,
        architecture_untouched=args.ops_only))
    print(str(backup))

if __name__=='__main__':main()

"""Backed-up top-section amendment only; retain unrelated live doc edits."""
from datetime import datetime,timezone
from pathlib import Path
import shutil
from tools.publish_successor_full_docs import first_section,merge_section
from tools.deploy_successor_full_universe import sha

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_semantic_notes')
FILES=('docs/arch/cpc_successor_v1/SETUP_LIFECYCLE_V3_ROOT_REPAIR_20261010.md',
    'research_lab/reports/successor_natural_stop_root_review_20261009.md')


def main():
    backup=ROOT/'backups'/('successor_semantic_notes_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir();observed={name:sha(ROOT/name) for name in FILES};proposed={}
    for name in FILES:
        target=ROOT/name
        if not target.is_file():raise ValueError('required_current_document_missing:'+name)
        saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,saved)
        proposed[name]=merge_section(target.read_text(encoding='utf-8-sig'),first_section((STAGE/name).read_text(encoding='utf-8-sig')))
    if any(sha(ROOT/name)!=observed[name] for name in FILES):raise ValueError('concurrent_document_edit')
    for name in FILES:
        target=ROOT/name;pending=target.with_name(target.name+'.semantic-note-pending')
        pending.write_text(proposed[name],encoding='utf-8');shutil.copymode(target,pending);pending.replace(target)
    print(str(backup))
    for name in FILES:print(name,sha(ROOT/name))

if __name__=='__main__':main()

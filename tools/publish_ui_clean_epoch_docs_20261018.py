"""Publish clean-display documentation only after concurrent-preimage checks."""
from pathlib import Path
import hashlib,json,shutil,os
ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/v4_ui_clean_epoch_20261018/notes')
BACKUP=ROOT/'backups/v4_clean_display_20261018T153117Z'
OLD={"PENDING_CLEAN_START_AFTER_GOAL.md":"ecbab542464c8e4b4cb6e61553ef9b9328e21b29e7c321aba3c6afe7eb4b1652","CURRENT_PROJECT_HANDOFF.md":"e0ff4e38da8e4d339f8a3b1ea20591506f341712234c38a1ba8fa1cfa487a3f6","CHANGELOG_AFTER_FULL_BACKUP.md":"0ab3765a06a3815e3b2ca5f99592dc2965312b25ccdcd51bf00b2277e800b7a1"}
TARGETS={'CURRENT_PROJECT_HANDOFF.md':'docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md':'CHANGELOG_AFTER_FULL_BACKUP.md','PENDING_CLEAN_START_AFTER_GOAL.md':'docs/ops/PENDING_CLEAN_START_AFTER_GOAL.md'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    for name,target in TARGETS.items():
        if sha(ROOT/target)!=OLD[name]:raise ValueError('concurrent_document_change:'+name)
    for name,target in TARGETS.items():
        saved=BACKUP/'docs_before_publish'/target;saved.parent.mkdir(parents=True,exist_ok=True)
        if saved.exists():raise ValueError('immutable_document_backup')
        shutil.copy2(ROOT/target,saved)
    targets={**TARGETS,'v4_clean_display_start_20261018.md':'research_lab/reports/v4_clean_display_start_20261018.md'}
    for name,target in targets.items():
        dst=ROOT/target;pending=dst.with_name(dst.name+'.clean-doc-pending')
        if pending.exists():raise ValueError('pending_document_exists')
        shutil.copy2(STAGE/name,pending);os.replace(pending,dst)
        if sha(dst)!=sha(STAGE/name):raise ValueError('publication_hash')
    print(json.dumps({'published':{target:sha(ROOT/target) for target in targets.values()}}))
if __name__=='__main__':main()

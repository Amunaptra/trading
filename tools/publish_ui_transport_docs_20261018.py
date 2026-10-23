"""Publish UI change notes without overwriting concurrent handoff changes."""
from pathlib import Path
import hashlib,json,shutil,os
ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/v4_ui_transport_20261018/notes')
BACKUP=ROOT/'backups/v4_ui_transport_20261018T152012Z'
OLD={"CURRENT_PROJECT_HANDOFF.md":"78a886f9d66d79f498fc87293def4b2aadd450389c406111de829537f8426e92","CHANGELOG_AFTER_FULL_BACKUP.md":"41d7d2bf2d7596eb47af34f18e7435bccafa10a549cc0138fd5e3e1ced5bbe94"}
TARGETS={'CURRENT_PROJECT_HANDOFF.md':'docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md':'CHANGELOG_AFTER_FULL_BACKUP.md'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    for name,target in TARGETS.items():
        if sha(ROOT/target)!=OLD[name]:raise ValueError('concurrent_document_change:'+name)
    for name,target in TARGETS.items():
        saved=BACKUP/'docs_before_publish'/target;saved.parent.mkdir(parents=True,exist_ok=True)
        if saved.exists():raise ValueError('immutable_document_backup')
        shutil.copy2(ROOT/target,saved)
    report='research_lab/reports/v4_ui_remote_transport_fix_20261018.md'
    targets={**TARGETS,'v4_ui_remote_transport_fix_20261018.md':report}
    for name,target in targets.items():
        dst=ROOT/target;pending=dst.with_name(dst.name+'.ui-doc-pending')
        if pending.exists():raise ValueError('pending_document_exists')
        shutil.copy2(STAGE/name,pending);os.replace(pending,dst)
        if sha(dst)!=sha(STAGE/name):raise ValueError('publication_hash')
    print(json.dumps({'published':{target:sha(ROOT/target) for target in targets.values()},'ui_only':True}))
if __name__=='__main__':main()

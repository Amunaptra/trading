"""Preserve remote doc history; prepend only this approved policy section."""
import hashlib,shutil
from pathlib import Path
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/exclusive_profit_lock_docs')
def main():
    backup=ROOT/'backups/exclusive_profit_lock_20261020_v1/docs'
    backup.mkdir(exist_ok=False)
    for rel in ['docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md']:
        target=ROOT/rel;shutil.copy2(target,backup/target.name)
        section=(STAGE/target.name).read_text().split('\n## ',2)[1]
        section='\n## '+section.rstrip()+'\n'
        old=target.read_text();first,rest=old.split('\n',1)
        assert '23:58 UTC' in section and section not in old
        pending=target.with_suffix('.pl-doc-pending');pending.write_text(first+'\n'+section+rest)
        shutil.copymode(target,pending);pending.replace(target)
    name='successor_5m_profit_lock_revision_20261020.md'
    assert not (ROOT/'research_lab/reports'/name).exists()
    shutil.copy2(STAGE/name,ROOT/'research_lab/reports'/name)
    shutil.copy2(STAGE/'deploy_exclusive_profit_lock_20261020.py',backup.parent/'deploy_exclusive_profit_lock_20261020.py')
    for p in [ROOT/'research_lab/reports'/name,ROOT/'docs/ops/CURRENT_PROJECT_HANDOFF.md',ROOT/'CHANGELOG_AFTER_FULL_BACKUP.md']:
        print(str(p),hashlib.sha256(p.read_bytes()).hexdigest())
if __name__=='__main__':main()

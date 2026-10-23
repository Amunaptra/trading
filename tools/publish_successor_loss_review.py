"""Publish only new cold research section, preserving unrelated live notes."""
from datetime import datetime, timezone
from pathlib import Path
import shutil

from tools.publish_successor_full_docs import first_section, merge_section
from tools.deploy_successor_full_universe import sha

root = Path('/mnt/SlotEng/Project/trading')
relative = Path('research_lab/reports/successor_natural_stop_root_review_20261009.md')
target = root/relative
original_hash = sha(target)
current = target.read_text(encoding='utf-8')
staged = Path('/tmp/successor_natural_stop_root_review_20261009.md').read_text(encoding='utf-8')
proposed = merge_section(current, first_section(staged))
backup = root/'backups'/('successor_loss_review_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
backup.mkdir()
shutil.copy2(target, backup/target.name)
if sha(target) != original_hash:
    raise ValueError('concurrent_research_note_edit')
pending = target.with_name(target.name+'.research-pending')
pending.write_text(proposed, encoding='utf-8')
pending.chmod(target.stat().st_mode & 0o777)
pending.replace(target)
print(str(backup))

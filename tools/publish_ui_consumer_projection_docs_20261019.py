"""Documentation-only publish; preserve remote handoff/changelog histories."""
import os
from pathlib import Path
import shutil
import tempfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/v4_ui_consumer_projection_20261019')
BACKUP=ROOT/'backups/v4_ui_consumer_projection_20261019T122034Z'
for rel,name in [('docs/ops/CURRENT_PROJECT_HANDOFF.md','local_handoff.md'),
                 ('CHANGELOG_AFTER_FULL_BACKUP.md','local_changelog.md')]:
    target=ROOT/rel;before=target.read_bytes();props=target.stat()
    local=(STAGE/name).read_text(encoding='utf-8')
    prefix='## 2026-10-19 12:24 UTC'
    section=prefix+local.split(prefix,1)[1].split('\n## ',1)[0]
    assert prefix.encode() not in before
    saved=BACKUP/'docs_before'/rel;saved.parent.mkdir(parents=True,exist_ok=True)
    assert not saved.exists();shutil.copy2(target,saved)
    first,rest=before.split(b'\n',1)
    fd,temporary=tempfile.mkstemp(prefix='.ui_projection_doc_',dir=target.parent)
    with os.fdopen(fd,'wb') as f:f.write(first+b'\n\n'+section.encode()+b'\n'+rest)
    os.chmod(temporary,props.st_mode&0o777);os.chown(temporary,props.st_uid,props.st_gid)
    os.replace(temporary,target)
report=ROOT/'research_lab/reports/ui_status_fix_exit_cash_population_20261019.md'
with report.open('xb') as f:f.write((STAGE/'report.md').read_bytes())
print('UI repair and cold research documentation published; existing history preserved.')

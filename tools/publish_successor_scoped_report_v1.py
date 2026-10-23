"""Documentation-only append with pinned preimages; never replace live histories."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path('/mnt/SlotEng/Project/trading')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--stage', type=Path, required=True)
    p.add_argument('--prefix', required=True)
    p.add_argument('--report', required=True)
    p.add_argument('--backup-tag', required=True)
    p.add_argument('--handoff-sha', required=True)
    p.add_argument('--changelog-sha', required=True)
    a = p.parse_args()
    assert a.stage.resolve().is_relative_to(Path('/tmp'))
    assert Path(a.report).name == a.report and a.report.endswith('.md')
    assert Path(a.backup_tag).name == a.backup_tag and a.backup_tag.startswith('docs_')
    docs = []
    for rel, expected in [('docs/ops/CURRENT_PROJECT_HANDOFF.md', a.handoff_sha),
                           ('CHANGELOG_AFTER_FULL_BACKUP.md', a.changelog_sha)]:
        target = ROOT/rel; before = target.read_bytes()
        assert hashlib.sha256(before).hexdigest() == expected, 'concurrent_document_change'
        local = (a.stage/target.name).read_text(encoding='utf-8')
        assert local.count(a.prefix) == 1 and a.prefix.encode() not in before
        section = a.prefix+local.split(a.prefix, 1)[1].split('\n## ', 1)[0]
        first, rest = before.split(b'\n', 1)
        docs.append((rel, target, before, target.stat(), first+b'\n\n'+section.encode()+b'\n'+rest))
    report = ROOT/'research_lab/reports'/a.report
    assert not report.exists()
    backup = ROOT/'backups'/a.backup_tag; backup.mkdir(exist_ok=False)
    for rel, target, *_ in docs:
        saved = backup/rel; saved.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(target, saved)
    for rel, target, before, props, after in docs:
        assert target.read_bytes() == before
        fd, pending = tempfile.mkstemp(prefix='.scoped_doc_', dir=target.parent)
        with os.fdopen(fd, 'wb') as stream: stream.write(after)
        os.chmod(pending, props.st_mode & 0o777); os.chown(pending, props.st_uid, props.st_gid)
        os.replace(pending, target)
    with report.open('xb') as stream: stream.write((a.stage/a.report).read_bytes())
    print(str(backup))


if __name__ == '__main__': main()

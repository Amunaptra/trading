"""Append recovery incident documentation only, preserve full previous history."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_hb_20261019T1521')
PREFIX = '## 2026-10-19 15:22 UTC'
PINS = {
    'docs/ops/CURRENT_PROJECT_HANDOFF.md': 'c86f8401815754599e67c5dd2e8ecb91a0090539a53b3baf7d33a581c927fa1b',
    'CHANGELOG_AFTER_FULL_BACKUP.md': '53a527a6bf8a4f79d27c80820f98a4ea26d373000ef2f84fc988d831b2cbe587',
}
REPORT = 'successor_bome_recovery_incident_20261019T1521.md'


def main():
    docs = []
    for rel, expected in PINS.items():
        target = ROOT/rel; before = target.read_bytes()
        assert hashlib.sha256(before).hexdigest() == expected, 'concurrent_document_change'
        local = (STAGE/target.name).read_text(encoding='utf-8')
        section = PREFIX+local.split(PREFIX, 1)[1].split('\n## ', 1)[0]
        first, rest = before.split(b'\n', 1)
        docs.append((rel, target, before, target.stat(), first+b'\n\n'+section.encode()+b'\n'+rest))
    report = ROOT/'research_lab/reports'/REPORT
    assert not report.exists()
    backup = ROOT/'data_lake/research/successor_risk_exit_math_20261019_v1/docs_before_1521'
    backup.mkdir(parents=True, exist_ok=False)
    for rel, target, *_ in docs:
        saved = backup/rel; saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, saved)
    for rel, target, before, props, after in docs:
        assert target.read_bytes() == before
        fd, pending = tempfile.mkstemp(prefix='.hb1521_', dir=target.parent)
        with os.fdopen(fd, 'wb') as stream: stream.write(after)
        os.chmod(pending, props.st_mode & 0o777); os.chown(pending, props.st_uid, props.st_gid)
        os.replace(pending, target)
    with report.open('xb') as stream: stream.write((STAGE/REPORT).read_bytes())
    print('Recovery incident/checkpoint published; trading state unchanged.')


if __name__ == '__main__': main()

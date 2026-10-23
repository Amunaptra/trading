"""Append bounded audit checkpoint; no trading runtime or configuration writes."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_hb_20261019T1319')
PREFIX = '## 2026-10-19 13:19 UTC'
PINS = {
    'docs/ops/CURRENT_PROJECT_HANDOFF.md': '05e1561af2b8bddb67190ec7a66e62bea94e69789b52abf6bf54bb3fa3d618b6',
    'CHANGELOG_AFTER_FULL_BACKUP.md': '97e57d108ad9cc00ff20395b47130798b1e527d968176be02821a2b03d154df1',
}
REPORT = 'successor_aria_long_stop_20261019T1319.md'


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
    backup = ROOT/'data_lake/research/successor_risk_exit_math_20261019_v1/docs_before_1319'
    backup.mkdir(parents=True, exist_ok=False)
    for rel, target, *_ in docs:
        saved = backup/rel; saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, saved)
    for rel, target, before, props, after in docs:
        assert target.read_bytes() == before
        fd, pending = tempfile.mkstemp(prefix='.hb1319_', dir=target.parent)
        with os.fdopen(fd, 'wb') as stream: stream.write(after)
        os.chmod(pending, props.st_mode & 0o777); os.chown(pending, props.st_uid, props.st_gid)
        os.replace(pending, target)
    with report.open('xb') as stream: stream.write((STAGE/REPORT).read_bytes())
    print('Published bounded heartbeat evidence/checkpoint; trading state unchanged.')


if __name__ == '__main__': main()

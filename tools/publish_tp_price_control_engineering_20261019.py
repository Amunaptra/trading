"""Archive candidate evidence + append docs only. Never install trading code."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/tp_price_control_v1_20261019')
PREFIX = '## 2026-10-19 13:16 UTC'


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    proof = json.loads((STAGE/'tests.json').read_text())
    assert proof['passed'] and proof['tests_run'] == 33 and proof['skipped'] == 0
    assert proof['network_denied'] and proof['baseline_unchanged']
    assert proof['actual_exchange_acceptance'] is False
    assert all(sha(ROOT/name) == expected for name, expected in proof['baseline_hashes'].items())
    for name, expected in proof['candidate_hashes'].items():
        assert sha(STAGE/name) == expected, name
    docs = []
    for rel, local in [('docs/ops/CURRENT_PROJECT_HANDOFF.md', 'handoff.md'),
                       ('CHANGELOG_AFTER_FULL_BACKUP.md', 'changelog.md')]:
        target = ROOT/rel; before = target.read_bytes(); props = target.stat()
        section = PREFIX+(STAGE/local).read_text(encoding='utf-8').split(PREFIX, 1)[1].split('\n## ', 1)[0]
        assert PREFIX.encode() not in before
        first, rest = before.split(b'\n', 1)
        docs.append((rel, target, before, props, first+b'\n\n'+section.encode()+b'\n'+rest))
    report = ROOT/'research_lab/reports/successor_tp_price_control_engineering_20261019.md'
    assert not report.exists()
    backup = ROOT/'backups'/('tp_price_control_engineering_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    for rel, target, before, props, after in docs:
        saved = backup/'docs_before'/rel; saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, saved)
    for name in ['successor_tp_price_control_v1.py', 'test_successor_tp_price_control_v1.py',
                 'test_tp_price_control_in_image_20261019.py', 'tests.json', 'report.md']:
        shutil.copy2(STAGE/name, backup/name)
    for rel, target, before, props, after in docs:
        assert target.read_bytes() == before, 'concurrent_document_change'
        fd, temporary = tempfile.mkstemp(prefix='.tp_control_docs_', dir=target.parent)
        with os.fdopen(fd, 'wb') as stream: stream.write(after)
        os.chmod(temporary, props.st_mode & 0o777); os.chown(temporary, props.st_uid, props.st_gid)
        os.replace(temporary, target)
    with report.open('xb') as stream: stream.write((STAGE/'report.md').read_bytes())
    receipt = dict(backup=str(backup), candidate_archived_not_installed=True,
                   report=str(report), exchange_requests=0, trading_source_changed=False,
                   natural_activation_changed=False,
                   document_hashes={rel:sha(target) for rel,target,*_ in docs})
    (backup/'publication.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))


if __name__ == '__main__': main()

"""Publish cold Q evidence and prepend its handoff, preserving remote history."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from datetime import datetime, timezone

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_q_stop_20261018')
REPORT = 'successor_q_stop_review_20261018.md'
FILES = ('capture.json', 'original_sources_v1.json', 'public_paths_v1.json',
         'existing_public_marks_v1.json', 'analysis_v1.json')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    manifest = json.loads((STAGE / 'publish_manifest.json').read_bytes())
    names = (*FILES, REPORT, 'handoff_section.md')
    for name in names:
        if sha((STAGE / name).read_bytes()) != manifest[name]:
            raise ValueError('staged_hash:' + name)
    packet = ROOT / 'data_lake/research/successor_q_stop_20261018_v1'
    report = ROOT / 'research_lab/reports' / REPORT
    if packet.exists() or report.exists():
        raise ValueError('one_shot_publication')
    handoff = ROOT / 'docs/ops/CURRENT_PROJECT_HANDOFF.md'
    raw = handoff.read_bytes()
    section = (STAGE / 'handoff_section.md').read_bytes()
    if len(raw) > 16 * 1024**2 or section.splitlines()[0] in raw:
        raise ValueError('handoff_bound_or_duplicate')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = ROOT / 'backups' / ('q_review_docs_' + stamp)
    backup.mkdir(exist_ok=False)
    shutil.copy2(handoff, backup / handoff.name)
    cut = raw.index(b'\n') + 1
    updated = raw[:cut] + b'\n' + section.rstrip() + b'\n\n' + raw[cut:].lstrip(b'\r\n')
    properties = handoff.stat()
    fd, filename = tempfile.mkstemp(prefix='.q_review_', dir=handoff.parent)
    temp = Path(filename)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(updated)
            stream.flush()
            os.fsync(stream.fileno())
        shutil.copystat(handoff, temp)
        os.chown(temp, properties.st_uid, properties.st_gid)
        if sha(handoff.read_bytes()) != sha(raw):
            raise ValueError('handoff_concurrent_change')
        packet.mkdir(exist_ok=False)
        for name in FILES:
            with (packet / name).open('xb') as stream:
                stream.write((STAGE / name).read_bytes())
        with report.open('xb') as stream:
            stream.write((STAGE / REPORT).read_bytes())
        os.replace(temp, handoff)
    finally:
        if temp.exists():
            temp.unlink()
    print(json.dumps(dict(report=str(report), report_sha256=sha(report.read_bytes()),
                          packet=str(packet), handoff_backup=str(backup),
                          previous_remote_history_preserved=True,
                          production_code_changes=0, exchange_requests=0)))


if __name__ == '__main__':
    main()

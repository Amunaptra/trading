"""Docs/cold-only publication, preserving the authoritative remote handoff."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_q_stop_20261018')


def main():
    handoff = ROOT / 'docs/ops/CURRENT_PROJECT_HANDOFF.md'
    section = (STAGE / 'journal_handoff_section.md').read_bytes()
    raw = handoff.read_bytes()
    if len(raw) > 16*1024**2 or section.splitlines()[0] in raw:
        raise ValueError('one_shot_bounded_handoff')
    backup = ROOT / 'backups' / ('q_journal_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(handoff, backup / handoff.name)
    for name, folder in (
        ('successor_q_journal_clock_review_20261018.md', 'research_lab/reports'),
        ('existing_journal_terminal_search_v1.json', 'data_lake/research/successor_q_stop_20261018_v1'),
        ('existing_journal_clock_analysis_v1.json', 'data_lake/research/successor_q_stop_20261018_v1')):
        with (ROOT / folder / name).open('xb') as stream:
            stream.write((STAGE / name).read_bytes())
    end = raw.index(b'\n')+1
    updated = raw[:end]+b'\n'+section.rstrip()+b'\n\n'+raw[end:].lstrip(b'\r\n')
    properties = handoff.stat()
    fd, name = tempfile.mkstemp(prefix='.q_journal_docs_', dir=handoff.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(updated); stream.flush(); os.fsync(stream.fileno())
        shutil.copystat(handoff, temporary)
        os.chown(temporary, properties.st_uid, properties.st_gid)
        if handoff.read_bytes() != raw:
            raise ValueError('handoff_concurrent_change')
        os.replace(temporary, handoff)
    finally:
        if temporary.exists(): temporary.unlink()
    print(json.dumps(dict(handoff_backup=str(backup), existing_history_preserved=True,
                          handoff_sha256=hashlib.sha256(updated).hexdigest(),
                          runtime_changes=0, exchange_requests=0)))


if __name__ == '__main__': main()

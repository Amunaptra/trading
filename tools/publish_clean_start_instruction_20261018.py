"""Publish the deferred user instruction only; no trading/runtime cleanup."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_exit_observations_20261018')


def main():
    target=ROOT/'docs/ops/PENDING_CLEAN_START_AFTER_GOAL.md'
    if target.exists(): raise ValueError('one_shot_note')
    raw=(STAGE/'handoff_clean_start.md').read_bytes()
    start=raw.index(b'\n## ')+1;end=raw.index(b'\n## ',start+4)
    section=raw[start:end].strip()
    handoff=ROOT/'docs/ops/CURRENT_PROJECT_HANDOFF.md';old=handoff.read_bytes()
    if len(old)>16*1024**2 or section.splitlines()[0] in old:raise ValueError('bound_or_duplicate')
    backup=ROOT/'backups'/('deferred_clean_start_note_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir();shutil.copy2(handoff,backup/handoff.name)
    with target.open('xb') as stream:stream.write((STAGE/target.name).read_bytes())
    cut=old.index(b'\n')+1;updated=old[:cut]+b'\n'+section+b'\n\n'+old[cut:].lstrip(b'\r\n')
    props=handoff.stat();fd,name=tempfile.mkstemp(prefix='.deferred_clean_note_',dir=handoff.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(updated);stream.flush();os.fsync(stream.fileno())
        shutil.copystat(handoff,tmp);os.chown(tmp,props.st_uid,props.st_gid)
        if handoff.read_bytes()!=old:raise ValueError('handoff_concurrent_change')
        os.replace(tmp,handoff)
    finally:
        if tmp.exists():tmp.unlink()
    print(json.dumps(dict(note=str(target),sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                          handoff_backup=str(backup),cleanup_performed=False,runtime_changes=0)))


if __name__=='__main__':main()

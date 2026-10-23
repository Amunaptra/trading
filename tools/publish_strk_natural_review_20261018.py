"""Cold evidence/report publication only; preserve authoritative handoff history."""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_strk_stop_20261018')
REPORT='successor_strk_natural_stop_review_20261018.md'


def main():
    report=ROOT/'research_lab/reports'/REPORT
    cold=ROOT/'data_lake/research/successor_strk_stop_20261018_v1'
    if report.exists() or cold.exists():raise ValueError('one_shot_publication')
    handoff=ROOT/'docs/ops/CURRENT_PROJECT_HANDOFF.md';raw=handoff.read_bytes()
    section=(STAGE/'handoff_section.md').read_bytes()
    if len(raw)>16*1024**2 or section.splitlines()[0] in raw:raise ValueError('bounded_no_duplicate')
    backup=ROOT/'backups'/('strk_natural_review_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir();shutil.copy2(handoff,backup/handoff.name)
    cold.mkdir()
    for name in ('capture.json','original_sources_v1.json','public_paths_v1.json','analysis_v1.json'):
        with (cold/name).open('xb') as stream:stream.write((STAGE/name).read_bytes())
    with report.open('xb') as stream:stream.write((STAGE/REPORT).read_bytes())
    cut=raw.index(b'\n')+1;updated=raw[:cut]+b'\n'+section.rstrip()+b'\n\n'+raw[cut:].lstrip(b'\r\n')
    props=handoff.stat();fd,name=tempfile.mkstemp(prefix='.strk_review_',dir=handoff.parent);temporary=Path(name)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(updated);stream.flush();os.fsync(stream.fileno())
        shutil.copystat(handoff,temporary);os.chown(temporary,props.st_uid,props.st_gid)
        if handoff.read_bytes()!=raw:raise ValueError('concurrent_handoff')
        os.replace(temporary,handoff)
    finally:
        if temporary.exists():temporary.unlink()
    print(json.dumps(dict(report=str(report),report_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
        backup=str(backup),existing_history_preserved=True,production_code_changes=0,exchange_requests=0)))


if __name__=='__main__':main()

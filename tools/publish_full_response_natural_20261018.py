"""Cold evidence and handoff only; no production/runtime changes."""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_exit_observations_20261018_full_response')
REPORT='successor_full_response_natural_acceptance_20261018.md'


def main():
    cold=ROOT/'data_lake/research/successor_exit_full_response_20261018_v1'
    target=ROOT/'research_lab/reports'/REPORT
    if target.exists():raise ValueError('one_shot_report')
    path=ROOT/'docs/ops/CURRENT_PROJECT_HANDOFF.md';raw=path.read_bytes()
    section=(STAGE/'natural_handoff_section.md').read_bytes()
    if len(raw)>16*1024**2 or section.splitlines()[0] in raw:raise ValueError('document_bound_or_duplicate')
    backup=ROOT/'backups'/('full_response_natural_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir();shutil.copy2(path,backup/path.name)
    for name in ('heartbeat_20261018T1258_v1.json','heartbeat_20261018T1258_analysis_v1.json','natural_full_response_proof_v1.json'):
        with (cold/name).open('xb') as stream:stream.write((STAGE/name).read_bytes())
    with target.open('xb') as stream:stream.write((STAGE/REPORT).read_bytes())
    cut=raw.index(b'\n')+1;updated=raw[:cut]+b'\n'+section.rstrip()+b'\n\n'+raw[cut:].lstrip(b'\r\n')
    st=path.stat();fd,name=tempfile.mkstemp(prefix='.fullbody_natural_docs_',dir=path.parent);tmp=Path(name)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(updated);stream.flush();os.fsync(stream.fileno())
        shutil.copystat(path,tmp);os.chown(tmp,st.st_uid,st.st_gid)
        if path.read_bytes()!=raw:raise ValueError('concurrent_handoff')
        os.replace(tmp,path)
    finally:
        if tmp.exists():tmp.unlink()
    print(json.dumps(dict(report=str(target),sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                          handoff_backup=str(backup),remote_history_preserved=True,production_changes=0)))


if __name__=='__main__':main()

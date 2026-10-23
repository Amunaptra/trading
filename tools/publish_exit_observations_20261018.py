"""Durable docs/cold evidence publication, never replace remote history wholesale."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_exit_observations_20261018')
REPORT='successor_terminal_algo_retention_live_20261018.md'


def main():
    receipt=json.loads((STAGE/'deployment_v1.json').read_bytes())
    for name,pin in receipt['installed_sha256'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=pin:raise ValueError('installed_source_drift')
    tests=json.loads((STAGE/'installed_tests_v1.json').read_bytes())
    if tests['tests_run']!=84 or tests['failures'] or tests['errors'] or tests['skipped']:raise ValueError('installed_tests')
    backup=Path(receipt['backup'])
    if not backup.resolve().is_relative_to(ROOT/'backups'):raise ValueError('backup_scope')
    report=ROOT/'research_lab/reports'/REPORT
    cold=ROOT/'data_lake/research/successor_exit_observations_20261018_v1'
    if report.exists() or cold.exists():raise ValueError('one_shot_publication')
    cold.mkdir()
    for name in ('deployment_v1.json','staged_tests_v1.json','installed_tests_v1.json','runtime_verification_v1.json'):
        shutil.copy2(STAGE/name,cold/name)
    shutil.copy2('/tmp/successor_post_clock_epoch_20261017/post_exit_audit_deploy_v1.json',cold/'post_exit_audit_deploy_v1.json')
    reader=cold/'reader_code';reader.mkdir()
    shutil.copy2(STAGE/'capture_successor_post_clock_epoch_20261017.py',reader/'capture_successor_post_clock_epoch_20261017.py')
    with report.open('xb') as stream:stream.write((STAGE/REPORT).read_bytes())
    changes=[]
    for relative,section_file in (('docs/ops/CURRENT_PROJECT_HANDOFF.md','handoff_section.md'),
                                  ('CHANGELOG_AFTER_FULL_BACKUP.md','changelog_section.md')):
        path=ROOT/relative;raw=path.read_bytes();section=(STAGE/section_file).read_bytes()
        if len(raw)>16*1024**2 or section.splitlines()[0] in raw:raise ValueError('document_bound_or_duplicate')
        saved=backup/relative;saved.parent.mkdir(parents=True,exist_ok=True)
        if saved.exists():raise ValueError('document_backup_exists')
        shutil.copy2(path,saved)
        end=raw.index(b'\n')+1
        updated=raw[:end]+b'\n'+section.rstrip()+b'\n\n'+raw[end:].lstrip(b'\r\n')
        st=path.stat();fd,name=tempfile.mkstemp(prefix='.exit_audit_docs_',dir=path.parent)
        temporary=Path(name)
        try:
            with os.fdopen(fd,'wb') as stream:stream.write(updated);stream.flush();os.fsync(stream.fileno())
            shutil.copystat(path,temporary);os.chown(temporary,st.st_uid,st.st_gid)
            if path.read_bytes()!=raw:raise ValueError('concurrent_document_change')
            os.replace(temporary,path)
        finally:
            if temporary.exists():temporary.unlink()
        changes.append(dict(path=relative,backup=str(saved),sha256=hashlib.sha256(updated).hexdigest()))
    proof=dict(report=str(report),report_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
               changed_documents=changes,remote_history_preserved=True,cold_path=str(cold),
               natural_closure_proof_pending=True,exchange_requests=0)
    with (cold/'publication_v1.json').open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()

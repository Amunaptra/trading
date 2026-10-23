"""Publish approved full-response deployment proof/docs without replacing history."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_exit_observations_20261018_full_response')
REPORT='successor_full_algo_response_live_20261018.md'


def main():
    receipt=json.loads((STAGE/'deployment_v1.json').read_bytes())
    for name,pin in receipt['installed_sha256'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=pin:raise ValueError('installed_drift')
    tests=json.loads((STAGE/'installed_tests_v1.json').read_bytes())
    if tests['tests_run']!=86 or tests['failures'] or tests['errors'] or tests['skipped']:raise ValueError('tests_required')
    backup=Path(receipt['backup'])
    if not backup.resolve().is_relative_to(ROOT/'backups'):raise ValueError('backup_scope')
    cold=ROOT/'data_lake/research/successor_exit_full_response_20261018_v1'
    report=ROOT/'research_lab/reports'/REPORT
    if cold.exists() or report.exists():raise ValueError('one_shot')
    cold.mkdir()
    for name in ('deployment_v1.json','staged_tests_v1.json','installed_tests_v1.json','runtime_verification_v1.json','post_reload_protections_v1.json'):
        shutil.copy2(STAGE/name,cold/name)
    shutil.copy2('/tmp/successor_post_clock_epoch_20261017/post_full_response_deploy_v1.json',cold/'post_full_response_deploy_v1.json')
    reader=cold/'reader_code';reader.mkdir()
    shutil.copy2(STAGE/'capture_successor_post_clock_epoch_20261017.py',reader/'capture_successor_post_clock_epoch_20261017.py')
    with report.open('xb') as stream:stream.write((STAGE/REPORT).read_bytes())
    docs=[]
    for relative,filename in (('docs/ops/CURRENT_PROJECT_HANDOFF.md','handoff_section.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','changelog_section.md')):
        path=ROOT/relative;raw=path.read_bytes();section=(STAGE/filename).read_bytes()
        if len(raw)>16*1024**2 or section.splitlines()[0] in raw:raise ValueError('bounded_unique_section')
        saved=backup/relative;saved.parent.mkdir(parents=True,exist_ok=True)
        if saved.exists():raise ValueError('backup_exists')
        shutil.copy2(path,saved)
        end=raw.index(b'\n')+1;updated=raw[:end]+b'\n'+section.rstrip()+b'\n\n'+raw[end:].lstrip(b'\r\n')
        props=path.stat();fd,name=tempfile.mkstemp(prefix='.full_response_docs_',dir=path.parent);temporary=Path(name)
        try:
            with os.fdopen(fd,'wb') as stream:stream.write(updated);stream.flush();os.fsync(stream.fileno())
            shutil.copystat(path,temporary);os.chown(temporary,props.st_uid,props.st_gid)
            if path.read_bytes()!=raw:raise ValueError('concurrent_doc_change')
            os.replace(temporary,path)
        finally:
            if temporary.exists():temporary.unlink()
        docs.append(dict(path=str(path),backup=str(saved),sha256=hashlib.sha256(updated).hexdigest()))
    proof=dict(report=str(report),report_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
        documents=docs,remote_existing_history_preserved=True,natural_full_body_proof_pending=True,
        production_code_changes_by_publisher=0,exchange_requests=0)
    with (cold/'publication_v1.json').open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()

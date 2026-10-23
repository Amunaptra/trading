"""Preserve remote docs; prepend just approved change section, not local history."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_closed_projection_deploy_20261018')
REPORT='successor_closed_projection_live_report_20261018.md'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def first_section(path):
    text=path.read_text(encoding='utf-8-sig')
    start=text.index('\n## ')+1
    end=text.find('\n## ',start+4)
    return text[start:end if end>=0 else len(text)].strip()+'\n'


def replace_preserving_properties(path,raw,expected_sha):
    properties=path.stat();descriptor,name=tempfile.mkstemp(prefix='.closed_projection_docs_',dir=path.parent)
    temporary=Path(name)
    try:
        with os.fdopen(descriptor,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
        shutil.copystat(path,temporary);os.chown(temporary,properties.st_uid,properties.st_gid)
        if sha(path)!=expected_sha:raise ValueError('concurrent_document_change:'+str(path))
        os.replace(temporary,path)
    finally:
        if temporary.exists():temporary.unlink()


def main():
    deployment=json.loads((STAGE/'deployment_v1.json').read_bytes())
    backup=Path(deployment['backup'])
    if not backup.resolve().is_relative_to(ROOT/'backups'):raise ValueError('backup_scope')
    if sha(ROOT/'execution_layer_v4/lifecycle_reconcile_once.py')!=deployment['installed_sha256']:
        raise ValueError('installed_file_drift')
    report_target=ROOT/'research_lab/reports'/REPORT
    if report_target.exists() or (STAGE/'publication_v1.json').exists():raise ValueError('one_shot_publication')
    changed=[]
    for relative,staged_name in [('docs/ops/CURRENT_PROJECT_HANDOFF.md','handoff_local.md'),
                                 ('CHANGELOG_AFTER_FULL_BACKUP.md','changelog_local.md')]:
        path=ROOT/relative;raw=path.read_bytes()
        if len(raw)>16*1024**2:raise ValueError('document_bound')
        original=hashlib.sha256(raw).hexdigest();saved=backup/relative
        saved.parent.mkdir(parents=True,exist_ok=True)
        if saved.exists():raise ValueError('backup_already_exists')
        shutil.copy2(path,saved)
        if sha(saved)!=original:raise ValueError('document_backup_hash')
        section=first_section(STAGE/staged_name).encode()
        title_end=raw.index(b'\n')+1
        updated=raw[:title_end]+b'\n'+section+b'\n'+raw[title_end:].lstrip(b'\r\n')
        replace_preserving_properties(path,updated,original)
        changed.append(dict(path=str(path),backup=str(saved),old_sha256=original,new_sha256=sha(path)))
    report_raw=(STAGE/REPORT).read_bytes()
    with report_target.open('xb') as stream:stream.write(report_raw)
    changed.append(dict(path=str(report_target),new_sha256=sha(report_target),previous='ABSENT'))
    cold=ROOT/'data_lake/research/successor_closed_projection_20261018_v1/deployment'
    cold.mkdir(exist_ok=True)
    for filename in ('deployment_v1.json','installed_tests_v1.json','runtime_verification_v1.json','natural_closure_log_proof_v1.json'):
        source=STAGE/filename
        with (cold/filename).open('xb') as stream:stream.write(source.read_bytes())
    rollback=STAGE/'rollback_closed_projection_20261018.py'
    with (backup/'rollback_closed_projection_20261018.py').open('xb') as stream:stream.write(rollback.read_bytes())
    with (backup/'deployment_v1.json').open('xb') as stream:stream.write((STAGE/'deployment_v1.json').read_bytes())
    proof=dict(changed_documents=changed,code_backup=str(backup),remote_existing_history_preserved=True,
               financial_changes=0,exchange_requests=0,restarts=0,economic_cure_established=False)
    with (STAGE/'publication_v1.json').open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()

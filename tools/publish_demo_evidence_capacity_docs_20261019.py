"""Back up and publish only approved recorder documentation, retaining history."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/demo_price_evidence_capacity_20261019')
BACKUP=ROOT/'backups/demo_evidence_capacity_20261019T051617Z'

def replace_text(target,text):
    props=target.stat()
    fd,name=tempfile.mkstemp(prefix='.evidence_capacity_doc_',dir=target.parent)
    with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(text)
    os.chmod(name,props.st_mode&0o777);os.chown(name,props.st_uid,props.st_gid)
    os.replace(name,target)

def main():
    for relative,staged in [('docs/ops/CURRENT_PROJECT_HANDOFF.md','local_handoff.md'),
                            ('CHANGELOG_AFTER_FULL_BACKUP.md','local_changelog.md')]:
        path=ROOT/relative
        before=path.read_text()
        prefix='## 2026-10-19 05:17 UTC'
        if prefix in before:raise ValueError('documentation_one_shot')
        local=(STAGE/staged).read_text(encoding='utf-8')
        section=prefix+local.split(prefix,1)[1].split('\n## ',1)[0]
        saved=BACKUP/'docs_before'/relative;saved.parent.mkdir(parents=True,exist_ok=True)
        if saved.exists():raise ValueError('backup_exists')
        shutil.copy2(path,saved)
        first,rest=before.split('\n',1)
        replace_text(path,first+'\n\n'+section+'\n'+rest)
    contract=ROOT/'docs/arch/cpc_successor_v1/DemoPriceEvidenceV1.md'
    saved=BACKUP/'docs_before/docs/arch/cpc_successor_v1/DemoPriceEvidenceV1.md'
    saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(contract,saved)
    source=(STAGE/'contract.md').read_text(encoding='utf-8')
    # Refuse an overlapping contract edit instead of overwriting remote changes.
    amendment=source.split('\n19October capacity/health amendment:',1)[1].split('\nPolicy resource config',1)[0]
    prior=source.replace('16MiB segments,256GiB aggregate quota,1GiB free-disk minimum,32768-file maximum.\nCapacity amendment explicitly approved19October2026; no allocation in advance.',
                         '16MiB segments,2GiB aggregate quota,1GiB free-disk minimum,4096-file maximum.')
    prior=prior.replace('\n19October capacity/health amendment:'+amendment,'')
    if prior!=contract.read_text():raise ValueError('contract_overlap_requires_review')
    replace_text(contract,source)
    name='demo_evidence_capacity_health_live_20261019.md'
    report=ROOT/'research_lab/reports'/name
    with report.open('xb') as f:f.write((STAGE/'report.md').read_bytes())
    receipt=dict(documentation_only=True,report_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
                 backup=str(BACKUP/'docs_before'))
    with (BACKUP/'docs_receipt.json').open('x') as f:json.dump(receipt,f,indent=2)
    print(json.dumps(receipt))

if __name__=='__main__':main()

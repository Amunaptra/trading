"""Preserve remote docs and append the approved evidence-only deployment note."""
from pathlib import Path
import os
import shutil
import tempfile

root=Path('/mnt/SlotEng/Project/trading')
stage=Path('/tmp/demo_price_evidence_20261019')
backup=root/'backups/demo_price_evidence_20261018T214610Z'
note='''\n## 2026-10-19 local — Approved Demo price evidence LIVE, no financial tuning

Read research_lab/reports/demo_price_evidence_live_20261019.md and
docs/arch/cpc_successor_v1/DemoPriceEvidenceV1.md. Backup
backups/demo_price_evidence_20261018T214610Z with protected rollback/receipt.
Quote/gateway evidence hooks + new worker/config only; no extra recorder REST/
subscriptions, no entry/SLTP/PL/risk/leverage change. Actual image62PASS/no skips,
networkdenied; protected7owner consumer-onlyreload1264621->1326408,
epoch1792359975687.16existing sockets/456symbols,29watched; live8233bookoffers,
8269written,queue0/errors0/drops0; full exact7SLTP positionsverified again.
Journal data_lake/research/demo_price_evidence_v1, runfc56b93a1814403aaaef5bfdd081be0f.
Mark sampled NOTticks;2GiBquota mayfillbefore24h, no silentdeletion. Existing
consumerprice_evidence health gives gaps/errors. Settings/activation/evaluation/
originalsealhash unchanged, hookbytechanges explicitlyaudit-only amendment.
Original18-25Oct/26Octreport unchanged; no profitability/alternateexit proof.
Human approval removes recording-authority blocker; main economics goalunfinished.
Next newnaturaloutcome/pathqualityreview; neverreplayoldmissingpathsascomplete.
'''
for relative in ['docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md']:
    path=root/relative
    saved=backup/'docs_before'/relative
    saved.parent.mkdir(parents=True,exist_ok=True)
    if saved.exists():raise ValueError('docs_publish_one_shot')
    shutil.copy2(path,saved)
    props=path.stat();before=path.read_text()
    first,sep,rest=before.partition('\n')
    text=first+'\n'+note+'\n'+rest
    fd,name=tempfile.mkstemp(prefix='.evidence_doc_',dir=path.parent)
    with os.fdopen(fd,'w') as f:f.write(text)
    os.chown(name,props.st_uid,props.st_gid);os.chmod(name,props.st_mode&0o777)
    os.replace(name,path)
for filename,relative in [('report.md','research_lab/reports/demo_price_evidence_live_20261019.md'),
                          ('contract.md','docs/arch/cpc_successor_v1/DemoPriceEvidenceV1.md')]:
    source=stage/filename;target=root/relative
    if target.exists():raise ValueError('new_document_already_exists')
    shutil.copy2(source,target)
print('evidence deployment docs published; existing remote history preserved')

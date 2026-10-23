"""Publish approved reset reconciliation notes with concurrent-edit checks."""
from pathlib import Path
import hashlib,json,shutil,os
ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/human_demo_wallet_reset_20261018/notes')
BACKUP=ROOT/'backups/human_demo_reset_20261018T175211Z'
OLD={"CHANGELOG_AFTER_FULL_BACKUP.md":"73eaeb1f355398bafaf3891d3d0fd2dd445f8b74cbd5301079e2c0ea53314f74","CURRENT_PROJECT_HANDOFF.md":"beca1120fe95eaa21edd58c7334817c87116644cfe37a1307b3e05908bda9282"}
TARGETS={'CURRENT_PROJECT_HANDOFF.md':'docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md':'CHANGELOG_AFTER_FULL_BACKUP.md'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    for name,target in TARGETS.items():
        if sha(ROOT/target)!=OLD[name]:raise ValueError('concurrent_document_change:'+name)
    for name,target in TARGETS.items():
        saved=BACKUP/'docs_before_publish'/target;saved.parent.mkdir(parents=True,exist_ok=True)
        if saved.exists():raise ValueError('immutable_docs_backup')
        shutil.copy2(ROOT/target,saved)
    targets={**TARGETS,'successor_demo_wallet_reset_reconciliation_20261018.md':'research_lab/reports/successor_demo_wallet_reset_reconciliation_20261018.md'}
    for name,target in targets.items():
        dst=ROOT/target;pending=dst.with_name(dst.name+'.reset-doc-pending')
        if pending.exists():raise ValueError('unexpected_pending_document')
        shutil.copy2(STAGE/name,pending);os.replace(pending,dst)
        if sha(dst)!=sha(STAGE/name):raise ValueError('published_hash')
    pack=ROOT/'data_lake/research/successor_wallet_reset_20261018_v1';pack.mkdir(exist_ok=True)
    for name in ['committed_reset_receipt.json','prepared_reset_evidence.json']:
        if (pack/name).exists():raise ValueError('immutable_proof')
        shutil.copy2(BACKUP/name,pack/name);os.chmod(pack/name,0o644)
    print(json.dumps({'published':{target:sha(ROOT/target) for target in targets.values()}}))
if __name__=='__main__':main()

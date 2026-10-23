"""Immutable cold evidence and ops docs only, existing financial source preserved."""
import json
from pathlib import Path
import shutil
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs


def main():
    native='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!=native:raise ValueError('native_drift')
    names=['successor_consumer_gap_journal_20261013_v3.json',
           'successor_consumer_gap_journal_20261013_local_v3.json']
    a,b=[(STAGE/name).read_bytes() for name in names]
    if a!=b or sha(STAGE/names[0])!='632b07ff3d03b6d4e9190be0962cc66e2e193f005a545cb9abcda3d74dfc8a9a':
        raise ValueError('complete_platform_proof_pin')
    result=json.loads(a)
    if result['original_scope']!=96 or result['matched_attempts']!=84 or result['financial_writes']!=0:
        raise ValueError('frozen_scope')
    snapshot='successor_consumer_gap_snapshot_20261013_v1.json'
    source='successor_publication_lineage_20261011_v1.json'
    if sha(STAGE/snapshot)!=result['snapshot_sha256'] or sha(STAGE/source)!=result['source_sha256']:
        raise ValueError('parent_changed')
    geometry=ROOT/'research_lab/reports/successor_native_geometry_paths_20261011_v1.json'
    if sha(geometry)!=result['geometry_sha256']:raise ValueError('geometry_parent_changed')
    names += [snapshot,source,'successor_consumer_gap_journal_review_20261013.md',
        'tools/audit_successor_consumer_gap_journal.py','tools/test_successor_consumer_gap_journal.py',
        'tools/run_successor_consumer_gap_journal_stage.py','tools/publish_successor_consumer_gap_journal.py']
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/consumer_gap_journal_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,native_sha256=native,geometry_parent=dict(path=str(geometry),sha256=sha(geometry)),
        all_result_bytes_equal=True,financial_changes=0,economic_cure='OPEN'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('immutable_manifest_collision')
    else:
        with target.open('xb') as stream:stream.write(payload)
    for name in [*names[:2],snapshot,'successor_consumer_gap_journal_review_20261013.md']:
        immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()

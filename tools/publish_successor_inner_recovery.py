"""Seal static identity research and peer notes; never promote an entry source."""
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
    names=['successor_inner_recovery_contract_20261013.md','successor_inner_recovery_review_20261013.md',
        *['tools/'+name for name in ('probe_successor_inner_recovery.py','test_successor_inner_recovery.py',
        'run_successor_inner_recovery_stage.py','publish_successor_inner_recovery.py')],
        'research_lab/cpc_successor_v1/formation_motif_v3.py','research_lab/cpc_successor_v1/setup_lifecycle_v3.py']
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/inner_recovery_identity_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,native_sha256=native,runtime_authority='NONE',economic_cure='OPEN',
        scope='STATIC_SYNTHETIC_IDENTITY_NOT_CONTINUOUS_COHORT_OR_STRATEGY'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for name in names[:2]:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

if __name__=='__main__':main()

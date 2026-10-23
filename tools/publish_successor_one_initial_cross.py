"""Cold supplement, existing docs backup/merge, native financial source untouched."""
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
    local='successor_one_initial_cross_proof_20261013_v1.json'
    nas='successor_one_initial_cross_proof_20261013_nas_v1.json'
    a=json.loads((STAGE/local).read_bytes());b=json.loads((STAGE/nas).read_bytes())
    if a!=b or a['economic_cure_demonstrated'] or a['original_events_verified']!=3:
        raise ValueError('whole_parsed_platform_proof_required')
    for name,digest in a['input_hashes'].items():
        if sha(STAGE/name)!=digest:raise ValueError('input_changed')
    names=[local,nas,'successor_one_initial_cross_review_20261013.md',*a['input_hashes'],
        'tools/capture_successor_one_initial_hour_cross.py','tools/verify_successor_one_initial_cross.py',
        'tools/run_successor_latest_source_reset_stage.py','tools/publish_successor_one_initial_cross.py']
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/one_initial_cross_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,native_sha256=native,
        all_parsed_platform_fields_exact=True,economic_cure='OPEN',financial_changes=0),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for name in names[:3]:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()

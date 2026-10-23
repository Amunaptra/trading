"""Cold component/evidence seal, no financial Consumer promotion."""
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
    consumer=ROOT/'execution_layer_v4/successor_demo_consumer_v2.py'
    if sha(consumer)!='47bafd47cfc86f61a43750522bc9987782a5afc035f758cf5650906e45abd338':raise ValueError('consumer_drift')
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    if sha(native)!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':raise ValueError('native_drift')
    name='successor_natural_read_timing_analysis_20261013_v1.json'
    local='successor_natural_read_timing_analysis_20261013_local_v1.json'
    if sha(STAGE/name)!='13f065e6492112f05b56ad9de87ee28d7f04f381a23010e9fdf511afac671b3d' or (STAGE/name).read_bytes()!=(STAGE/local).read_bytes():
        raise ValueError('whole_platform_result')
    result=json.loads((STAGE/name).read_bytes())
    source='successor_natural_read_timing_20261013_v1.json'
    if result['source_sha256']!=sha(STAGE/source) or result['natural_samples']!=3 or result['source_loss_cure']:
        raise ValueError('scope_boundary')
    review='successor_natural_ready_wait_review_20261013.md'
    names=[name,local,source,review]
    names+=['tools/'+n for n in ('staged_successor_ready_cohort.py','test_successor_ready_cohort.py',
        'run_successor_ready_cohort_stage.py','capture_successor_natural_read_timing.py',
        'analyze_successor_natural_read_timing.py','publish_successor_natural_ready_wait.py')]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/natural_ready_wait_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,live_consumer_sha256=sha(consumer),native_sha256=sha(native),
        runtime_authority='NONE',component_integrated=False,financial_changes=0,economic_cure='OPEN'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as f:f.write(payload)
    for n in (name,source,review):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()

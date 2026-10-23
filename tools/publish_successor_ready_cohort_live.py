"""Seal this rollout evidence and merge only its new handoff/changelog section."""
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
    backup=ROOT/'backups/successor_ready_cohort_20261013T170204Z'
    deployed=json.loads((backup/'deployment.json').read_bytes())
    verified=json.loads((backup/'activation_verify.json').read_bytes())
    if not deployed['applied'] or not verified['activation_verified']:raise ValueError('rollout_proof_required')
    for name,(_,new) in deployed['paired_versions'].items():
        if sha(ROOT/name)!=new or sha(STAGE/name)!=new:raise ValueError('code_drift')
    if any(sha(ROOT/n)!=value for n,value in deployed['unchanged_files'].items()):raise ValueError('policy_drift')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/ready_cohort_live_pack_v1'
    report='successor_ready_cohort_live_review_20261013.md'
    files=[report,*deployed['paired_versions']]
    files+=['tools/'+name for name in ('run_successor_ready_integration_stage.py',
        'deploy_successor_ready_cohort_guarded.py','verify_successor_ready_cohort_live.py','publish_successor_ready_cohort_live.py')]
    files+=['execution_layer_v4/tests/'+name for name in (
        'test_successor_ready_cohort_integration_v2.py','test_successor_consumer_batch_v2.py')]
    hashes={name:sha(STAGE/name) for name in files}
    for name in files:immutable_copy(STAGE/name,pack/name)
    for name in ('deployment.json','activation_verify.json'):
        immutable_copy(backup/name,pack/name);hashes[name]=sha(backup/name)
    payload=(json.dumps(dict(files=hashes,backup=str(backup),economic_cure='OPEN',
        natural_scheduling_effect_verified=False,tests=dict(local=100,nas_host=100,live_image=100,
            local_skips=1,nas_host_skips=1,live_image_skips=0)),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    immutable_copy(pack/report,ROOT/'research_lab/reports'/report)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
            ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

if __name__=='__main__':main()

"""Seal observation rollout, preserve source/runtime evidence boundary."""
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
    deployment=json.loads((STAGE/'successor_read_timing_deployment_20261013_v1.json').read_bytes())
    proof=json.loads((STAGE/'successor_read_timing_live_proof_20261013_v1.json').read_bytes())
    code='execution_layer_v4/successor_demo_consumer_v2.py'
    if sha(ROOT/code)!=deployment['consumer_after'] or sha(STAGE/code)!=deployment['consumer_after']:
        raise ValueError('consumer_version_drift')
    if not proof['activation_verified'] or not proof['original_native_and_configs_unchanged'] or proof['economic_cure']:
        raise ValueError('verification_boundary')
    for name,digest in deployment['unchanged_files'].items():
        if sha(ROOT/name)!=digest:raise ValueError('unchanged_file_drift')
    names=[code,'execution_layer_v4/tests/test_successor_read_timing_v2.py',
        'successor_read_timing_deployment_20261013_v1.json','successor_read_timing_live_proof_20261013_v1.json',
        'successor_read_timing_live_review_20261013.md']
    names+=['tools/'+n for n in ('deploy_successor_read_timing.py','activate_successor_read_timing.py',
        'verify_successor_read_timing_live.py','run_successor_read_timing_stage.py','publish_successor_read_timing_live.py')]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/read_timing_live_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    body=(json.dumps(dict(files=hashes,backup=deployment['backup'],observation_only=True,
        source_policy_changed=False,order_authority_changed=False,economic_cure='OPEN',
        natural_timing_evidence_observed=proof['natural_timing_evidence_observed']),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=body:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as f:f.write(body)
    for n in ('successor_read_timing_live_proof_20261013_v1.json','successor_read_timing_live_review_20261013.md'):
        immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()

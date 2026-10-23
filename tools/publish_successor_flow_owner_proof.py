"""Seal deployed observation path evidence and merge ops docs, no further restart."""
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    proof='successor_flow_owner_live_proof_20261012_v2.json'
    live=json.loads((STAGE/proof).read_bytes())
    if not live['running'] or not live['guard_hashes_equal'] or live['unknown'] or not live['last_flow_quality'].get('OK'):
        raise ValueError('live_proof_incomplete')
    names=['successor_flow_owner_local_proof_20261012_v2.json',
           'successor_flow_owner_nas_proof_20261012_v2.json',proof,'successor_flow_owner_review_20261012.md',
           *['research_lab/cpc_successor_v1/'+name for name in ('aggressor_flow_v1.py',
             'aggressor_flow_observations_v2.py','public_5m_feed_v2.py','entry_admission_v2.py',
             'bar_volume_v3.py','run_coverage_feed_v2.py')],
           *['tools/'+name for name in ('test_successor_flow_owner_v2.py','probe_successor_flow_owner_v2.py',
             'deploy_successor_flow_owner_v2.py','verify_successor_flow_owner_live.py','publish_successor_flow_owner_proof.py')]]
    nas=json.loads((STAGE/'successor_flow_owner_nas_proof_20261012_v2.json').read_bytes())
    for name,pin in nas['candidate_hashes'].items():
        if sha(ROOT/'research_lab/cpc_successor_v1'/name)!=pin or sha(STAGE/'research_lab/cpc_successor_v1'/name)!=pin:
            raise ValueError('live_candidate_drift')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/flow_owner_live_pack_v2'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    data=(json.dumps(dict(files=hashes,runtime_role='ANCILLARY_OBSERVATION_ONLY',
        financial_policy_changed=False,economic_cure='OPEN',
        backup='/mnt/SlotEng/Project/trading/backups/successor_flow_owner_20261012T182539Z'),
        sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=data:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(data)
    for name in names[:4]:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        path=Path('/tmp/successor_full_docs')/dest;path.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,path)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()

"""Seal staged ownership component without promoting financial admission."""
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
    refs={'one':('successor_price_owner_20261013_v2.json','successor_price_owner_20261013_local_v2.json',
                 'e9bb7cf212a1d85e29d648d41c15e3895565859a894d12a330166de4b48412aa'),
          'cohort':('successor_price_owner_cohort_20261013_v2.json','successor_price_owner_cohort_20261013_local_v2.json',
                 'e20db5369694abc64d8e0080ed2c89daefa38d7e7a7b8decf910bb206c2a0ec8')}
    names=[];results={}
    for key,(nas,local,digest) in refs.items():
        if sha(STAGE/nas)!=digest or (STAGE/nas).read_bytes()!=(STAGE/local).read_bytes():raise ValueError('full_platform_proof')
        names += [nas,local];results[key]=json.loads((STAGE/nas).read_bytes())
    contract='successor_price_owner_contract_20261013.md';module='research_lab/cpc_successor_v1/price_hierarchy_owner_v3.py'
    for result in results.values():
        if result['module_sha256']!=sha(STAGE/module) or result['contract_sha256']!=sha(STAGE/contract):raise ValueError('tested_version_drift')
        if result['economic_validation'] or result.get('financial_changes',0)!=0:raise ValueError('cold_authority')
    if results['cohort']['symbols']!=522 or results['cohort']['prices']!=45414 or results['one']['prices_consumed']!=40:
        raise ValueError('whole_scope_required')
    archive=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-10/committed_archive_v1.json'
    if sha(archive)!=results['cohort']['archive_sha256']:raise ValueError('sealed_archive_drift')
    dependency_names=['setup_hierarchy_v3.py','impulse_origin_v3.py','formation_motif_v3.py','setup_lifecycle_v3.py','setup_owner_v3.py']
    dependencies=['research_lab/cpc_successor_v1/'+name for name in dependency_names]
    names += [contract,module,'successor_price_owner_review_20261013.md',*dependencies,
        *['tools/'+name for name in ('test_successor_price_hierarchy_owner.py','test_successor_setup_hierarchy.py',
          'test_successor_setup_owner_v3.py','replay_successor_price_hierarchy_owner.py','replay_successor_price_owner_cohort.py',
          'run_successor_price_hierarchy_owner_stage.py','publish_successor_price_hierarchy_owner.py')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/price_owner_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,native_sha256=native,archive=dict(path=str(archive),sha256=sha(archive)),
        financial_changes=0,source_admission_implemented=False,runtime_authority='NONE',economic_cure='OPEN'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for name in [*names[:4],contract,'successor_price_owner_review_20261013.md']:
        immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()

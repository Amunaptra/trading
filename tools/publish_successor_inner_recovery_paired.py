"""Seal paired cold diagnostics and merge docs, never promote a failed source."""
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
    nas='successor_inner_recovery_paired_20261013_v1.json';local='successor_inner_recovery_paired_20261013_local_v1.json'
    proof='successor_inner_recovery_paired_proof_20261013_v1.json';p=json.loads((STAGE/proof).read_bytes())
    if not p['all199_full_platform_and_participation_policy_exact'] or not p['all158_confirmation_and22_wait_raw_paths_and_payoffs_exact']:
        raise ValueError('proof_required')
    refs={'nas':nas,'local':local,'cohort':'successor_inner_recovery_cohort_20261013_v1.json',
          'wait':'successor_inner_recovery_paths_20261013_v1.json'}
    for key,name in refs.items():
        if sha(STAGE/name)!=p['input_hashes'][key]:raise ValueError('input_proof_pin')
    archive=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-10/committed_archive_v1.json'
    if sha(archive)!=p['input_hashes']['archive']:raise ValueError('archive_pin')
    result=json.loads((STAGE/nas).read_bytes());contract='successor_inner_recovery_paired_contract_20261013.md'
    if result['economic_validation'] or len(result['rows'])!=199:raise ValueError('cold_scope')
    if sha(STAGE/contract)!=result['contract_sha256'] or sha(STAGE/'tools/analyze_successor_inner_recovery_paired.py')!=result['implementation_sha256']:
        raise ValueError('implementation_contract_pin')
    names=[nas,local,proof,contract,'successor_inner_recovery_paired_review_20261013.md',*list(refs.values())[2:],
        *['tools/'+name for name in ('analyze_successor_inner_recovery_paired.py','test_successor_inner_recovery_paired.py',
          'run_successor_inner_recovery_paired_stage.py','verify_successor_inner_recovery_paired.py',
          'publish_successor_inner_recovery_paired.py','analyze_successor_inner_recovery_paths.py')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/inner_recovery_paired_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,archive=dict(path=str(archive),sha256=sha(archive)),native_sha256=native,
        runtime_authority='NONE',economic_cure='OPEN',earlier_entry_source_remedy='NOT_DEMONSTRATED'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for name in names[:5]:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

if __name__=='__main__':main()

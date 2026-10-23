"""Cold packet and backup-first operational docs; never installs signal code."""
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,'.')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')

def main():
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    expected='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(native)!=expected:raise ValueError('native_drift')
    names=('tools/analyze_successor_observed_exposure.py','tools/test_successor_observed_exposure.py',
        'successor_same_asof_risk_204_20261011_v2.json',
        'successor_observed_exposure_contract_20261011.md',
        'successor_observed_exposure_review_20261011.md',
        'successor_observed_exposure_20261011_v1.json')
    hashes={name:sha(STAGE/name) for name in names}
    if hashes[names[2]]!='c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654':raise ValueError('input_drift')
    if hashes[names[-1]]!='bba9839d3d85208fb42cafaadc18d3da245bd6960b3f7787a713fcf1dacaa881':raise ValueError('output_drift')
    result=json.loads((STAGE/names[-1]).read_text())
    if result['implementation_sha256']!=hashes[names[0]]:raise ValueError('code_provenance')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-11/observed_exposure_pack_v1'
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,native_sha256=expected,runtime_authority='NONE',economic_cure='OPEN'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for name in names:
        if sha(pack/name)!=hashes[name]:raise ValueError('packet_mismatch')
    for name in names[3:]:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    if sha(native)!=expected:raise ValueError('native_changed')
    for source,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/source,target)
    sys.argv=['ops','--ops-only'];publish_docs()
    print('verified_cold_packet='+str(pack))

if __name__=='__main__':main()

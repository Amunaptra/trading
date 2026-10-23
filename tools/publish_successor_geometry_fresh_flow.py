"""Seal path/payoff/actual-flow diagnostics without changing live financials."""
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
    native='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!=native:raise ValueError('native_drift')
    result='successor_joint_geometry_20261012_v2.json';fresh='successor_fresh_flow_closures_20261013_v1.json'
    if sha(STAGE/result)!='bd27aabbc1dabade5cc121b8b2f7ccbf663c4489c9a27219c04e0a3e18a2a01f':raise ValueError('geometry_pin')
    if sha(STAGE/fresh)!='f8b916dffd2a5780b072404072c2be4aba076d39a7bb1e4bbc3d43fdbe8c6c71':raise ValueError('flow_pin')
    proof='successor_geometry_fresh_flow_local_proof_20261013_v1.json';p=json.loads((STAGE/proof).read_bytes())
    if not p['all2286_geometry_paths_and_payoffs_platform_exact'] or not p['actual10_cash_and_flow_clocks_exact']:
        raise ValueError('replay')
    if p['input_hashes']['nas']!=sha(STAGE/result) or p['input_hashes']['fresh']!=sha(STAGE/fresh):raise ValueError('proof_identity')
    names=[result,fresh,proof,'successor_current_loss_delta_20261013T0044_v1.json',
        'successor_current_cash_refresh_20261013T0044_v1.json','successor_joint_geometry_contract_20261012.md',
        'successor_geometry_fresh_flow_review_20261013.md',
        *['tools/'+n for n in ('analyze_successor_joint_geometry.py','test_successor_joint_geometry.py',
          'run_successor_joint_geometry_stage.py','audit_successor_fresh_flow_closures.py',
          'verify_successor_geometry_and_fresh_flow.py','publish_successor_geometry_fresh_flow.py')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/geometry_fresh_flow_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,native_sha256=native,economic_cure='OPEN',runtime_authority='NONE'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for name in names[:7]:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
